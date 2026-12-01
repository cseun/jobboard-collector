from datetime import date

from app.db import SessionLocal
from app.models import Job


def _job(db, key, company, title, first_seen, raw):
    db.add(Job(source_key=key, company=company, title=title, raw=raw, first_seen=first_seen))


def test_export_requires_token_and_returns_companies(client, monkeypatch):
    monkeypatch.setenv("EXPORT_TOKEN", "secret-token")
    with SessionLocal() as db:
        _job(db, "saramin:1", "(주)가나로봇", "로봇 SW", date(2026, 12, 2), {"csn": "123", "근무 위치": "경기 성남"})
        _job(db, "jobkorea:2", "(주)가나로봇", "AI 엔지니어", date(2026, 12, 3), {})
        _job(db, "saramin:3", "(주)옛날회사", "QA", date(2026, 11, 1), {})
        db.commit()
    assert client.get("/api/export/companies", params={"since": "2026-12-01"}).status_code == 401
    assert client.get("/api/export/companies", params={"since": "2026-12-01"},
                      headers={"X-Export-Token": "wrong"}).status_code == 401
    r = client.get("/api/export/companies", params={"since": "2026-12-01"}, headers={"X-Export-Token": "secret-token"})
    assert r.status_code == 200
    body = r.json()
    assert body["회사 수"] == 1
    c = body["회사"][0]
    assert c["회사"] == "(주)가나로봇" and c["공고 수"] == 2 and c["최초 수집일"] == "2026-12-02"
    assert c["csn"] == "123" and c["사이트"] == ["jobkorea", "saramin"]


def test_export_disabled_without_token(client, monkeypatch):
    monkeypatch.delenv("EXPORT_TOKEN", raising=False)
    assert client.get("/api/export/companies", params={"since": "2026-12-01"}).status_code == 404


def test_interview_review_unique_per_source_and_id(client):
    from sqlalchemy.exc import IntegrityError
    from app.models import InterviewReview
    with SessionLocal() as db:
        db.add(InterviewReview(source="saramin", source_id="1", company="가나", raw_text="원문", summary="요약",
                               questions=["자기소개"], rating=4.5, result="합격"))
        db.commit()
        db.add(InterviewReview(source="saramin", source_id="1", company="가나"))
        try:
            db.commit()
            assert False, "같은 (source, source_id)가 두 번 들어가면 안 됨"
        except IntegrityError:
            db.rollback()
        db.add(InterviewReview(source="jobplanet", source_id="1", company="가나"))
        db.commit()
