from datetime import date

from app.models import Job
from app.db import SessionLocal
from scripts import backfill_details as bd


TODAY = date(2026, 11, 27)


def _job(raw=None):
    return Job(source_key="https://www.jobkorea.co.kr/Recruit/GI_Read/123", company="에이로봇", title="로봇 SW",
               status="접수중", raw=raw or {"기업명": "에이로봇", "원문 URL": "https://www.jobkorea.co.kr/Recruit/GI_Read/123"})


def test_verified_backfill_fills_blanks_without_overwriting_user_value():
    j = _job({"필수": "- 사용자가 확인한 조건", "원문 본문": ""})
    info = {"text": "담당 업무\n로봇 SW 개발\n필수 요건\nROS2 경험\n우대 사항\nGit 경험", "images": [], "is_image": False}
    assert bd.fill(j, info, TODAY) == "본문 저장"                 # 항목 칸은 규칙으로 채우지 않는다(AI 상세 확인이 채움)
    assert j.raw["필수"] == "- 사용자가 확인한 조건" and "담당 업무" not in j.raw
    assert j.raw["원문 본문"].startswith("담당 업무")


def test_image_or_missing_body_stays_unclassified():
    j = _job()
    assert bd.fill(j, {"text": "", "images": ["https://example.org/posting.png"], "is_image": True,
                       "company_name": "(주)에이로봇", "company_fields": {"업종": "산업용 로봇 제조업", "사원수": "54명"}}, TODAY) == "이미지 OCR 검증 대기"
    assert "필수" not in j.raw and j.raw["이미지 주소"] == ["https://example.org/posting.png"]
    assert j.raw["회사 정보"]["업종"] == "산업용 로봇 제조업"
    assert j.raw["상세 재조회 시도"] == 1


def test_failed_job_can_be_retried_after_parser_change_and_closed_job_is_not_enriched(client):
    with SessionLocal() as db:
        j = _job({"상세 재조회 시도": 2, "상세 재조회 결과": "본문 별도 로딩 또는 읽기 실패"})
        db.add(j)
        db.commit()
        assert bd.targets(db, TODAY, 10) == []
        assert [x.id for x in bd.targets(db, TODAY, 10, ("jobkorea",), True)] == [j.id]

    calls = []
    def fetch(url):
        calls.append(url)
        return '<meta name="description" content="마감일 : 2026-11-20">'

    out = bd.run(apply=True, max_n=1, fetch=fetch, ref=TODAY, sources=("jobkorea",), retry_failed=True)
    assert out["결과"] == {"마감": 1} and out["사이트 요청"] == 1
    assert len(calls) == 1
    with SessionLocal() as db:
        j = db.query(Job).one()
        assert j.status == "마감" and "원문 본문" not in j.raw


def test_missing_source_body_is_prioritized_before_limit(client):
    with SessionLocal() as db:
        empty = _job({"원문 본문": ""})
        saved = _job({"원문 본문": "주요업무\n로봇 개발\n필수 요건\nC++ 경험"})
        saved.source_key = "https://www.jobkorea.co.kr/Recruit/GI_Read/124"
        db.add_all([empty, saved])
        db.commit()
        assert [j.id for j in bd.targets(db, TODAY, 1)] == [empty.id]
        assert [j.id for j in bd.targets(db, TODAY, 1, missing_body_only=True)] == [empty.id]


def test_retry_errors_only_retries_once_on_same_day(client):
    with SessionLocal() as db:
        retry = _job({"상세 재조회 결과": "요청 오류", "상세 재조회일": TODAY.isoformat(), "상세 재조회 시도": 1})
        image = _job({"상세 재조회 결과": "이미지 OCR 검증 대기", "상세 재조회일": TODAY.isoformat(), "상세 재조회 시도": 1})
        image.source_key = "https://www.jobkorea.co.kr/Recruit/GI_Read/124"
        db.add_all([retry, image])
        db.commit()
        assert bd.targets(db, TODAY, 10, retry_errors=False) == []
        assert [j.id for j in bd.targets(db, TODAY, 10, retry_errors=True)] == [retry.id]
        retry.raw = {**retry.raw, "상세 재조회 시도": 2}
        db.commit()
        assert bd.targets(db, TODAY, 10, retry_errors=True) == []


def test_focus_selects_ax_ai_vision_robot_sw_only():
    j_hit = _job({"직무 분류": ["로봇 SW"], "분야": []})
    j_hit.title = "머신비전 SW 개발자"
    j_miss = _job({"직무 분류": ["영업"], "분야": []})
    j_miss.title = "영업 대리"
    assert bd.FOCUS_RE.search(bd.focus_text(j_hit))
    assert not bd.FOCUS_RE.search(bd.focus_text(j_miss))
    assert bd.FOCUS_RE.search("ROS2 개발")
