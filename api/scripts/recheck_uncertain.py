"""제목으로 △(확인 필요)였던 공고를 상세 본문으로 다시 판정한다. (기본: 미리보기)

    python -m scripts.recheck_uncertain --max 50            # 미리보기 (AI 호출은 함, 저장 안 함)
    python -m scripts.recheck_uncertain --max 50 --apply    # 저장

- 대상: 관련도 △, 접수 중, 상세 본문이 있고 아직 재판정하지 않은 공고.
- AI가 본문을 읽고 ○(구직 대상) 또는 ×(아님)과 이유를 답한다. 본문에 없는 내용은 근거로 쓰지 않는다.
- 결과는 기존 관련도 표시(tag_relevance)로 저장하고, '△ 재판정' 날짜를 남겨 같은 공고를 다시 부르지 않는다.
"""
import argparse
import json
from datetime import date

from scripts.title_judge import tag_relevance

TARGET = ("로봇(제어·ROS·AMR), 제조·반도체·디스플레이 장비 SW, 머신비전·검사 SW, 스마트팩토리·공장자동화(PLC·MES), "
          "임베디드·펌웨어, AI·LLM·AX 개발, SW 테스트·검증(QA), 자율주행")
MARK = "△ 재판정"
BODY_MAX = 6000
PROMPT = (
    "아래 채용공고가 구직 대상 직무인지 판정하세요. 대상 분야: " + TARGET + ".\n"
    "본문에 적힌 업무와 자격을 근거로만 판단하세요. 본문에 없는 내용은 추측하지 마세요.\n"
    "JSON 객체 하나로만 답하세요: {\"판정\": \"○\" 또는 \"×\", \"이유\": \"한 줄\"}\n\n"
)


def parse(data) -> tuple[str, str] | None:
    if not isinstance(data, dict):
        return None
    v = str(data.get("판정") or "").strip()
    if v not in ("○", "×"):
        return None
    return v, str(data.get("이유") or "").strip()[:200]


def targets(jobs, limit: int):
    out = []
    for j in jobs:
        raw = j.raw or {}
        if raw.get("관련도") != "△" or raw.get(MARK) or str(j.status or "").startswith("마감"):
            continue
        if len(raw.get("원문 본문") or "") < 100:
            continue
        out.append(j)
    return out[:limit]


def ai_reader(model: str | None = None):
    from app.routers import ai as ai_mod
    from app.db import SessionLocal
    from scripts.collect import TEXT_AI_MODEL, _ai_key
    model = model or TEXT_AI_MODEL

    def read(company: str, title: str, body: str):
        with SessionLocal() as db:
            key = _ai_key(db, None)
        text = f"{PROMPT}회사: {company}\n제목: {title}\n본문:\n{body[:BODY_MAX]}"
        resp = ai_mod._call("anthropic", key, model, [{"role": "user", "text": text}], [], 300)
        return ai_mod._parse_json(resp["text"])
    return read


def run(db, limit: int, apply: bool, reader, today: date | None = None) -> dict:
    from sqlalchemy import select
    from app.models import Job
    today = today or date.today()
    jobs = list(db.execute(select(Job)).scalars())
    out = {"mode": "저장함" if apply else "미리보기", "대상": 0, "○로 바뀜": 0, "×로 바뀜": 0, "△ 유지": 0, "결과": []}
    for j in targets(jobs, limit):
        out["대상"] += 1
        res = parse(reader(j.company or "", j.title or "", (j.raw or {}).get("원문 본문") or ""))
        if res is None:
            out["△ 유지"] += 1
            continue
        verdict, why = res
        out["○로 바뀜" if verdict == "○" else "×로 바뀜"] += 1
        out["결과"].append({"id": j.id, "회사": j.company, "제목": j.title[:40], "판정": verdict, "이유": why})
        if apply:
            raw = dict(j.raw or {})
            tag_relevance(raw, verdict)
            raw["관련도 이유"] = f"본문 재판정: {why}"
            raw[MARK] = today.isoformat()
            j.raw = raw
    if apply:
        db.commit()
    return out


def main(argv=None) -> int:
    from app.db import SessionLocal
    ap = argparse.ArgumentParser(description="△ 공고를 상세 본문으로 재판정(기본: 미리보기)")
    ap.add_argument("--max", type=int, default=50)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--model", default=None)
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        print(json.dumps(run(db, a.max, a.apply, ai_reader(a.model)), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
