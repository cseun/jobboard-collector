"""PC 백업 이후 바뀐 공고 필드만 내보내고 운영 DB에 충돌 검사 후 적용한다.

PC: python -m scripts.local_patch export --sql backup.sql.gz --out patch.json
서버: python -m scripts.local_patch apply --patch patch.json [--commit]
"""
import argparse
import json
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Job, SharedData
from scripts.import_local_snapshot import rows

FIELDS = ("status", "deadline_text", "deadline_date", "deadline_time", "last_checked")
ABSENT = {"__local_patch_absent__": True}


def encode(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def export(sql: Path, out: Path) -> dict:
    original = {r["source_key"]: r for table, r in rows(sql) if table == "jobs"}
    original_shared = {r["key"]: r["value"] for table, r in rows(sql) if table == "shared_data"}
    changes = []
    shared_changes = []
    with SessionLocal() as db:
        for job in db.scalars(select(Job)):
            before = original.get(job.source_key)
            if before is None:
                continue
            fields = {k: {"before": encode(before.get(k)), "after": encode(getattr(job, k))}
                      for k in FIELDS if encode(before.get(k)) != encode(getattr(job, k))}
            old_raw, new_raw = before.get("raw") or {}, job.raw or {}
            raw = {k: {"before": old_raw[k] if k in old_raw else ABSENT, "after": v}
                   for k, v in new_raw.items() if k not in old_raw or old_raw[k] != v}
            if fields or raw:
                changes.append({"source_key": job.source_key, "fields": fields, "raw": raw})
        for entry in db.scalars(select(SharedData)):
            before = original_shared.get(entry.key, ABSENT)
            after = entry.value
            if before == after:
                continue
            if isinstance(before, dict) and isinstance(after, dict):
                items = {k: {"before": before[k] if k in before else ABSENT, "after": v}
                         for k, v in after.items() if k not in before or before[k] != v}
                if items:
                    shared_changes.append({"key": entry.key, "items": items})
            else:
                shared_changes.append({"key": entry.key, "value": {"before": before, "after": after}})
    payload = {"version": 1, "created_at_utc": datetime.now(timezone.utc).isoformat(),
               "source_snapshot": sql.name, "jobs": changes, "shared_data": shared_changes}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"changed_jobs": len(changes), "changed_shared_data": len(shared_changes), "out": str(out)}


def apply(patch: Path, commit: bool = False) -> dict:
    data = json.loads(patch.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError("지원하지 않는 패치 버전")
    stats = {"jobs_changed": 0, "fields_changed": 0, "shared_changed": 0,
             "conflicts": [], "mode": "적용" if commit else "미리보기"}
    with SessionLocal() as db:
        for change in data["jobs"]:
            job = db.scalar(select(Job).where(Job.source_key == change["source_key"]))
            if job is None:
                stats["conflicts"].append({"source_key": change["source_key"], "field": "공고 없음"})
                continue
            updates = 0
            for field, pair in change["fields"].items():
                if field not in FIELDS:
                    raise ValueError(f"허용되지 않는 공고 필드: {field}")
                current = encode(getattr(job, field))
                if current == pair["after"]:
                    continue
                if current != pair["before"]:
                    stats["conflicts"].append({"source_key": job.source_key, "field": field})
                    continue
                value = date.fromisoformat(pair["after"]) if field == "deadline_date" and pair["after"] else pair["after"]
                setattr(job, field, value)
                updates += 1
            raw = dict(job.raw or {})
            for field, pair in change["raw"].items():
                current = raw[field] if field in raw else ABSENT
                if current == pair["after"]:
                    continue
                if current != pair["before"]:
                    stats["conflicts"].append({"source_key": job.source_key, "field": f"raw.{field}"})
                    continue
                raw[field] = pair["after"]
                updates += 1
            if updates:
                job.raw = raw
                stats["jobs_changed"] += 1
                stats["fields_changed"] += updates
        for change in data.get("shared_data", []):
            entry = db.get(SharedData, change["key"])
            current = entry.value if entry else ABSENT
            if "items" in change:
                if not isinstance(current, dict):
                    stats["conflicts"].append({"shared_key": change["key"], "field": "자료형"})
                    continue
                updated = dict(current)
                count = 0
                for name, pair in change["items"].items():
                    value = updated[name] if name in updated else ABSENT
                    if value == pair["after"]:
                        continue
                    if value != pair["before"]:
                        stats["conflicts"].append({"shared_key": change["key"], "field": name})
                        continue
                    updated[name] = pair["after"]
                    count += 1
                if count:
                    entry.value = updated
                    stats["shared_changed"] += 1
            else:
                pair = change["value"]
                if current == pair["after"]:
                    continue
                if current != pair["before"]:
                    stats["conflicts"].append({"shared_key": change["key"], "field": "value"})
                    continue
                if entry is None:
                    entry = SharedData(key=change["key"], value=pair["after"])
                    db.add(entry)
                else:
                    entry.value = pair["after"]
                stats["shared_changed"] += 1
        if commit and not stats["conflicts"]:
            db.commit()
        else:
            db.rollback()
            if commit and stats["conflicts"]:
                stats["mode"] = "충돌로 전체 미적용"
                for field in ("jobs_changed", "fields_changed", "shared_changed"):
                    stats[f"{field}_would_change"] = stats[field]
                    stats[field] = 0
    stats["conflict_count"] = len(stats["conflicts"])
    stats["conflicts"] = stats["conflicts"][:30]
    return stats


def main():
    parser = argparse.ArgumentParser()
    command = parser.add_subparsers(dest="command", required=True)
    ex = command.add_parser("export")
    ex.add_argument("--sql", type=Path, required=True)
    ex.add_argument("--out", type=Path, required=True)
    ap = command.add_parser("apply")
    ap.add_argument("--patch", type=Path, required=True)
    ap.add_argument("--commit", action="store_true")
    args = parser.parse_args()
    result = export(args.sql, args.out) if args.command == "export" else apply(args.patch, args.commit)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
