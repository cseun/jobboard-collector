from datetime import date

from app.alerts import KEY as ALERT_KEY
from app.db import SessionLocal
from app.models import Job, SharedData
from scripts import image_roles as ir

URL = "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=55270515"


def test_prompt_common_can_be_removed():
    assert "공통" in ir.build_prompt(common=True)
    off = ir.build_prompt(common=False)
    assert "공통" not in off and "직무" in off and "구직 대상" in off


def test_normalize_fills_location_from_common_and_caps_at_four():
    data = {"공통": {"근무지": "경기 용인", "전형 절차": "서류→면접", "복지": ["식당"]},
            "직무": [{"직무명": f"직무{i}", "필수": ["x"]} for i in range(6)]}
    roles = ir.normalize(data, common=True)
    assert len(roles) == 4
    assert roles[0]["location"] == "경기 용인" and roles[0]["process"] == "서류→면접" and roles[0]["benefits"] == ["식당"]


def test_normalize_without_common_has_no_common_fields():
    data = {"공통": {"근무지": "경기 용인"}, "직무": [{"직무명": "A", "근무 위치": "", "필수": ["x"]}]}
    roles = ir.normalize(data, common=False)
    assert roles[0]["location"] == "" and "process" not in roles[0]


def _image_job(db):
    db.add(Job(source_key=URL, company="(주)테스트", title="이미지 공고", status="접수중", location="경기",
               raw={"이미지 공고": True, "이미지 주소": ["https://x/1.png"], "원문 URL": URL}))
    db.commit()


def test_truncated_output_raises_alert_and_saves_nothing(client):
    with SessionLocal() as db:
        _image_job(db)
        out = ir.run_images(db, 5, True, lambda urls, common: {"truncated": True, "data": None}, date(2026, 11, 30))
        assert out["잘림(확인 필요)"] == 1
        alerts = db.get(SharedData, ALERT_KEY).value
        assert alerts and alerts[-1]["종류"] == "출력 잘림"
        assert db.query(Job).count() == 1


def test_two_roles_are_split_without_verification(client):
    data = {"공통": {"근무지": "경기 용인", "전형 절차": "서류→면접", "복지": ["식당"]},
            "직무": [{"직무명": "AI 엔지니어", "필수": ["Python 기반 AI/ML 개발 역량 보유자"], "담당 업무": ["AI 모델 개발"]},
                    {"직무명": "머신비전 검사 SW 개발", "필수": ["논리적 문제 분석 능력"], "담당 업무": ["검사 성능 개선"]}]}
    with SessionLocal() as db:
        _image_job(db)
        out = ir.run_images(db, 5, True, lambda urls, common: {"truncated": False, "data": data}, date(2026, 11, 30))
        assert out["나눔"] == 1
        titles = sorted(j.title for j in db.query(Job).all() if j.source_key != URL)
        assert "이미지 공고 - AI 엔지니어" in titles and "이미지 공고 - 머신비전 검사 SW 개발" in titles
        child = next(j for j in db.query(Job).all() if j.title == "이미지 공고 - AI 엔지니어")
        assert child.raw["전형 절차"] == "서류→면접" and child.location == "경기 용인"


def test_fill_single_fills_only_blanks():
    from types import SimpleNamespace
    from datetime import date
    from scripts.image_roles import fill_single
    job = SimpleNamespace(raw={"필수": "", "우대": "기존 우대", "근무 위치": "경기 시흥"})
    role = {"title": "로봇 SW", "location": "서울", "career": "경력 3년", "education": "",
            "tasks": ["로봇 제어 개발"], "required": ["ROS 경험"], "preferred": ["C++"], "process": "", "benefits": []}
    res = fill_single(job, role, date(2026, 11, 30))
    assert job.raw["필수"] == "ROS 경험"
    assert job.raw["우대"] == "기존 우대"            # 이미 있는 값은 그대로
    assert job.raw["근무 위치"] == "경기 시흥"
    assert job.raw["담당 업무"] == "로봇 제어 개발"
    assert "필수" in res["applied"] and "담당 업무" in res["applied"]
