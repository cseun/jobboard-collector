"""사이트가 다른 같은 공고(같은 회사·비슷한 제목·같은 직무·같은 경력·같은 담당 업무·같은 마감일)를 찾아 하나만 남기고 삭제 표시한다.

    python -m scripts.dedupe_cross_site            # 미리보기: 묶음과 남길 공고만 보여 줌
    python -m scripts.dedupe_cross_site --apply    # 나머지는 삭제 표시(행은 남음)

- 남길 공고: 칸이 더 많이 채워진 것, 같으면 번호가 작은 것.
- 합본 원본·직무별 공고는 건드리지 않는다. 내 개인 데이터가 참조하는 공고는 건드리지 않는다.
"""
import argparse
import difflib
import json
import re
from collections import defaultdict

FILLED = ("담당 업무", "필수", "우대", "학력 요건", "복지", "원문 본문")


def norm(s: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사|\(유\)|[\s·()（）\-_/,.]", "", s or "").lower()


def similar(a: str, b: str, ratio: float = 0.85) -> bool:
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= ratio


def score(raw: dict) -> int:
    return sum(1 for k in FILLED if str(raw.get(k) or "").strip())


def same_posting(a: dict, b: dict, career_min_fn) -> bool:
    """a, b: {'company','title','cats','career','tasks','deadline'} 모양."""
    if norm(a["company"]) != norm(b["company"]):
        return False
    if not similar(a["title"], b["title"]):
        return False
    if set(a["cats"]) != set(b["cats"]) or not a["cats"]:
        return False
    if career_min_fn(a["career"]) != career_min_fn(b["career"]):
        return False
    if not a["tasks"] or not b["tasks"] or not similar(a["tasks"], b["tasks"]):
        return False
    return bool(a["deadline"]) and a["deadline"] == b["deadline"]


def main(argv=None) -> int:
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Job, utcnow
    from scripts.collect import career_min
    from scripts.cleanup_excluded import user_text, is_referenced
    ap = argparse.ArgumentParser(description="사이트 사이 같은 공고 정리(기본: 미리보기)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        text = user_text(db)
        jobs = [j for j in db.execute(select(Job).order_by(Job.id)).scalars()
                if j.deleted_at is None and not (j.raw or {}).get("합본 공고 표시") and not (j.raw or {}).get("직무별 공고 키")]
        groups = defaultdict(list)
        for j in jobs:
            raw = j.raw or {}
            info = {"job": j, "company": j.company or "", "title": j.title or "",
                    "cats": raw.get("직무 분류") or [], "career": raw.get("신입·경력(원문)") or raw.get("신입·경력") or "",
                    "tasks": raw.get("담당 업무") or "", "deadline": j.deadline_date.isoformat() if j.deadline_date else ""}
            groups[norm(j.company)].append(info)
        plan, losers = [], []
        for members in groups.values():
            if len(members) < 2:
                continue
            used = set()
            for i, x in enumerate(members):
                if i in used:
                    continue
                cluster = [x]
                for k in range(i + 1, len(members)):
                    if k not in used and same_posting(x, members[k], career_min):
                        cluster.append(members[k]); used.add(k)
                if len(cluster) < 2:
                    continue
                cluster.sort(key=lambda m: (-score(m["job"].raw or {}), m["job"].job_no or m["job"].id))
                keep, rest = cluster[0], cluster[1:]
                safe = [m for m in rest if not is_referenced(m["job"], text)]
                plan.append({"유지": f"{keep['job'].job_no} {keep['company']} — {keep['title'][:40]}",
                             "삭제": [f"{m['job'].job_no} {m['title'][:40]}" for m in safe]})
                losers.extend((keep, m) for m in safe)
        if a.apply:
            for keep, m in losers:
                raw = dict(m["job"].raw or {})
                raw["중복 정리"] = {"유지": keep["job"].job_no, "날짜": utcnow().isoformat()}
                m["job"].raw = raw
                m["job"].deleted_at = utcnow()
            db.commit()
    print(json.dumps({"mode": "저장함(삭제 표시)" if a.apply else "미리보기", "묶음 수": len(plan),
                      "삭제 대상 수": sum(len(p["삭제"]) for p in plan), "묶음(최대 100)": plan[:100]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
