import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Job, SharedData
from scripts import local_patch


def test_apply_rolls_back_entire_patch_on_conflict(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'server.sqlite'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Job(source_key="saramin:1", company="테스트", status="접수중", raw={"필수": "수기 입력", "우대": ""}))
        db.add(SharedData(key="companies", value={"A": {"업종": "기존 수기"}}))
        db.commit()
    monkeypatch.setattr(local_patch, "SessionLocal", lambda: Session(engine))
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"version": 1, "jobs": [{"source_key": "saramin:1",
        "fields": {"status": {"before": "접수중", "after": "마감"}},
        "raw": {"필수": {"before": "", "after": "ROS2"},
                "우대": {"before": "", "after": "Python"}}}],
        "shared_data": [{"key": "companies", "items": {
            "A": {"before": {"업종": "예전 값"}, "after": {"업종": "새 값"}},
            "B": {"before": local_patch.ABSENT, "after": {"업종": "로봇"}}}}]}), encoding="utf-8")
    preview = local_patch.apply(patch)
    assert preview["conflict_count"] == 2 and preview["jobs_changed"] == 1
    with Session(engine) as db:
        assert db.scalar(db.query(Job).filter(Job.source_key == "saramin:1").statement).status == "접수중"
    applied = local_patch.apply(patch, commit=True)
    assert applied["conflict_count"] == 2 and applied["shared_changed"] == 0
    assert applied["shared_changed_would_change"] == 1
    assert applied["mode"] == "충돌로 전체 미적용"
    with Session(engine) as db:
        job = db.scalar(db.query(Job).filter(Job.source_key == "saramin:1").statement)
        assert job.status == "접수중"
        assert job.raw["필수"] == "수기 입력"
        assert job.raw["우대"] == ""
        assert db.get(SharedData, "companies").value == {"A": {"업종": "기존 수기"}}
