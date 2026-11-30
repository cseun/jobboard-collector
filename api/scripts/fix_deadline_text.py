"""깨진 마감 문구(예: '11/26 1112448:00:00')를 날짜 부분('11/26')으로 되돌린다. (기본: 미리보기)

    python -m scripts.fix_deadline_text            # 미리보기
    python -m scripts.fix_deadline_text --apply    # 저장 (먼저 pg_dump 백업)

- 깨진 형식: 'M/D' 뒤에 붙은 긴 숫자와 ':00:00'.
- 앞부분 날짜의 M/D가 deadline_date와 같을 때만 고친다. 다르면 건너뛰고 목록으로 보여 준다.
- 정상 문구(예: 12/19, 11/30 23:59, 상시)는 건드리지 않는다.
"""
import argparse
import re

BROKEN = re.compile(r"^(\d{1,2}/\d{1,2})\s+\d{6,}:\d{2}:\d{2}$")


def clean_due_text(text: str) -> str:
    """깨진 문구면 앞의 날짜만, 아니면 그대로 돌려준다."""
    t = (text or "").strip()
    m = BROKEN.match(t)
    return m.group(1) if m else t


def is_broken(text: str) -> bool:
    return bool(BROKEN.match((text or "").strip()))


def plan(jobs):
    """반환: (고칠 목록[(job, 새 문구)], 날짜가 안 맞아 건너뛴 목록[(job, 사유)])"""
    fix, skip = [], []
    for j in jobs:
        if not is_broken(j.deadline_text):
            continue
        new = clean_due_text(j.deadline_text)
        md = f"{j.deadline_date.month}/{j.deadline_date.day}" if j.deadline_date else ""
        if md and new == md:
            fix.append((j, new))
        else:
            skip.append((j, f"앞 날짜 {new} / 마감일 {md or '없음'}"))
    return fix, skip


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="깨진 마감 문구를 날짜로 되돌리기(기본: 미리보기)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        jobs = list(db.query(Job).all())
        fix, skip = plan(jobs)
        print(f"고칠 공고 {len(fix)}건 · 건너뜀 {len(skip)}건")
        for j, new in fix[:15]:
            print(f"  id {j.id} | {j.company} | {j.deadline_text} → {new}")
        if skip:
            print("건너뜀(날짜가 맞지 않음, 사람이 확인):")
            for j, why in skip:
                print(f"  id {j.id} | {j.company} | {j.deadline_text} | {why}")
        if not a.apply:
            print("→ 저장하려면 --apply")
            return 0
        for j, new in fix:
            j.deadline_text = new
            raw = dict(j.raw or {})
            raw["마감(KST)"] = new
            log = dict(raw.get("채움 기록") or {})
            log["마감 문구"] = "깨진 문구 정리"
            raw["채움 기록"] = log
            j.raw = raw
        db.commit()
        print(f"저장 완료: {len(fix)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
