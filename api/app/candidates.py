"""수집 후보 테이블(collect_candidates) 읽기·쓰기.

- 공고 수집: judge_state가 1(합격)·2(애매)·3(불합격). 3은 상세를 보지 않는다.
- 상세 수집: judge_state가 1·2인 것만 detail_state를 '완료'로 바꾼다.
- 회사 정보: company_state를 '완료/미완료/해당없음/제외' 중 하나로 남긴다.
"""
from sqlalchemy import delete, func, select

from .models import CollectCandidate, utcnow

JUDGE_PASS = (1, 2)


def add_candidates(db, run_day: str, items: list[dict]) -> int:
    """items: [{'source_key','url','payload','verdict','title','judge_state'}]. 같은 날짜·같은 키는 다시 넣지 않는다."""
    have = set(db.execute(select(CollectCandidate.source_key).where(CollectCandidate.run_day == run_day)).scalars())
    n = 0
    for it in items:
        if it["source_key"] in have:
            continue
        state = int(it.get("judge_state", 1))
        db.add(CollectCandidate(run_day=run_day, source_key=it["source_key"], url=it.get("url") or "",
                                payload=it["payload"], verdict=it.get("verdict"), title=it.get("title"),
                                judge_state=state,
                                detail_state="미진행" if state in JUDGE_PASS else "해당없음",
                                company_state="미진행" if state in JUDGE_PASS else "해당없음"))
        have.add(it["source_key"])
        n += 1
    db.commit()
    return n


def count_day(db, run_day: str) -> int:
    return db.execute(select(func.count()).select_from(CollectCandidate).where(CollectCandidate.run_day == run_day)).scalar() or 0


def pending_detail(db, run_day: str, limit: int) -> list[CollectCandidate]:
    """상세 수집이 아직인 합격·애매 후보."""
    return list(db.execute(select(CollectCandidate).where(
        CollectCandidate.run_day == run_day,
        CollectCandidate.judge_state.in_(JUDGE_PASS),
        CollectCandidate.detail_state == "미진행",
    ).order_by(CollectCandidate.id).limit(limit)).scalars())


def mark_detail(db, rows: list[CollectCandidate], company_states: dict[int, str]) -> None:
    for r in rows:
        r.detail_state = "완료"
        r.company_state = company_states.get(r.id, "미진행")
        r.updated_at = utcnow()
    db.commit()


def clear_day(db, run_day: str) -> int:
    res = db.execute(delete(CollectCandidate).where(CollectCandidate.run_day == run_day))
    db.commit()
    return res.rowcount or 0
