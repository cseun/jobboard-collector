"""저장된 공고 제목의 문장 어미(입니다·합니다 등)를 정리한다. (기본: 미리보기)

    python -m scripts.clean_titles            # 미리보기: 바뀔 제목 목록
    python -m scripts.clean_titles --apply    # 저장 (먼저 pg_dump 백업)

바뀌는 칸: 공고 제목(title)과 raw['공고명·담당 업무'].
"""
import argparse

from app.title_clean import clean_title


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="공고 제목 어미 정리(기본: 미리보기)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        changes = []
        for j in db.query(Job).all():
            new = clean_title(j.title or "")
            if new and new != (j.title or ""):
                changes.append((j, new))
        print(f"바뀔 제목 {len(changes)}건")
        for j, new in changes[:30]:
            print(f"  id {j.id} | {j.title[:40]}  →  {new[:40]}")
        if not a.apply:
            print("→ 저장하려면 --apply")
            return 0
        for j, new in changes:
            j.title = new
            raw = dict(j.raw or {})
            if "공고명·담당 업무" in raw:
                raw["공고명·담당 업무"] = new
            j.raw = raw
        db.commit()
        print(f"저장 완료: {len(changes)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
