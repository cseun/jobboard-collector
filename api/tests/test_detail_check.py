import types
from datetime import date

from app.db import SessionLocal
from app.models import Job
from scripts import detail_check as dc

URL = "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=77700001"


def test_verdict_rules():
    assert dc.verdict({"대상": "예", "신입또는팀원": "예"}) == "○"
    assert dc.verdict({"대상": "아니오", "신입또는팀원": "예"}) == "×"
    assert dc.verdict({"대상": "예", "신입또는팀원": "모름"}) == "△"


def test_roles_skip_non_junior():
    data = {"직무": [{"직무명": "A", "신입또는팀원": "예"}, {"직무명": "B", "신입또는팀원": "아니오"}, {"직무명": ""}]}
    assert [r["title"] for r in dc.roles_of(data)] == ["A"]


def test_candidates_pick_triangles_and_senior_titles():
    body = "본문 " * 40
    jobs = [types.SimpleNamespace(title="개발자", status="접수중", raw={"관련도": "△", "원문 본문": body}),
            types.SimpleNamespace(title="팀장급 개발자", status="접수중", raw={"관련도": "○", "원문 본문": body}),
            types.SimpleNamespace(title="개발자", status="접수중", raw={"관련도": "○", "원문 본문": body}),
            types.SimpleNamespace(title="팀장", status="마감", raw={"관련도": "△", "원문 본문": body})]
    assert len(dc.candidates(jobs, 10)) == 3   # 제목과 무관하게 본문 있는 활성 공고 전부 (마감 제외)


def test_run_marks_relevance_and_splits_roles(client):
    body = "본문 " * 60
    data = {"대상": "예", "신입또는팀원": "예", "직무": [
        {"직무명": "머신비전 검사 SW 개발", "신입또는팀원": "예", "필수": ["C++ 가능자"], "담당 업무": ["검사 개발"]},
        {"직무명": "머신비전 알고리즘 연구", "신입또는팀원": "예", "필수": ["Python 가능자"], "담당 업무": ["알고리즘"]}]}
    with SessionLocal() as db:
        db.add(Job(source_key=URL, company="(주)테스트", title="팀장급 머신비전", status="접수중", location="경기",
                   raw={"관련도": "△", "원문 본문": body, "직급 확인": "x"}))
        db.commit()
        out = dc.run(db, 5, True, lambda c, t, b: data, date(2026, 11, 30))
        assert out["○"] == 1 and out["직무 나눔"] == 1
        parent = db.query(Job).filter(Job.source_key == URL).one()
        assert parent.raw["관련도"] == "○" and parent.raw.get("상세 확인")


def test_pool_title_renamed_only_for_single_role():
    from scripts.detail_check import pool_rename
    assert pool_rename("상시인재Pool (희망직무: 필드엔지니어)", [{"title": "필드엔지니어"}]) == "상시인재Pool - 필드엔지니어"
    assert pool_rename("상시인재Pool (희망직무: 필드엔지니어)", [{"title": "A"}, {"title": "B"}]) is None
    assert pool_rename("로봇 SW 개발자", [{"title": "로봇 제어 개발자"}]) is None


def test_employment_type_normalized_and_history_kept():
    from datetime import date
    from scripts.detail_check import normalize_emp, set_emp
    assert normalize_emp("계약직(1년)") == "계약직"
    assert normalize_emp("정규직") == "정규직"
    assert normalize_emp("") == ""
    raw = {"고용 형태": "정규직", "고용 형태 출처": "상세 요강 2026-11-01"}
    set_emp(raw, "계약직", date(2026, 11, 30))
    assert raw["고용 형태"] == "계약직" and raw["고용 형태 이력"][0]["값"] == "정규직"
    manual = {"고용 형태": "인턴", "고용 형태 출처": "직접 입력"}
    set_emp(manual, "정규직", date(2026, 11, 30))
    assert manual["고용 형태"] == "인턴"


def test_grounded_keeps_only_sentences_found_in_body():
    from scripts.detail_check import grounded
    body = "주요 업무: 로봇 제어 SW 개발\n자격: C++ 개발 경험"
    role = {"title": "로봇 SW", "location": "경기 시흥", "career": "추정 경력", "education": "",
            "tasks": ["로봇 제어 SW 개발", "없는 업무"], "required": ["C++ 개발 경험"], "preferred": ["ROS 경험"],
            "process": "", "benefits": [], "pay": ""}
    g = grounded(role, body)
    assert g["tasks"] == ["로봇 제어 SW 개발"]
    assert g["required"] == ["C++ 개발 경험"]
    assert g["preferred"] == []
    assert g["career"] == ""


def test_req_tech_grounded_in_text_and_listed():
    from scripts.detail_check import ground_req
    terms = ["C/C++", "C#·.NET", "Python", "ROS·ROS2", "LLM·RAG·Agent"]
    body = "필수: C++ 개발 경험 또는 C# 경험\n우대: Python, 파이썬 자동화 경험"
    data = {"요구": {"필수": ["C/C++|C#·.NET", "ROS·ROS2"], "우대": ["Python", "LLM·RAG·Agent"]}}
    g = ground_req(data, body, terms)
    assert g["필수"]["기술"] == ["C/C++|C#·.NET"]       # ROS는 원문에 없어서 제외
    assert g["우대"]["기술"] == ["Python"]               # LLM은 원문에 없어서 제외
    assert ground_req({"요구": {"필수": ["없는 기술"]}}, body, terms) is None


def test_grounded_accepts_concise_paraphrase_and_strips_bullets():
    from scripts.detail_check import grounded
    body = "RECRUITMENT PROCESS - 01 - 서류전형 - 02 - 과제제출 - 03 - 면접전형 - 04 - 최종 입사"
    role = {"title": "x", "location": "", "career": "", "education": "", "tasks": [], "required": [],
            "preferred": [], "benefits": [], "pay": "", "process": "서류 → 과제 제출 → 면접 → 최종 입사"}
    assert grounded(role, body)["process"] == "서류 → 과제 제출 → 면접 → 최종 입사"
    role2 = {**role, "process": "사내 식당 운영 및 셔틀 제공"}   # 원문에 없는 내용
    assert grounded(role2, body)["process"] == ""
    role3 = {**role, "process": "", "required": ["- C++ 개발 관심"]}
    body3 = "필수: C++ 개발에 관심이 있는 분"
    assert grounded(role3, body3)["required"] == ["C++ 개발 관심"]


def test_welfare_mapped_to_representative_items():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models import Base
    from app.welfare import seed_welfare, welfare_categories
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with Session(bind=eng) as db:
        seed_welfare(db)
        got = welfare_categories(db, "식사 및 간식 제공 / 주 2회 통근 셔틀 / 건강검진 지원 / 출산휴가 및 육아휴직")
    assert got == ["식사 지원", "교통·통근 지원", "건강검진·의료", "휴가·휴직", "출산·육아 지원"]


def test_single_role_title_is_posting_name_dash_role():
    from scripts.detail_check import single_role_title
    assert single_role_title("2026년 11월 테크윙 각 부문 채용", [{"title": "Vision SW"}]) == "2026년 11월 테크윙 각 부문 - Vision SW"
    assert single_role_title("Vision SW", [{"title": "A"}, {"title": "B"}]) is None


def test_common_conditions_fill_roles_left_blank():
    from scripts.detail_check import inherit_common
    body = "학력 : 학사 이상(전공 무관) 전형: 서류 면접"
    roles = [{"title": "IT", "education": "", "location": "", "process": "", "benefits": [], "pay": ""},
             {"title": "Vision SW", "education": "전문학사 이상", "location": "", "process": "", "benefits": [], "pay": ""}]
    data = {"공통": {"학력 요건": "학사 이상", "전형 절차": "서류 면접"}}
    out = inherit_common(roles, data, body)
    assert out[0]["education"] == "학사 이상"
    assert out[1]["education"] == "전문학사 이상"


def test_family_and_child_tuition_go_to_childcare_category():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models import Base
    from app.welfare import seed_welfare, welfare_categories
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with Session(bind=eng) as db:
        seed_welfare(db)
        assert welfare_categories(db, "자녀학자금 가족수당") == ["출산·육아 지원"]
        assert welfare_categories(db, "의료비지원(가족)") == ["건강검진·의료"]
        assert welfare_categories(db, "본인학자금 지원") == ["교육·자기계발"]


def test_new_welfare_categories():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models import Base
    from app.welfare import seed_welfare, welfare_categories
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with Session(bind=eng) as db:
        seed_welfare(db)
        assert welfare_categories(db, "명절선물/귀향비 생일선물/파티") == ["경조사 지원", "명절·생일 선물"]
        assert welfare_categories(db, "장기근속자 포상 우수사원포상") == ["장기근속 포상"]
        assert welfare_categories(db, "사내동호회 운영") == ["사내동호회·체육"]
        assert welfare_categories(db, "복지 포인트 지급") == ["복지포인트"]


def test_retry_cap_then_done_with_reason():
    from types import SimpleNamespace
    from scripts import detail_check as dc
    j = SimpleNamespace(raw={}, fill_state=None, fill_attempts=None, fill_reason=None)
    assert dc.is_done(j) is False
    dc.mark_retry(j, "AI 출력 잘림")
    assert j.fill_state == "미완료" and j.fill_attempts == 1
    dc.mark_retry(j, "AI 출력 잘림")
    assert j.fill_state == "완료" and "재시도 2회" in j.fill_reason
    assert dc.is_done(j) is True


def test_old_rows_use_marker_when_state_is_empty():
    from types import SimpleNamespace
    from scripts import detail_check as dc
    assert dc.is_done(SimpleNamespace(raw={"상세 확인": "2026-11-30"}, fill_state=None)) is True


def test_batch_stream_groups_and_falls_back():
    from types import SimpleNamespace
    from scripts import detail_check as dc
    cands = [SimpleNamespace(id=i, company="A", title="t", raw={"원문 본문": "x" * 120}) for i in (1, 2, 3, 4)]
    calls = []

    def many(items):
        calls.append([i for i, *_ in items])
        return {i: ({"대상": "예"} if i != 3 else None) for i, *_ in items}

    def single(company, title, body):
        calls.append("single")
        return {"대상": "아니오"}
    got = [(j.id, d) for j, d in dc._stream(cands, single, many, 3)]
    assert calls == [[1, 2, 3], "single"]
    assert got[0] == (1, {"대상": "예"}) and got[2] == (3, None)
    assert got[3] == (4, {"대상": "아니오"})


def test_batch_reader_parses_numbered_entries(monkeypatch):
    from scripts import detail_check as dc
    import app.routers.ai as ai_mod
    import app.db as app_db
    monkeypatch.setattr(dc, "req_tech_terms", lambda: [])
    monkeypatch.setattr(ai_mod, "_call", lambda *a, **k: {"text": "{}", "truncated": False})
    monkeypatch.setattr(ai_mod, "_parse_json", lambda t: {"공고": [{"번호": "7", "대상": "예"}, {"번호": "8", "대상": "아니오"}]})
    import scripts.collect as co
    monkeypatch.setattr(co, "_ai_key", lambda db, email: "k")
    monkeypatch.setattr(app_db, "SessionLocal", lambda: __import__("contextlib").nullcontext(object()))
    read_many = dc.ai_reader_batch("m")
    got = read_many([(7, "A", "t", "b"), (8, "B", "t", "b"), (9, "C", "t", "b")])
    assert got[7]["대상"] == "예" and got[8]["대상"] == "아니오" and got[9] is None


def test_result_file_row_round_trips_to_ai_shape():
    from scripts import detail_check as dc
    row = {"원문 본문": "본문", "대상": "예", "신입또는팀원": "예", "고용형태": "정규직",
           "요구": {"필수": {"기술": ["C++"], "조건": []}, "우대": {"기술": [], "조건": []}},
           "직무 상세": [{"title": "임베디드 SW", "location": "구미", "career": "신입", "education": "",
                        "tasks": ["개발"], "required": ["C++"], "preferred": [], "process": "서류", "benefits": [], "pay": ""}]}
    data = dc.data_from_row(row)
    assert data["대상"] == "예" and data["직무"][0]["직무명"] == "임베디드 SW"
    assert data["요구"]["필수"] == ["C++"]
    read = dc.reader_from_rows([row])
    assert read("A", "t", "본문")["직무"][0]["담당 업무"] == ["개발"]
    assert read("A", "t", "다른 본문") is None
