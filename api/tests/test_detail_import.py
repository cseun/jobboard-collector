from datetime import date

from app.db import SessionLocal
from app.detail_import import build_new_job, merge_existing, new_job_problem
from app.models import Job
from app.schemas import DetailRowIn

TODAY = date(2026, 11, 30)
URL = "https://www.wanted.co.kr/wd/330001"


def row(**kw):
    base = dict(url=URL, source="wanted", company="테스트회사", title="ROS 개발자", status="접수중",
                deadline="12/31", location="서울", career="경력 3년↑", edu="학사", tasks="- 로봇 SW 개발",
                required="- ROS 2 경험", preferred="- C++", process="서류 → 면접", pay="회사 내규",
                benefits="- 식대", body="ROS 2 개발자 모집 본문", company_info={"사업내용": "로봇 제어"},
                company_source="https://example.com/co")
    base.update(kw)
    return DetailRowIn(**base)


def test_new_job_problem_reasons():
    assert new_job_problem(row()) == ""
    assert "필수" in new_job_problem(row(required=""))
    assert "담당 업무" in new_job_problem(row(tasks="원문 확인 필요"))
    assert "원문 본문" in new_job_problem(row(body=""))
    assert "회사 정보" in new_job_problem(row(company_info={}))
    assert "접수 상태" in new_job_problem(row(status="마감"))


def test_build_new_job_has_fields_and_first_seen():
    job = build_new_job(row(), TODAY)
    assert job.source_key == URL and job.company == "테스트회사"
    assert job.first_seen == TODAY
    assert job.raw["필수"] == "- ROS 2 경험"
    assert job.raw["회사 정보"] == {"사업내용": "로봇 제어"}
    assert job.raw["최초 수집"] == "2026-11-30"


def test_merge_existing_fills_only_blanks():
    job = Job(source_key=URL, company="테스트회사", title="ROS 개발자", status="접수중",
              raw={"필수": "기존 필수 값", "우대": "", "담당 업무": "원문 확인 필요", "원문 본문": ""})
    res = merge_existing(job, row(), TODAY)
    assert job.raw["필수"] == "기존 필수 값"           # 이미 있는 값은 그대로
    assert job.raw["우대"] == "- C++"                # 빈칸은 채움
    assert job.raw["담당 업무"] == "- 로봇 SW 개발"    # 자리표시는 빈칸으로 취급
    assert job.raw["원문 본문"] == "ROS 2 개발자 모집 본문"
    assert job.raw["회사 정보"] == {"사업내용": "로봇 제어"}
    assert "필수" in res["skipped"]
    assert job.raw["채움 기록"]["우대"] == "pc 2026-11-30"


def test_endpoint_preview_does_not_write_then_apply_writes(admin_client):
    payload = {"rows": [row().model_dump()], "apply": False}
    r = admin_client.post("/api/admin/job-detail-import", json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["새 공고"] == 1 and r.json()["mode"].startswith("미리보기")
    with SessionLocal() as db:
        assert db.query(Job).filter(Job.source_key == URL).count() == 0

    payload["apply"] = True
    r = admin_client.post("/api/admin/job-detail-import", json=payload)
    assert r.json()["새 공고"] == 1 and r.json()["mode"] == "저장함"
    with SessionLocal() as db:
        saved = db.query(Job).filter(Job.source_key == URL).one()
        assert saved.raw["필수"] == "- ROS 2 경험"


def test_endpoint_rejects_incomplete_new_job(admin_client):
    r = admin_client.post("/api/admin/job-detail-import",
                          json={"rows": [row(body="").model_dump()], "apply": True})
    assert r.status_code == 200
    assert r.json()["새 공고"] == 0
    assert any("원문 본문" in x for x in r.json()["건너뜀"])
