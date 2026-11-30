"""회사명을 시트 「채용공고」 탭의 기업명으로 통일한다. (기본: 미리보기)

    python -m scripts.unify_company_names 채용공고.csv            # 시트 기준 미리보기
    python -m scripts.unify_company_names 채용공고.csv --apply    # 시트 기준 저장
    python -m scripts.unify_company_names --apply                 # 시트 없이 DB 기준 저장(매일 자동 실행용)

시트가 없으면 DB에서 같은 회사의 이름 중 가장 많이 쓰인 것을 대표로 쓴다.

- 같은 회사인지는 법인 표기('(주)', '㈜', '주식회사')와 공백·괄호·가운뎃점·하이픈을 뺀 이름으로 판단한다.
- 시트에 같은 회사가 여러 이름으로 있으면 건너뛰고 목록에 보여 준다(사람이 정해야 함).
- 시트에 없는 회사는 바꾸지 않는다.
- 공고의 company 칸과 raw['기업명'] 칸을 함께 바꾼다.
"""
import argparse
import csv
import re
from collections import Counter, defaultdict


def company_key(name: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사|[\s()·\-]", "", name or "").lower()


def sheet_names(csv_path: str) -> dict[str, Counter]:
    names = defaultdict(Counter)
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            n = (row.get("기업명") or "").strip()
            if n:
                names[company_key(n)][n] += 1
    return names


def db_names(jobs) -> dict[str, Counter]:
    names = defaultdict(Counter)
    for j in jobs:
        if (j.company or "").strip():
            names[company_key(j.company)][j.company.strip()] += 1
    return names


def pick_name(counter: Counter) -> str:
    """시트에서 가장 많이 쓰인 이름. 같은 횟수면 법인 표기('(주)', '㈜', '주식회사')가 앞에 붙은 이름."""
    def rank(item):
        name, cnt = item
        legal_front = bool(re.match(r"\(주\)|㈜|주식회사", name))
        return (-cnt, not legal_front, name)
    return sorted(counter.items(), key=rank)[0][0]


def plan(jobs, names: dict[str, Counter]):
    """jobs 각각에 대해 바꿀 이름을 정한다. 반환: (바꿀 목록, 시트 표기가 갈린 회사 목록(정한 이름 포함))."""
    changes, decided = [], {}
    for j in jobs:
        k = company_key(j.company)
        if k not in names:
            continue
        target = decided.get(k) or pick_name(names[k])
        decided[k] = target
        if j.company != target:
            changes.append((j, j.company, target))
    split = sorted((pick_name(c), dict(c)) for c in names.values() if len(c) > 1)
    return changes, split


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="회사명을 시트 기업명으로 통일(기본: 미리보기)")
    ap.add_argument("csv", nargs="?", default=None)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        jobs = list(db.query(Job).all())
        names = sheet_names(a.csv) if a.csv else db_names(jobs)
        changes, ambiguous = plan(jobs, names)
        pairs = sorted({(old, new) for _, old, new in changes})
        print(f"바꿀 공고 {len(changes)}건, 회사 이름 {len(pairs)}가지")
        for old, new in pairs:
            print(f"  {old}  →  {new}")
        if ambiguous:
            print("표기가 갈린 회사(대표 이름 = 가장 많이 쓰인 것):")
            for chosen, counts in ambiguous:
                print(f"  → {chosen}   {counts}")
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
