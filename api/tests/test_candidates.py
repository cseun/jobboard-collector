from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.candidates import add_candidates, clear_day, count_day, mark_detail, pending_detail
from app.models import Base, CollectCandidate


def _db():
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    return Session(bind=eng)


def _item(i, state):
    return {"source_key": f"saramin:{i}", "url": f"https://x/{i}", "payload": {"id": str(i), "csn": "c"}, "verdict": "○", "title": f"공고 {i}", "judge_state": state}


def test_only_pass_and_maybe_go_to_detail_and_resume():
    db = _db()
    items = [_item(0, 1), _item(1, 2), _item(2, 3), _item(3, 1), _item(4, 2)]
    assert add_candidates(db, "2026-12-01", items) == 5
    assert add_candidates(db, "2026-12-01", items) == 0
    assert count_day(db, "2026-12-01") == 5
    first = pending_detail(db, "2026-12-01", 2)
    assert [c.source_key for c in first] == ["saramin:0", "saramin:1"]
    mark_detail(db, first, {first[0].id: "완료", first[1].id: "미완료"})
    rest = pending_detail(db, "2026-12-01", 10)
    assert [c.source_key for c in rest] == ["saramin:3", "saramin:4"]        # 불합격(3번 아님: saramin:2)은 제외
    done = db.execute(select(CollectCandidate).where(CollectCandidate.source_key == "saramin:2")).scalar_one()
    assert done.judge_state == 3 and done.detail_state == "해당없음"
    assert clear_day(db, "2026-12-01") == 5


def test_unjudged_candidates_stay_pending_and_never_go_to_detail():
    db = _db()
    add_candidates(db, "2026-12-02", [_item(0, 1), _item(1, 0), _item(2, 2)])
    assert [c.source_key for c in pending_detail(db, "2026-12-02", 10)] == ["saramin:0", "saramin:2"]
