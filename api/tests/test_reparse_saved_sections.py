from app.db import SessionLocal
from app.models import Job
from scripts.reparse_saved_sections import candidates, run


def test_reparse_only_fills_blank_fields_from_saved_source(client):
    source = "담당 업무\n로봇 제어\n필수 요건\nC++ 경험\n우대 사항\nROS2 경험"
    with SessionLocal() as db:
        job = Job(source_key="https://www.saramin.co.kr/zf_user/jobs/view?rec_idx=123",
                  company="로봇회사", title="로봇 개발", status="접수중",
                  raw={"원문 본문": source, "필수": "사용자가 검수한 필수 요건"})
        db.add(job)
        db.commit()
        job_id = job.id
        assert [set(fields) for _, fields in candidates(db)] == [{"담당 업무", "우대"}]

    assert run(apply=False)["counts"] == {"공고": 1, "담당 업무": 1, "우대": 1}
    assert run(apply=True)["counts"]["공고"] == 1
    with SessionLocal() as db:
        raw = db.get(Job, job_id).raw
        assert raw["필수"] == "사용자가 검수한 필수 요건"
        assert raw["담당 업무"] == "- 로봇 제어"
        assert raw["우대"] == "- ROS2 경험"
