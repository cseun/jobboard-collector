"""내 PC가 읽은 면접 후기(사람인 목록 카드)를 받아 interview_reviews에 넣는 통로.

POST /api/import/interviews
  헤더 X-Import-Token: <토큰>   (환경변수 IMPORT_TOKEN, 없으면 404)
  본문: {"source": "saramin", "filter": "...", "collected_at_kst": "...", "items": [ ... ]}
  같은 후기(회사·작성일·직무·질문이 같음)는 새로 만들지 않고 내용만 갱신합니다.
"""
import hashlib
import hmac
import os
import re
from datetime import date

from fastapi import APIRouter, Body, Header, HTTPException
from sqlalchemy import select

from ..db import SessionLocal
from ..models import InterviewReview

router = APIRouter(prefix="/api/import", tags=["import"])
MAX_ITEMS = 100
ALLOWED_SOURCES = {"saramin", "jobplanet", "catch", "jobkorea", "wanted"}


def _token() -> str:
    return os.environ.get("IMPORT_TOKEN", "").strip()


def _s(v, n: int) -> str:
    return str(v or "").strip()[:n]


def _date(v) -> date | None:
    m = re.search(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", str(v or ""))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _key(it: dict) -> str:
    qs = "/".join(_s(q, 300) for q in (it.get("질문") or [])[:30])
    raw = "|".join([_s(it.get("회사"), 200), _s(it.get("작성일"), 30), _s(it.get("직무·기술"), 300), qs])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _fields(it: dict, source: str) -> dict:
    questions = [_s(q, 1000) for q in (it.get("질문") or []) if _s(q, 1000)][:100]
    tip = _s(it.get("TIP"), 1000)
    evaluation = _s(it.get("전반적 평가"), 100)
    difficulty = _s(it.get("난이도"), 20)
    result = _s(it.get("결과"), 20)
    raw_lines = [f"회사: {_s(it.get('회사'), 200)}", f"결과: {result}", f"작성일: {_s(it.get('작성일'), 30)}",
                 f"직무·기술: {_s(it.get('직무·기술'), 300)}", f"시기: {_s(it.get('시기'), 50)}",
                 f"경력: {_s(it.get('경력'), 50)}", f"전반적 평가: {evaluation}", f"난이도: {difficulty}",
                 f"면접 유형: {', '.join(_s(x, 100) for x in (it.get('면접 유형') or [])[:10])}",
                 f"면접 인원: {_s(it.get('면접 인원'), 200)}", f"전형·진행: {_s(it.get('전형·진행'), 2000)}",
                 "질문:"] + [f"- {q}" for q in questions] + [f"TIP: {tip}"]
    return {
        "source": source,
        "url": "",
        "company": _s(it.get("회사"), 200),
        "job_category": _s(it.get("직무·기술"), 100) or None,
        "career": _s(it.get("경력"), 50) or None,
        "posted_at": _date(it.get("작성일")),
        "result": result or None,
        "difficulty": difficulty or None,
        "questions": questions,
        "raw_text": "\n".join(raw_lines),
        "summary": _s(it.get("요약"), 500) or (" · ".join(x for x in [evaluation, difficulty, result] if x) or None),
        "extra": {"시기": _s(it.get("시기"), 50), "면접 유형": (it.get("면접 유형") or [])[:10],
                  "면접 인원": _s(it.get("면접 인원"), 200), "TIP": tip, "직무·기술": _s(it.get("직무·기술"), 300),
                  "전형·진행": _s(it.get("전형·진행"), 2000), "수집 필터": _s(it.get("수집 필터"), 100)},
    }


@router.post("/interviews")
def import_interviews(payload: dict = Body(...), x_import_token: str | None = Header(default=None)):
    tok = _token()
    if not tok:
        raise HTTPException(status_code=404)
    if not x_import_token or not hmac.compare_digest(x_import_token, tok):
        raise HTTPException(status_code=401, detail="토큰이 맞지 않습니다")
    source = _s(payload.get("source"), 20)
    if source not in ALLOWED_SOURCES:
        raise HTTPException(status_code=400, detail="알 수 없는 출처")
    items = payload.get("items")
    if not isinstance(items, list) or not items or len(items) > MAX_ITEMS:
        raise HTTPException(status_code=400, detail=f"items는 1~{MAX_ITEMS}건이어야 합니다")
    created = updated = skipped = 0
    with SessionLocal() as db:
        for it in items:
            if not isinstance(it, dict) or not _s(it.get("회사"), 200):
                skipped += 1
                continue
            sid = _key(it)
            fields = _fields(it, source)
            row = db.scalar(select(InterviewReview).where(
                InterviewReview.source == source, InterviewReview.source_id == sid))
            if row is None:
                db.add(InterviewReview(source_id=sid, **fields))
                created += 1
            else:
                for k, v in fields.items():
                    setattr(row, k, v)
                updated += 1
        db.commit()
    return {"받은 건수": len(items), "새로 저장": created, "갱신": updated, "건너뜀": skipped}


@router.post("/company-research")
def import_company_research(payload: dict = Body(...), x_import_token: str | None = Header(default=None)):
    """내 PC가 읽은 회사 정보(잡플래닛·캐치·잡코리아·원티드)를 내 계정 문서(companyResearch)에 합친다.
    본문: {"email": "계정 이메일", "checked_at_kst": "...", "companies": [{"board_company": "...", ...}]}
    같은 board_company는 새 내용으로 바뀐다. 기존 다른 회사는 그대로 둔다."""
    tok = _token()
    if not tok:
        raise HTTPException(status_code=404)
    if not x_import_token or not hmac.compare_digest(x_import_token, tok):
        raise HTTPException(status_code=401, detail="토큰이 맞지 않습니다")
    email = _s(payload.get("email"), 200)
    if not email:
        raise HTTPException(status_code=400, detail="email이 필요합니다")
    from scripts.import_company_research import apply_payload
    try:
        result = apply_payload({"checked_at_kst": payload.get("checked_at_kst"), "companies": payload.get("companies")},
                               email, apply=True)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"회사 수(계정 전체)": result["companies"], "이번에 갱신": result["updated"], "크기(바이트)": result["bytes"]}


@router.post("/review-summary")
def import_review_summary(payload: dict = Body(...), x_import_token: str | None = Header(default=None)):
    """PC가 회사별로 정리한 면접 요약을 보드의 공용 면접 요약(interviews)에 덧붙인다.
    본문: {"company": "회사명", "rows": [{"src": "사람인", "url": "https://...", "role": "직무(연도)", "flow": "전형 흐름", "qs": "나온 질문", "tips": "준비", "n": 후기 수}]}
    같은 url은 한 번만 반영한다(기존 글은 건드리지 않음)."""
    from pydantic import ValidationError
    from ..dates import today_kst
    from ..models import SharedData
    from ..reviews import merge_interviews
    from ..schemas import ReviewRowIn
    tok = _token()
    if not tok:
        raise HTTPException(status_code=404)
    if not x_import_token or not hmac.compare_digest(x_import_token, tok):
        raise HTTPException(status_code=401, detail="토큰이 맞지 않습니다")
    company = _s(payload.get("company"), 100)
    if not company:
        raise HTTPException(status_code=400, detail="company가 필요합니다")
    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows or len(rows) > 12:
        raise HTTPException(status_code=400, detail="rows는 1~12건이어야 합니다")
    try:
        new = [ReviewRowIn(**r).model_dump() for r in rows if isinstance(r, dict)]
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=f"형식 오류: {e.errors()[0].get('loc')}")
    with SessionLocal() as db:
        row = db.get(SharedData, "interviews") or SharedData(key="interviews", value=[])
        db.add(row)
        merged, n_new = merge_interviews(list(row.value or []), company, new, today_kst())
        if n_new:
            row.value = merged
        db.commit()
    return {"회사": company, "새로 반영한 후기": n_new, "이미 있던 주소": len(new) - n_new}
