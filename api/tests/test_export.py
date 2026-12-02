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


def test_interview_import_requires_token_and_upserts(client, monkeypatch):
    monkeypatch.setenv("IMPORT_TOKEN", "imp-token")
    item = {"회사": "(주)펨트론", "결과": "합격", "작성일": "2025.07.25", "직무·기술": "C#, C++",
            "시기": "2025년 하반기", "경력": "1-3년차", "전반적 평가": "긍정적", "난이도": "보통",
            "면접 유형": ["직무·인성 면접"], "면접 인원": "지원자 1명", "전형·진행": "1대 다",
            "질문": ["개발 과정은?"], "TIP": "팁 없음", "요약": "하드웨어 연동 개발 경험을 묻는 기술 면접. 개발 과정을 자세히 물음."}
    body = {"source": "saramin", "filter": "연구개발", "items": [item]}
    assert client.post("/api/import/interviews", json=body).status_code == 401
    h = {"X-Import-Token": "imp-token"}
    r1 = client.post("/api/import/interviews", json=body, headers=h)
    assert r1.status_code == 200 and r1.json()["새로 저장"] == 1
    r2 = client.post("/api/import/interviews", json=body, headers=h)
    assert r2.json()["새로 저장"] == 0 and r2.json()["갱신"] == 1
    with SessionLocal() as db:
        from sqlalchemy import func, select
        from app.models import InterviewReview as IR
        assert db.scalar(select(func.count()).select_from(IR)) == 1
        row = db.scalar(select(IR))
        assert row.result == "합격" and row.questions == ["개발 과정은?"] and "개발 과정은?" in row.raw_text
        assert row.summary.startswith("하드웨어 연동")


def test_company_research_import_needs_token_and_email(client, monkeypatch):
    monkeypatch.setenv("IMPORT_TOKEN", "imp-token")
    body = {"email": "nobody@example.com", "companies": [{"board_company": "가나로봇", "잡플래닛": {"총점": "4.1"}}]}
    assert client.post("/api/import/company-research", json=body).status_code == 401
    h = {"X-Import-Token": "imp-token"}
    assert client.post("/api/import/company-research", json={"companies": []}, headers=h).status_code == 400
    assert client.post("/api/import/company-research", json=body, headers=h).status_code == 400


def test_review_summary_import_merges_once(client, monkeypatch):
    monkeypatch.setenv("IMPORT_TOKEN", "imp-token")
    body = {"company": "(주)펨트론", "rows": [{"src": "사람인", "url": "https://www.saramin.co.kr/zf_user/interview-review?company_nm=펨트론&d=2026-12-03",
                                              "role": "로봇(2026)", "flow": "직무·인성 면접 · PT 면접", "qs": "입사하면 할 일", "tips": "분위기는 유하나 질문은 어려움", "n": 1}]}
    assert client.post("/api/import/review-summary", json=body).status_code == 401
    h = {"X-Import-Token": "imp-token"}
    r1 = client.post("/api/import/review-summary", json=body, headers=h)
    assert r1.status_code == 200 and r1.json()["새로 반영한 후기"] == 1
    r2 = client.post("/api/import/review-summary", json=body, headers=h)
    assert r2.json()["새로 반영한 후기"] == 0
    with SessionLocal() as db:
        from app.models import SharedData
        rows = db.get(SharedData, "interviews").value
        assert any(r.get("기업") == "(주)펨트론" and "PT 면접" in r.get("전형 흐름", "") for r in rows)
