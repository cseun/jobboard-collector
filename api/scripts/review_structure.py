"""저장된 사람인 후기에 직군을 채우고, 회사별·직군별 요약을 만들어 보드 면접 요약에 올린다. 서버에서 Anthropic API를 호출한다.

    docker compose exec -T api python -m scripts.review_structure --count 3            # 미리보기 (AI 호출 없음)
    docker compose exec -T api python -m scripts.review_structure --count 3 --apply    # 직군 채우기 + 요약 반영

- 요약은 회사마다 처음 한 번만 만든다. 처리한 회사는 review_structure_state.json에 기록한다.
- 후기 본문에 없는 내용은 쓰지 않는다. 개인 정보는 쓰지 않는다.
"""
import argparse
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import select

from app import config
from app import reviews as rv
from app.dates import today_kst
from app.db import SessionLocal
from app.models import InterviewReview, SharedData
from app.routers import ai as ai_mod
from scripts.collect import TEXT_AI_MODEL, _ai_key

STATE = Path(config.FILES_DIR) / "review_structure_state.json"
MAX_TOKENS = 8000
MAX_CHARS = 90000   # 한 요청에 보낼 본문 글자 상한 (약 10만 토큰 이하)

CLASSIFY_PROMPT = """아래 면접 후기마다 직군을 하나 고르세요.
- 개발·IT 계열(SW, 펌웨어, 임베디드, 개발, 프로그래머 등)이면 "개발·IT"
- 연구개발이면 "연구개발", 연구면 "연구", 엔지니어링이면 "엔지니어링"
- 그 밖이면 실제 직군명(예: 기구설계, 영업, 생산)
- 정할 수 없으면 "직군 미확인"
JSON 객체 하나로만 답하세요: {"결과": [{"id": 번호, "직군": "..."}]}

"""

SUMMARY_PROMPT = """아래는 한 회사, 한 직군의 면접 후기 전부입니다. 모든 후기를 종합해서 JSON 객체 하나로만 답하세요.
{"role": "직군명(작성 연도 범위). 예: 기술(2022~2024)",
 "flow": "여러 후기에 공통으로 나온 전형 단계 순서를 ' · '로 잇는다. 면접비 등 전형 정보가 후기에 있으면 함께 쓴다. 끝에 '후기 N건 중 합격 M건'",
 "qs": "비슷한 질문 유형을 최대 6개, 줄바꿈으로 구분",
 "tips": "준비 포인트 2~3문장과 면접 특징 1~2문장",
 "src": "요약에 쓴 후기의 사이트 이름들. 예: 사람인·잡플래닛"}
- 후기에 없는 내용은 쓰지 않는다. 개인 정보(이름, 연락처)는 쓰지 않는다. 인용은 한 문장까지.

"""


def _load_state() -> set[str]:
    if STATE.exists():
        return set(json.loads(STATE.read_text(encoding="utf-8")).get("summarized", []))
    return set()


def _save_state(done: set[str]) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"summarized": sorted(done)}, ensure_ascii=False), encoding="utf-8")


def _call(key: str, model: str, prompt: str) -> dict:
    res = ai_mod._call("anthropic", key, model, [{"role": "user", "text": prompt}], [], MAX_TOKENS)
    data = ai_mod._parse_json(res["text"])
    if not isinstance(data, dict):
        raise ValueError("AI 응답을 JSON으로 읽지 못했습니다")
    return data


def classify(rows: list[InterviewReview], key: str, model: str) -> int:
    """직군이 비어 있는 후기에 직군을 채운다. 반환: 채운 건수."""
    filled = 0
    for i in range(0, len(rows), 5):
        chunk = rows[i:i + 5]
        body = "\n\n".join(
            f"=== id {r.id} ===\n직무·기술: {(r.extra or {}).get('직무·기술', '')}\n"
            f"질문: {'; '.join(r.questions or [])[:800]}\n본문 요약: {(r.raw_text or '')[:800]}"
            for r in chunk)
        data = _call(key, model, CLASSIFY_PROMPT + body)
        got = {int(x["id"]): str(x.get("직군", "")).strip() for x in data.get("결과", []) if str(x.get("id", "")).isdigit()}
        for r in chunk:
            name = got.get(r.id) or "직군 미확인"
            r.job_category = name
            filled += 1
    return filled


def summarize(company: str, group: str, rows: list[InterviewReview], key: str, model: str, today: date) -> dict:
    parts, used = [], 0
    for r in rows:
        block = f"[후기 {r.posted_at or ''} · {r.result or ''} · {r.career or ''}]\n{r.raw_text or ''}"
        if used + len(block) > MAX_CHARS:
            break
        parts.append(block)
        used += len(block)
    data = _call(key, model, SUMMARY_PROMPT + "\n\n".join(parts))
    srcs = ",".join(sorted({"사람인"}))
    return {
        "src": str(data.get("src") or srcs)[:30],
        "url": f"https://www.saramin.co.kr/zf_user/interview-review?company_nm={quote(company)}&group={quote(group)}&d={today.isoformat()}",
        "role": str(data.get("role") or group)[:120],
        "flow": str(data.get("flow") or "")[:1500],
        "qs": str(data.get("qs") or "")[:2500],
        "tips": str(data.get("tips") or "")[:1500],
        "n": len(rows),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="후기 직군 채우기 + 회사별 요약 반영")
    ap.add_argument("--count", type=int, default=3, help="이번에 처리할 회사 수")
    ap.add_argument("--apply", action="store_true", help="AI 호출과 저장 (없으면 미리보기)")
    a = ap.parse_args(argv)
    done = _load_state()
    today = today_kst()
    with SessionLocal() as db:
        companies = []
        for name in db.execute(select(InterviewReview.company).where(InterviewReview.source == "saramin").distinct()).scalars():
            if name and name not in done:
                companies.append(name)
            if len(companies) >= a.count:
                break
        if not companies:
            print("처리할 회사가 없습니다.")
            return 0
        if not a.apply:
            plan = []
            for co in companies:
                n = db.scalar(select(InterviewReview.id).where(InterviewReview.company == co).limit(1))
                cnt = len(db.execute(select(InterviewReview.id).where(InterviewReview.company == co, InterviewReview.source == "saramin")).scalars().all())
                plan.append({"회사": co, "후기 수": cnt})
            print(json.dumps({"mode": "미리보기 (AI 호출 없음)", "처리 예정": plan}, ensure_ascii=False, indent=2))
            return 0

        key = _ai_key(db, None)
        report = []
        for co in companies:
            rows = list(db.execute(select(InterviewReview).where(
                InterviewReview.company == co, InterviewReview.source == "saramin")).scalars())
            filled = classify([r for r in rows if not r.job_category], key, TEXT_AI_MODEL)
            db.commit()
            groups: dict[str, list[InterviewReview]] = {}
            for r in rows:
                groups.setdefault(r.job_category or "직군 미확인", []).append(r)
            new_rows = [summarize(co, g, members, key, TEXT_AI_MODEL, today) for g, members in groups.items()]
            iv = db.get(SharedData, "interviews") or SharedData(key="interviews", value=[])
            db.add(iv)
            merged, n_new = rv.merge_interviews(list(iv.value or []), co, new_rows, today)
            if n_new:
                iv.value = merged
            db.commit()
            done.add(co)
            _save_state(done)
            report.append({"회사": co, "직군 채움": filled, "요약 묶음": [r["role"] for r in new_rows], "요약 반영": n_new})
    print(json.dumps({"mode": "저장함", "결과": report}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
