from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.candidates import add_candidates, clear_day, mark, pending
from app.models import Base, CollectCandidate


def _db():
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    return Session(bind=eng)


def test_candidates_resume_and_clear():
    db = _db()
    items = [{"source_key": f"saramin:{i}", "payload": {"id": str(i)}, "verdict": "○", "title": f"공고 {i}"} for i in range(5)]
    assert add_candidates(db, "2026-12-01", items) == 5
    assert add_candidates(db, "2026-12-01", items) == 0          # 같은 날 다시 넣어도 중복 없음
    first = pending(db, "2026-12-01", 2)
    assert [c.source_key for c in first] == ["saramin:0", "saramin:1"]
    mark(db, first, "완료")
    assert [c.source_key for c in pending(db, "2026-12-01", 10)] == ["saramin:2", "saramin:3", "saramin:4"]
    assert clear_day(db, "2026-12-01") == 5
    assert db.execute(select(CollectCandidate)).scalars().all() == []
