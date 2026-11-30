"""회사명을 시트 「채용공고」 탭의 기업명으로 통일한다. (기본: 미리보기)

    python -m scripts.unify_company_names 채용공고.csv            # 미리보기
    python -m scripts.unify_company_names 채용공고.csv --apply    # 저장

- 같은 회사인지는 법인 표기('(주)', '㈜', '주식회사')와 공백·괄호·가운뎃점·하이픈을 뺀 이름으로 판단한다.
- 시트에 같은 회사가 여러 이름으로 있으면 건너뛰고 목록에 보여 준다(사람이 정해야 함).
- 시트에 없는 회사는 바꾸지 않는다.
- 공고의 company 칸과 raw['기업명'] 칸을 함께 바꾼다.
"""
import argparse
import csv
import re
from collections import defaultdict


def company_key(name: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사|[\s()·\-]", "", name or "").lower()


def sheet_names(csv_path: str) -> dict[str, set[str]]:
    names = defaultdict(set)
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            n = (row.get("기업명") or "").strip()
            if n:
                names[company_key(n)].add(n)
    return names


def plan(jobs, names: dict[str, set[str]]):
    """jobs 각각에 대해 바꿀 이름을 정한다. 반환: (바꿀 목록, 애매해서 건너뛴 회사 목록)."""
    changes, ambiguous = [], []
    for j in jobs:
        k = company_key(j.company)
        if k not in names:
            continue
        if len(names[k]) > 1:
            ambiguous.append((k, sorted(names[k])))
            continue
        target = next(iter(names[k]))
        if j.company != target:
            changes.append((j, j.company, target))
    return changes, sorted({tuple(a[1]) for a in ambiguous})


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="회사명을 시트 기업명으로 통일(기본: 미리보기)")
    ap.add_argument("csv")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    names = sheet_names(a.csv)
    with SessionLocal() as db:
        jobs = list(db.query(Job).all())
        changes, ambiguous = plan(jobs, names)
        pairs = sorted({(old, new) for _, old, new in changes})
        print(f"바꿀 공고 {len(changes)}건, 회사 이름 {len(pairs)}가지")
        for old, new in pairs:
            print(f"  {old}  →  {new}")
        if ambiguous:
            print("건너뜀(시트에 이름이 여러 개라 사람이 정해야 함):", ambiguous)
        if not a.apply:
            print("→ 저장하려면 --apply")
            return 0
        for j, _old, new in changes:
            j.company = new
            raw = dict(j.raw or {})
            if "기업명" in raw:
                raw["기업명"] = new
            j.raw = raw
        db.commit()
        print(f"저장 완료: {len(changes)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
