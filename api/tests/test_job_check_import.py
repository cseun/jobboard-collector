from datetime import date

from app.db import SessionLocal
from app.models import Job

URL = "https://www.wanted.co.kr/wd/390001"


def _add(db):
    db.add(Job(source_key=URL, company="테스트회사", title="개발자", status="접수중", deadline_date=date(2026, 12, 20),
               deadline_text="12/20", raw={"마감(KST)": "12/20", "접수 상태": "접수중"}, first_seen=date(2026, 11, 1)))
    db.commit()


def test_preview_changes_nothing_then_apply_closes(admin_client):
    with SessionLocal() as db:
        _add(db)
    body = {"rows": [{"url": URL, "closed": True, "reason": "원티드 마감"}], "apply": False}
    r = admin_client.post("/api/admin/job-check-import", json=body)
    assert r.status_code == 200 and r.json()["마감 처리"] == 1
    with SessionLocal() as db:
        assert db.query(Job).one().status == "접수중"
    body["apply"] = True
    r = admin_client.post("/api/admin/job-check-import", json=body)
    assert r.json()["마감 처리"] == 1
    with SessionLocal() as db:
        assert db.query(Job).one().status.startswith("마감")


def test_due_date_update_and_unknown_url(admin_client):
    with SessionLocal() as db:
        _add(db)
    body = {"rows": [{"url": URL, "closed": False, "due": "2026-12-05"},
                     {"url": "https://www.wanted.co.kr/wd/999999", "closed": True}], "apply": True}
    r = admin_client.post("/api/admin/job-check-import", json=body)
    assert r.json()["마감일 갱신"] == 1 and len(r.json()["건너뜀"]) == 1
    with SessionLocal() as db:
        assert db.query(Job).one().deadline_date == date(2026, 12, 5)


def test_check_plan_lists_only_active_wanted(admin_client):
    with SessionLocal() as db:
        _add(db)
        db.add(Job(source_key="https://www.wanted.co.kr/wd/390002", company="x", title="y", status="마감", raw={}))
        db.commit()
    r = admin_client.get("/api/admin/check-plan?source=wanted")
    assert r.status_code == 200 and r.json()["urls"] == [URL]
