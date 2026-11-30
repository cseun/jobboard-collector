"""복수 직무 공고의 원문 본문을 직무별로 나눠 multi_role 형식의 JSON을 만들고 저장합니다.

    python -m scripts.role_split --parent "<원본 공고 원문 URL>"            # 미리보기(AI 호출 1회, 저장 안 함)
    python -m scripts.role_split --parent "<원본 공고 원문 URL>" --apply     # 검증된 결과만 저장

규칙
- 원본 공고는 DB에 있고 '원문 본문'이 있어야 합니다.
- AI가 낸 직무·항목 문장은 원문에 그대로 있는 것만 인정합니다(없는 문장은 버림).
- 직무명이 원문에 없거나, 필수 항목이 하나도 없는 직무는 버립니다.
- 저장은 multi_role.import_roles가 합니다(구직 대상 키워드 또는 manual_target 규칙 그대로 적용).
"""
import argparse
import json
import re

from scripts import multi_role as mr
from scripts import sync_sheet as ss

PROMPT = (
    "채용공고 원문에서 직무(포지션)별 정보를 JSON 객체 하나로만 출력하세요. "
    "키는 roles 배열이고, 각 원소는 title(직무명), location, career, education, "
    "tasks(배열), required(배열), preferred(배열)입니다. "
    "값은 원문에 적힌 문장을 그대로 복사한 것만 쓰고, 원문에 없으면 빈 문자열이나 빈 배열로 두세요. "
    "요약하거나 추정하지 마세요. 직무가 하나뿐이면 roles에 하나만 넣으세요.\n"
    "구직 대상 직무만 roles에 넣으세요. 대상: 로봇(제어·ROS·AMR·협동로봇), 제조·반도체·디스플레이 장비 SW, 머신비전·비전·영상처리·검사 SW, 스마트팩토리·공장자동화(PLC·MES), 임베디드·펌웨어, AI·LLM·AX 개발, SW 테스트·검증(QA), 자율주행. 영업·마케팅·회계·인사·총무·구매·생산직·품질관리·웹/앱 개발 같은 직무는 넣지 마세요. 사내 ERP·그룹웨어 운영 직무는 제조 회사일 때만 넣으세요. 대상이 하나도 없으면 roles를 빈 배열로 두세요.\n\n원문:\n"
)
LIST_FIELDS = ("tasks", "required", "preferred")
IT_OPS = re.compile(r"ERP|그룹웨어|업무시스템|파일서버|\bAD\b")
MFG = re.compile(r"제조|반도체|로봇|스마트\s*팩토리|스마트팩토리|스마트\s*공장|공장|장비|자동화|디스플레이")
TEXT_FIELDS = ("location", "career", "education")


def company_context(raw: dict) -> str:
    """판단에 쓸 회사 정보: 회사 설명·제품, 사업내용, 업종."""
    info = (raw or {}).get("회사 정보") or {}
    parts = [(raw or {}).get("회사 설명·제품"), info.get("사업내용"), info.get("업종"), (raw or {}).get("회사 업종")]
    return " ".join(str(p) for p in parts if p and str(p).strip() not in ("미확인", "-", "원문 확인 필요"))


def mark_it_ops(roles: list[dict], company_text: str) -> list[dict]:
    """사내 IT 운영 직무(ERP·그룹웨어 등)는 회사 분야·사업내용이 제조·로봇·스마트공장일 때만 포함한다.
    company_text는 회사 설명·사업내용·업종(회사 이름이 아님)."""
    out = []
    for r in roles or []:
        r = dict(r)
        text = str(r.get("title") or "") + " " + " ".join(str(x) for x in (r.get("tasks") or []))
        if IT_OPS.search(text) and MFG.search(company_text or "") and not r.get("manual_target"):
            r["manual_target"] = True
            r["manual_reason"] = "회사 분야·사업내용이 제조·로봇·스마트공장 — 사내 IT(ERP·그룹웨어 등) 운영 직무 포함"
        out.append(r)
    return out


def _in_text(s: str, text: str) -> bool:
    s = (s or "").strip()
    return len(s) >= 2 and s in text


def validate_roles(roles, text: str, company: str = "") -> list[dict]:
    """원문에 있는 값만 남기고, 쓸 수 없는 직무는 버린다."""
    out, seen = [], set()
    for r in roles or []:
        if not isinstance(r, dict):
            continue
        title = str(r.get("title") or "").strip()
        if not title or title in seen or not _in_text(title, text):
            continue
        clean = {"title": title}
        for f in TEXT_FIELDS:
            v = str(r.get(f) or "").strip()
            if v and _in_text(v, text):
                clean[f] = v
        for f in LIST_FIELDS:
            items = [str(x).strip() for x in (r.get(f) or []) if _in_text(str(x), text)]
            if items:
                clean[f] = items
        if not clean.get("required"):
            continue                       # 필수 항목이 없으면 직무 공고로 쓸 수 없음
        # 사용자 규칙: ERP·그룹웨어 등 사내 IT 운영 직무는 제조·로봇·스마트공장 회사일 때만 포함
        if IT_OPS.search(title + " " + " ".join(clean.get("tasks", []))) and MFG.search(company or ""):
            clean["manual_target"] = True
            clean["manual_reason"] = "제조·반도체·로봇·스마트공장 회사의 사내 IT(ERP·그룹웨어 등) 운영 직무 — 사용자 규칙에 따라 포함"
        seen.add(title)
        out.append(clean)
    return out


def ai_reader(model: str | None = None):
    """Claude로 직무를 나눠 dict를 돌려주는 기본 리더."""
    from app.routers import ai as ai_mod
    from scripts.collect import TEXT_AI_MODEL, _ai_key
    from app.db import SessionLocal

    model = model or TEXT_AI_MODEL

    def read(text: str) -> dict:
        with SessionLocal() as db:
            key = _ai_key(db, None)
        resp = ai_mod._call("anthropic", key, model, [{"role": "user", "text": PROMPT + text[:100000]}], [], 4096)
        return ai_mod._parse_json(resp["text"]) or {}
    return read


def build_payload(parent_key: str, text: str, reader, company: str = "") -> dict:
    data = reader(text)
    roles = validate_roles(data.get("roles") if isinstance(data, dict) else [], text, company)
    return {"parent_source_key": parent_key, "roles": roles}


CHECKED = "직무 분할 검사"
MIN_BODY = 100


def run_new(db, since, max_n: int, apply: bool, reader, today=None) -> dict:
    """아직 검사하지 않은 상세 본문 공고를 검사해, 직무가 2개 이상이면 나눈다.
    since가 None이면 날짜와 무관하게 전부(검사 안 한 것) 대상 — 상한에 걸린 공고도 다음 날 이어서 검사된다.
    한 번 검사한 공고는 '직무 분할 검사' 표시를 남겨 다음에 다시 AI를 부르지 않는다(미리보기는 표시하지 않음)."""
    from datetime import date as _d
    from sqlalchemy import select
    from app.models import Job
    today = today or _d.today()
    out = {"mode": "저장함" if apply else "미리보기", "검사": 0, "나눔": 0, "직무 수": 0, "단일·건너뜀": 0, "결과": []}
    jobs = [j for j in db.execute(select(Job).order_by(Job.id.desc())).scalars()
            if (since is None or str((j.raw or {}).get("최초 수집") or "") >= since.isoformat())
            and not (j.raw or {}).get("합본 공고 표시") and not (j.raw or {}).get(CHECKED)
            and len((j.raw or {}).get("원문 본문") or "") >= MIN_BODY]
    for j in jobs[:max_n]:
        out["검사"] += 1
        payload = build_payload(j.source_key, (j.raw or {}).get("원문 본문"), reader, company_context(j.raw or {}))
        n = len(payload["roles"])
        if n < 2:
            out["단일·건너뜀"] += 1
            if apply:
                raw = dict(j.raw or {}); raw[CHECKED] = today.isoformat(); j.raw = raw; db.commit()
            continue
        res = mr.import_roles(db, payload, apply)
        out["나눔"] += 1
        out["직무 수"] += len(payload["roles"])
        out["결과"].append({"원본": j.title[:40], "직무": [r["title"] for r in payload["roles"]], "저장 대상": [s["title"] for s in res.get("selected", [])], "제외": res.get("excluded", [])})
    return out


def _ai_key_for(db) -> str:
    from scripts.collect import _ai_key
    return _ai_key(db, None)


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    from sqlalchemy import select
    ap = argparse.ArgumentParser(description="복수 직무 공고를 직무별로 나눠 저장(기본: 미리보기)")
    ap.add_argument("--parent", default="", help="원본 공고의 원문 URL")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--model", default=None)
    ap.add_argument("--new-since", help="이 날짜(YYYY-MM-DD) 이후 수집 공고만 검사 (--parent 대신 사용)")
    ap.add_argument("--all", action="store_true", help="검사하지 않은 상세 공고 전부 검사 (--parent 대신 사용, 매일 실행용)")
    ap.add_argument("--images", action="store_true", help="이미지 공고를 방식 B로 읽어 직무별로 나눔 (검증 없이 저장, 매일 실행용)")
    ap.add_argument("--max", type=int, default=30, help="한 번에 검사할 최대 공고 수(AI 호출 상한)")
    a = ap.parse_args(argv)
    if a.images:
        from scripts.image_roles import run_images, read
        from app.db import SessionLocal as _S
        from app.routers import ai as _ai
        with _S() as db:
            key = _ai_key_for(db)
            reader = lambda urls, common: read(urls, key, a.model, common)
            print(json.dumps(run_images(db, a.max, a.apply, reader), ensure_ascii=False, indent=2))
        return 0
    if a.new_since or a.all:
        from datetime import date as _date
        since = _date.fromisoformat(a.new_since) if a.new_since else None
        with SessionLocal() as db:
            print(json.dumps(run_new(db, since, a.max, a.apply, ai_reader(a.model)), ensure_ascii=False, indent=2))
        return 0
    if not a.parent:
        raise SystemExit("--parent, --new-since, --all 중 하나가 필요합니다.")
    with SessionLocal() as db:
        parent = next((j for j in db.execute(select(Job)).scalars() if ss.canon(j.source_key) == ss.canon(a.parent)), None)
        if parent is None:
            raise SystemExit("원본 공고가 DB에 없습니다.")
        text = (parent.raw or {}).get("원문 본문") or ""
        if len(text) < 100:
            raise SystemExit("원본 공고에 '원문 본문'이 없습니다. 먼저 본문을 채워 주세요.")
        payload = build_payload(parent.source_key, text, ai_reader(a.model))
        if not payload["roles"]:
            print(json.dumps({"결과": "원문에서 검증된 직무가 없습니다", "roles": []}, ensure_ascii=False))
            return 0
        print(json.dumps(mr.import_roles(db, payload, a.apply), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
