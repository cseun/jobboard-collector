"""Repair stored automatic section values affected by emoji variation selectors.

Only a value identical to the old parser's output is replaced. Hand-edited
values are left untouched. The original posting body remains in ``raw``.
"""

import argparse
import json
import re
from collections import Counter

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Job
from scripts import text_requirements as sections


OLD_LEAD = re.compile(r"^[\s\[\(【<■□◆◇●○▶▷★☆※✔✅📋🏠🎁🚀🛎💼🎯📌\-\*•·ㆍ]+")
FIELDS = ("담당 업무", "필수", "우대", "복지", "전형 절차")


def legacy_sections(text: str) -> dict:
    current = sections.LEAD
    try:
        sections.LEAD = OLD_LEAD
        return sections.parse_sections(text)
    finally:
        sections.LEAD = current


def repair(apply: bool = False) -> dict:
    counts = Counter()
    examples = []
    with SessionLocal() as db:
        for job in db.scalars(select(Job)):
            raw = job.raw or {}
            body = raw.get("원문 본문") or ""
            if not body or not raw.get("상세 재조회일"):
                continue
            old, new = legacy_sections(body), sections.parse_sections(body)
            updates = {}
            for field in FIELDS:
                if old.get(field) != new.get(field) and raw.get(field) == old.get(field):
                    updates[field] = new.get(field, "")
            if not updates:
                continue
            counts["jobs"] += 1
            counts.update(updates.keys())
            if len(examples) < 10:
                examples.append({"id": job.id, "fields": list(updates)})
            if apply:
                job.raw = {**raw, **updates, "항목 구분 수정": "emoji variation selector boundary"}
        if apply:
            db.commit()
    return {"mode": "apply" if apply else "preview", "jobs": counts["jobs"],
            "fields": {key: count for key, count in counts.items() if key != "jobs"},
            "examples": examples}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(repair(args.apply), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
