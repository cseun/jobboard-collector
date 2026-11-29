"""Compare stored automatic job sections with the preserved source text.

This detects parser drift and identifies rows needing human source review. A
nonmatching stored value may be a manual edit, so it is never overwritten.
"""

import argparse
import json
from collections import Counter

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Job
from scripts import sync_sheet
from scripts.text_requirements import parse_sections


FIELDS = ("담당 업무", "필수", "우대", "복지", "전형 절차")


def audit(source: str) -> dict:
    counts = Counter()
    review = []
    with SessionLocal() as db:
        for job in db.scalars(select(Job)):
            if sync_sheet.canon(job.source_key).split(":", 1)[0] != source:
                continue
            raw = job.raw or {}
            body = raw.get("원문 본문") or ""
            if not body or not raw.get("상세 재조회일"):
                continue
            counts["source_saved"] += 1
            parsed = parse_sections(body)
            for field in FIELDS:
                stored, expected = raw.get(field) or "", parsed.get(field) or ""
                if stored == expected:
                    counts[f"{field}:same"] += 1
                elif stored and expected:
                    counts[f"{field}:different"] += 1
                    if len(review) < 30:
                        review.append({"id": job.id, "field": field, "source_key": job.source_key})
                elif stored:
                    counts[f"{field}:stored_only"] += 1
                elif expected:
                    counts[f"{field}:parse_only"] += 1
            if parsed.get("담당 업무") and parsed.get("필수"):
                counts["source_has_work_and_required"] += 1
    return {"source": source, "counts": dict(counts), "needs_review_examples": review}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", choices=("saramin", "jobkorea"), default="saramin")
    args = p.parse_args()
    print(json.dumps(audit(args.source), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
