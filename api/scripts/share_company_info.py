"""같은 회사의 회사 정보를 공고 사이에 공유한다. 빈칸만 채운다. (기본: 미리보기)

    python -m scripts.share_company_info            # 미리보기
    python -m scripts.share_company_info --apply    # 저장

- 같은 회사는 기업명(법인 표기·공백 제외)이 같은 것으로 본다. 회사명은 먼저 통일해 둔다.
- 회사 정보가 가장 풍부한 공고의 값을 원본으로 쓴다.
- 대상 칸: 회사 정보(없거나 비어 있을 때), 회사 설명·제품, 규모·사원수, 회사 정보 출처.
- 이미 값이 있는 칸은 건드리지 않는다. 채운 곳은 '채움 기록'에 남긴다.
"""
import argparse
import re
from collections import defaultdict
from datetime import date


def company_key(name: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사|[\s()·\-]", "", name or "").lower()


def is_blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, (list, dict)):
        return not v
    return str(v).strip() in ("", "미확인", "-", "원문 확인 필요")


def richness(raw: dict) -> int:
    info = raw.get("회사 정보") or {}
    return (len(info) if isinstance(info, dict) else 0) + sum(0 if is_blank(raw.get(k)) else 1 for k in ("회사 설명·제품", "규모·사원수"))


def plan(jobs):
    """반환: [(job, 채울 칸 dict)]"""
    groups = defaultdict(list)
    for j in jobs:
        groups[company_key(j.company)].append(j)
    out = []
    for members in groups.values():
        src = max(members, key=lambda j: richness(j.raw or {}))
        sraw = src.raw or {}
        if richness(sraw) == 0:
            continue
        for j in members:
            if j is src:
                continue
            raw = j.raw or {}
            fill = {}
            if is_blank(raw.get("회사 정보")) and not is_blank(sraw.get("회사 정보")):
                fill["회사 정보"] = dict(sraw["회사 정보"])
                fill["회사 정보 출처"] = sraw.get("회사 정보 출처") or ""
            for k in ("회사 설명·제품", "규모·사원수"):
                if is_blank(raw.get(k)) and not is_blank(sraw.get(k)):
                    fill[k] = sraw[k]
            if fill:
                out.append((j, fill))
    return out


def apply(db, changes, today: date) -> None:
    for j, fill in changes:
        raw = dict(j.raw or {})
        log = dict(raw.get("채움 기록") or {})
        for k, v in fill.items():
            raw[k] = v
            log[k] = f"회사 정보 공유 {today.isoformat()}"
        raw["채움 기록"] = log
        j.raw = raw
    db.commit()


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="같은 회사의 회사 정보 빈칸 채우기(기본: 미리보기)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        jobs = list(db.query(Job).all())
        changes = plan(jobs)
        cells = defaultdict(int)
        for _, fill in changes:
            for k in fill:
                cells[k] += 1
        print(f"채울 공고 {len(changes)}건 · 칸별: {dict(cells)}")
        for j, fill in changes[:10]:
            print(f"  예: id {j.id} | {j.company} | 채울 칸 {list(fill)}")
        if not a.apply:
            print("→ 저장하려면 --apply")
            return 0
        apply(db, changes, date.today())
        print(f"저장 완료: {len(changes)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
