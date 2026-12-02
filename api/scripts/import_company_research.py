"""Import manually checked, account-private company research into the board.

Example (run inside api container after copying the JSON file):
python -m scripts.import_company_research --email user@example.com \
  --input /srv/files/company_research.json --apply
"""

import argparse
import json
from pathlib import Path

from sqlalchemy import select

from app import config
from app.db import SessionLocal
from app.models import Document, User, utcnow


def import_research(path: Path, email: str, apply: bool = False) -> dict:
    return apply_payload(json.loads(path.read_text(encoding="utf-8")), email, apply)


def apply_payload(payload: dict, email: str, apply: bool = False) -> dict:
    companies = payload.get("companies")
    if not isinstance(companies, list) or not companies:
        raise ValueError("companies must be a nonempty list")
    if any(not isinstance(c, dict) or not c.get("board_company") for c in companies):
        raise ValueError("each company requires board_company")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            raise ValueError("user email was not found")
        collection = f"data/users/{user.id}"
        row = db.get(Document, (collection, "companyResearch"))
        prior = ((row.value or {}).get("v") or {}) if row else {}
        merged = {c["board_company"]: c for c in prior.get("companies", [])}
        for company in companies:
            merged[company["board_company"]] = company
        value = {"v": {"checked_at_kst": payload.get("checked_at_kst"),
                       "companies": list(merged.values())}, "at": utcnow().isoformat()}
        size = len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
        if size > config.MAX_KV_BYTES:
            raise ValueError(f"private document too large: {size} bytes")
        result = {"user_id": user.id, "companies": len(merged), "bytes": size,
                  "updated": len(companies), "applied": apply}
        if apply:
            if row is None:
                db.add(Document(collection=collection, doc_id="companyResearch",
                                owner_id=user.id, value=value))
            else:
                row.value = value
                row.updated_at = utcnow()
            db.commit()
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True, help="board account email")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(import_research(args.input, args.email, args.apply), ensure_ascii=False))


if __name__ == "__main__":
    main()
