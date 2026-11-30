from scripts.role_split import build_payload, validate_roles

BODY = (
    "2026년 11월 테크윙 각 부문 채용\n"
    "Vision SW | 반도체 장비 Vision 응용프로그램 개발 | 신입 | 동탄사업장\n"
    "자격사항 * 신입 * 학력 : 학사 이상 · C/C++, MFC, C# 기반 프로그래밍 역량 보유자\n"
    "우대사항 · 디지털영상처리 역량 보유자\n"
    "IT | 사내 업무시스템(그룹웨어, ERP) 운영 및 개발 | 경력 | 동탄사업장\n"
    "자격사항 * 경력 * 학력 : 전문학사 이상 · MS-SQL, Oracle DB 활용 가능자\n"
)


def test_keeps_only_quotes_found_in_text_and_drops_hallucinations():
    raw = {"roles": [
        {"title": "Vision SW", "location": "동탄사업장", "tasks": ["반도체 장비 Vision 응용프로그램 개발", "없는 업무 문장"],
         "required": ["C/C++, MFC, C# 기반 프로그래밍 역량 보유자", "존재하지 않는 자격"],
         "preferred": ["디지털영상처리 역량 보유자"]},
        {"title": "IT", "career": "경력", "required": ["MS-SQL, Oracle DB 활용 가능자"]},
        {"title": "없는 직무", "required": ["MS-SQL, Oracle DB 활용 가능자"]},
        {"title": "필수없음", "tasks": ["반도체 장비 Vision 응용프로그램 개발"]},
    ]}
    roles = validate_roles(raw["roles"], BODY)
    titles = [r["title"] for r in roles]
    assert titles == ["Vision SW", "IT"]
    vision = roles[0]
    assert vision["tasks"] == ["반도체 장비 Vision 응용프로그램 개발"]
    assert vision["required"] == ["C/C++, MFC, C# 기반 프로그래밍 역량 보유자"]


def test_build_payload_uses_reader_and_parent_key():
    reader = lambda text: {"roles": [{"title": "IT", "required": ["MS-SQL, Oracle DB 활용 가능자"]}]}
    p = build_payload("https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=55628861", BODY, reader)
    assert p["parent_source_key"].endswith("rec_idx=55628861")
    assert [r["title"] for r in p["roles"]] == ["IT"]


def test_no_reader_output_gives_empty_roles():
    p = build_payload("x", BODY, lambda text: {})
    assert p["roles"] == []


def test_it_role_included_when_company_is_manufacturing_even_if_body_has_no_keyword():
    body = "IT | 사내 업무시스템(그룹웨어, ERP) 운영 및 개발 | 경력\n자격사항 * 경력 * MS-SQL, Oracle DB 활용 가능자\n"
    roles = validate_roles([{"title": "IT", "tasks": ["사내 업무시스템(그룹웨어, ERP) 운영 및 개발"], "required": ["MS-SQL, Oracle DB 활용 가능자"]}],
                           body, "반도체 후공정 검사장비 제조")
    assert roles[0].get("manual_target") is True


def test_it_role_not_included_when_company_is_not_manufacturing():
    body = "IT | 사내 업무시스템(그룹웨어, ERP) 운영 및 개발 | 경력\n자격사항 * 경력 * MS-SQL, Oracle DB 활용 가능자\n"
    roles = validate_roles([{"title": "IT", "tasks": ["사내 업무시스템(그룹웨어, ERP) 운영 및 개발"], "required": ["MS-SQL, Oracle DB 활용 가능자"]}],
                           body, "온라인 쇼핑몰 운영")
    assert not roles[0].get("manual_target")


def test_prompt_asks_for_target_roles_only():
    from scripts.role_split import PROMPT
    assert "구직 대상 직무만" in PROMPT and "영업" in PROMPT


def test_it_ops_role_included_by_company_business_not_name():
    from scripts.role_split import mark_it_ops
    roles = [{"title": "IT", "tasks": ["사내 업무시스템(그룹웨어, ERP) 운영 및 개발"]}]
    assert mark_it_ops(roles, "반도체 후공정 검사장비 제조")[0].get("manual_target") is True
    assert not mark_it_ops(roles, "소프트웨어 개발 및 교육")[0].get("manual_target")
