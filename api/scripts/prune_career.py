"""AX·AI·로봇·비전 직무는 그대로 두고, 나머지 직무는 요구 경력이 3년 이상인 공고를 삭제 표시한다.

    python -m scripts.prune_career                 # 미리보기: 삭제될 목록만 보여 줌 (저장 안 함)
    python -m scripts.prune_career --apply         # 삭제 표시 (행은 남고 보드에서만 숨김)

- 경력 판정은 수집기와 같은 규칙(collect.career_min): '경력 N년 이상' → N, '신입'·'경력무관' → 0.
- 연차를 알 수 없는 공고는 지우지 않는다(명확히 3년 이상인 것만).
- 내 개인 데이터가 참조하는 공고는 지우지 않는다(cleanup_excluded와 같은 기준).
"""
import argparse
import json

MIN_YEARS = 3
KEEP_CATS = {"로봇 SW(제어·ROS)", "비전·영상처리 SW", "AI·LLM·AX"}
DROP_CATS: set[str] = set()   # --drop-cat 으로 지정한 직무 분류는 경력과 상관없이 삭제(유지 직무가 함께 있으면 유지)


def decide(raw: dict, career_min_fn) -> str:
    """'keep' | 'delete' | 'unknown' 중 하나. 유지 직무는 항상 keep."""
    cats = set(raw.get("직무 분류") or [])
    if cats & KEEP_CATS:
        return "keep"
    if cats & DROP_CATS:
        return "delete"
    text = raw.get("신입·경력(원문)") or raw.get("신입·경력") or ""
    years = career_min_fn(text)
    if years is None:
        return "unknown"
    return "delete" if years >= MIN_YEARS else "keep"


def main(argv=None) -> int:
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Job
    from scripts.collect import career_min
    from scripts.cleanup_excluded import user_text, is_referenced
    from app.models import utcnow
    ap = argparse.ArgumentParser(description="유지 직무 밖의 3년 이상 경력 공고 삭제 표시(기본: 미리보기)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--drop-cat", action="append", default=[], help="경력과 상관없이 삭제할 직무 분류(여러 번 지정 가능). 예: 웹·앱·서버")
    a = ap.parse_args(argv)
    DROP_CATS.update(a.drop_cat)
    counts = {"keep": 0, "delete": 0, "unknown": 0, "보호(개인 데이터 참조)": 0}
    rows = []
    with SessionLocal() as db:
        text = user_text(db)
        for j in db.execute(select(Job).order_by(Job.id)).scalars():
            if j.deleted_at is not None:
                continue
            raw = dict(j.raw or {})
            d = decide(raw, career_min)
            if d == "delete" and is_referenced(j, text):
                counts["보호(개인 데이터 참조)"] += 1
                continue
            counts[d] += 1
            if d == "delete":
                rows.append({"job_no": j.job_no, "회사": j.company, "제목": (j.title or "")[:50],
                             "직무": raw.get("직무 분류") or [], "경력": raw.get("신입·경력(원문)") or raw.get("신입·경력") or ""})
                if a.apply:
                    j.deleted_at = utcnow()
        if a.apply:
            db.commit()
    print(json.dumps({"mode": "저장함(삭제 표시)" if a.apply else "미리보기", "건수": counts,
                      "삭제 대상(최대 150)": rows[:150]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
