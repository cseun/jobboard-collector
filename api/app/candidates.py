"""수집 후보 테이블(collect_candidates) 읽기·쓰기. 상세 읽기 전에 검색·판정 결과를 남기고,
상세 읽기와 저장이 끝난 것만 '완료'로 바꾼다. 같은 날짜 후보는 저장이 끝나면 지운다."""
from sqlalchemy import delete, select

from .models import CollectCandidate, utcnow


def add_candidates(db, run_day: str, items: list[dict]) -> int:
    """items: [{'source_key', 'payload', 'verdict', 'title'}]. 같은 날짜·같은 키는 다시 넣지 않는다."""
    have = set(db.execute(select(CollectCandidate.source_key).where(CollectCandidate.run_day == run_day)).scalars())
    n = 0
    for it in items:
        if it["source_key"] in have:
            continue
        db.add(CollectCandidate(run_day=run_day, source_key=it["source_key"], payload=it["payload"],
                                verdict=it.get("verdict"), title=it.get("title"), status="대기"))
        have.add(it["source_key"])
        n += 1
    db.commit()
    return n


def pending(db, run_day: str, limit: int) -> list[CollectCandidate]:
    return list(db.execute(select(CollectCandidate).where(
        CollectCandidate.run_day == run_day, CollectCandidate.status == "대기"
    ).order_by(CollectCandidate.id).limit(limit)).scalars())


def mark(db, rows: list[CollectCandidate], status: str) -> None:
    for r in rows:
        r.status = status
        r.updated_at = utcnow()
    db.commit()


def clear_day(db, run_day: str) -> int:
    res = db.execute(delete(CollectCandidate).where(CollectCandidate.run_day == run_day))
    db.commit()
    return res.rowcount or 0
