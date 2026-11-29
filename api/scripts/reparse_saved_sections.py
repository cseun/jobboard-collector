"""Reparse stored posting text without site requests or AI calls.

Only blank fields are filled, and every extracted line must occur verbatim in
the stored source. Default mode reports candidates without changing the DB.
"""

import argparse
import json
from collections import Counter

from app import gaps
from app.dates import today_kst
from app.db import SessionLocal
from app.models import Job
from scripts.backfill_details import PARSER_VERSION
from scripts.sync_sheet import canon
from scripts.text_requirements import _heading, parse_sections


FIELDS = ("담당 업무", "필수", "우대", "복지", "전형 절차")


def candidates(db, source="saramin"):
    for job in db.query(Job):
        raw = job.raw or {}
        if not (canon(job.source_key).startswith(source + ":") and gaps.is_active(job)
                and raw.get("관련도") != "×" and raw.get("원문 본문")):
            continue
        text = raw["원문 본문"]
        headings = [_heading(line) for line in text.splitlines()]
        kinds = []
        for heading in headings:
            if heading and (not kinds or kinds[-1] != heading[0]):
                kinds.append(heading[0])
        # Repeated requirements/preference headings often indicate several roles
        # combined in one posting. Filling one shared field would mix their rules.
        if any(kinds.count(kind) > 1 for kind in ("req", "pref")):
            continue
        # Flattened HTML tables can put a role name under the requirements header.
        if text.count("모집부문") > 1 and "Representative projects" in text:
            continue
        parsed = parse_sections(text)
        fill = {}
        for field in FIELDS:
            value = parsed.get(field)
            if not (gaps.is_blank(raw.get(field)) and value):
                continue
            lines = [line.removeprefix("- ").strip() for line in value.splitlines()]
            if (len(lines) >= 4 and sum(len(line) < 12 for line in lines) > len(lines) / 2
                    or field == "전형 절차" and any(len(line) < 8 for line in lines)):
                continue
            if all(line.removeprefix("- ") in text for line in value.splitlines()):
                fill[field] = value
        if fill:
            yield job, fill


def run(apply=False, source="saramin"):
    counts = Counter()
    examples = []
    with SessionLocal() as db:
        for job, fields in candidates(db, source):
            counts["공고"] += 1
            for field in fields:
                counts[field] += 1
            if len(examples) < 30:
                examples.append({"id": job.id, "company": job.company,
                                 "title": job.title, "fields": list(fields)})
            if apply:
                raw = dict(job.raw or {})
                log = dict(raw.get("채움 기록") or {})
                for field, value in fields.items():
                    raw[field] = value
                    log[field] = f"저장된 원문 규칙 파서 {today_kst().isoformat()}"
                raw["채움 기록"] = log
                raw["상세 파서 버전"] = PARSER_VERSION
                raw["저장 원문 재분류일"] = today_kst().isoformat()
                if not gaps.is_blank(raw.get("담당 업무")) and not gaps.is_blank(raw.get("필수")):
                    raw["상세 확인일"] = today_kst().isoformat()
                    raw["상세 재조회 결과"] = "업무·필수 확인"
                job.raw = raw
        if apply:
            db.commit()
    return {"mode": "저장" if apply else "미리보기", "counts": dict(counts),
            "examples": examples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--source", choices=("saramin", "jobkorea"), default="saramin")
    args = parser.parse_args()
    print(json.dumps(run(args.apply, args.source), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
