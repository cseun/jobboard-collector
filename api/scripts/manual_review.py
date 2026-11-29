"""ChatGPT가 읽은 원문 구절을 대조해 비어 있는 공고 항목만 로컬 DB에 채운다.

입력 JSON: [{"source_key":"...", "fields":{"담당 업무":["원문 구절", ...]}}]
원문에 정확히 없는 구절은 저장하지 않는다. 운영 DB에 실행할 때도 --apply가 필요하다.
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Job
from app import gaps

ALLOWED = {"담당 업무", "필수", "우대", "복지", "전형 절차", "근무 위치", "급여"}


def run(path: Path, apply: bool = False) -> dict:
    items = json.loads(path.read_text(encoding="utf-8"))
    result = {"mode": "저장" if apply else "미리보기", "jobs": 0, "fields": 0, "rejected": []}
    with SessionLocal() as db:
        for item in items:
            job = db.scalar(select(Job).where(Job.source_key == item["source_key"]))
            if job is None:
                result["rejected"].append({"source_key": item["source_key"], "reason": "공고 없음"})
                continue
            raw = dict(job.raw or {})
            text = raw.get("원문 본문") or ""
            if not text or str(job.status or "").startswith("마감"):
                result["rejected"].append({"source_key": item["source_key"], "reason": "원문 없음 또는 마감"})
                continue
            changed = False
            for field, quotes in item["fields"].items():
                if field not in ALLOWED or not isinstance(quotes, list) or not quotes or any(not isinstance(q, str) or len(q.strip()) < 4 or q not in text for q in quotes):
                    result["rejected"].append({"source_key": item["source_key"], "reason": f"{field}: 원문 근거 없음"})
                    continue
                if not gaps.is_blank(raw.get(field)) and raw.get(field) not in ("—", "상세 이미지(원문 확인)"):
                    result["rejected"].append({"source_key": item["source_key"], "reason": f"{field}: 기존 값 보존"})
                    continue
                raw[field] = "\n".join(f"- {q}" for q in quotes)
                result["fields"] += 1
                changed = True
            if changed:
                raw["항목 수동 검수 출처"] = job.source_key
                job.raw = raw
                result["jobs"] += 1
        if apply:
            db.commit()
        else:
            db.rollback()
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    print(json.dumps(run(a.input, a.apply), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
