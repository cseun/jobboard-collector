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
