from datetime import date

from app.db import SessionLocal
from app.models import Job
from scripts import role_split as rs

TODAY = date(2026, 11, 30)
URL1 = "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=900001"
URL2 = "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=900002"
BODY = (
    "2026년 11월 테크윙 각 부문 채용\n"
    "Vision SW | 반도체 장비 Vision 응용프로그램 개발 | 신입 | 동탄사업장\n"
    "자격사항 * 신입 * 학력 : 학사 이상 · C/C++, MFC, C# 기반 프로그래밍 역량 보유자\n"
    "우대사항 · 디지털영상처리 역량 보유자\n"
    "IT | 사내 업무시스템(그룹웨어, ERP) 운영 및 개발 | 경력 | 동탄사업장\n"
    "자격사항 * 경력 * 학력 : 전문학사 이상 · MS-SQL, Oracle DB 활용 가능자\n" * 2
)


def _add(db, url, title, body):
    db.add(Job(source_key=url, company="(주)테크윙", title=title, status="접수중", location="경기",
               raw={"구분": "[신규·수집]", "공고명·담당 업무": title, "원문 URL": url, "필수": "x",
                    "원문 본문": body, "최초 수집": TODAY.isoformat(), "기업명": "(주)테크윙", "회사 설명·제품": "반도체 후공정 검사장비 제조"}))


def _raw_of(db, url):
    return dict(db.query(Job).filter(Job.source_key == url).one().raw or {})


def _two_role_reader(text):
    return {"roles": [
        {"title": "Vision SW", "location": "동탄사업장", "tasks": ["반도체 장비 Vision 응용프로그램 개발"],
         "required": ["C/C++, MFC, C# 기반 프로그래밍 역량 보유자"], "preferred": ["디지털영상처리 역량 보유자"]},
        {"title": "IT", "career": "경력", "tasks": ["사내 업무시스템(그룹웨어, ERP) 운영 및 개발"], "required": ["MS-SQL, Oracle DB 활용 가능자"]},
    ]}


def _single_reader(text):
    return {"roles": [{"title": "Vision SW", "required": ["C/C++, MFC, C# 기반 프로그래밍 역량 보유자"]}]}


def test_preview_writes_nothing(client):
    with SessionLocal() as db:
        _add(db, URL1, "2026년 11월 테크윙 각 부문 채용", BODY)
        db.commit()
        out = rs.run_new(db, TODAY, 10, False, _two_role_reader, TODAY)
        assert out["나눔"] == 1 and out["mode"] == "미리보기"
        assert db.query(Job).count() == 1


def test_apply_splits_and_marks_parent(client):
    with SessionLocal() as db:
        _add(db, URL1, "2026년 11월 테크윙 각 부문 채용", BODY)
        db.commit()
        rs.run_new(db, TODAY, 10, True, _two_role_reader, TODAY)
        parent = db.query(Job).filter(Job.source_key == URL1).one()
        assert parent.raw.get("합본 공고 표시")
        titles = sorted(j.title for j in db.query(Job).all() if j.source_key != URL1)
        assert titles == ["2026년 11월 테크윙 각 부문 - IT", "2026년 11월 테크윙 각 부문 - Vision SW"]


def test_single_role_is_marked_checked_and_not_rechecked(client):
    with SessionLocal() as db:
        _add(db, URL2, "Vision SW 신입", BODY)
        db.commit()
        first = rs.run_new(db, TODAY, 10, True, _single_reader, TODAY)
        assert first["단일·건너뜀"] == 1
        second = rs.run_new(db, TODAY, 10, True, _single_reader, TODAY)
        assert second["검사"] == 0


def test_no_date_filter_checks_backlog_and_cap_carries_over(client):
    old = date(2026, 11, 20)
    with SessionLocal() as db:
        _add(db, URL1, "2026년 11월 테크윙 각 부문 채용", BODY)
        db.flush()
        db.query(Job).filter(Job.source_key == URL1).one().raw = {**_raw_of(db, URL1), "최초 수집": old.isoformat()}
        _add(db, URL2, "Vision SW 신입", BODY)
        db.commit()
        first = rs.run_new(db, None, 1, True, _single_reader, TODAY)
        assert first["검사"] == 1
        second = rs.run_new(db, None, 10, True, _single_reader, TODAY)
        assert second["검사"] == 1          # 상한에 걸린 나머지가 다음 실행에서 검사됨
