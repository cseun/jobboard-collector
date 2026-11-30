from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from datetime import datetime

from app.models import Base, Job


def _session():
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    return Session(bind=eng)


def _job(key: str) -> Job:
    return Job(source_key=key, company="A", title="t", raw={"원문 URL": key})


def test_deleted_jobs_are_hidden_by_default_and_visible_with_include_deleted():
    db = _session()
    a, b = _job("https://x/1"), _job("https://x/2")
    db.add_all([a, b]); db.commit()
    b.deleted_at = datetime(2026, 11, 30)
    db.commit()
    visible = db.execute(select(Job)).scalars().all()
    assert [j.source_key for j in visible] == ["https://x/1"]
    everything = db.execute(select(Job).execution_options(include_deleted=True)).scalars().all()
    assert len(everything) == 2


def test_collect_known_keys_include_deleted_postings():
    from scripts.collect import known_keys
    db = _session()
    a, b = _job("https://x/1"), _job("https://x/2")
    db.add_all([a, b]); db.commit()
    b.deleted_at = datetime(2026, 11, 30)
    db.commit()
    assert known_keys(db) == {"https://x/1", "https://x/2"}
