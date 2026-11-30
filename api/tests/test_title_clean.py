from app.title_clean import clean_title


def test_removes_sentence_endings():
    assert clean_title("AI 엔지니어 채용합니다.") == "AI 엔지니어"
    assert clean_title("SW 개발자입니다") == "SW 개발자"
    assert clean_title("로봇 제어 엔지니어 모집합니다!") == "로봇 제어 엔지니어"


def test_keeps_normal_titles():
    assert clean_title("머신비전 SW 개발자 (신입/경력)") == "머신비전 SW 개발자 (신입/경력)"
    assert clean_title("  공백   많은   제목 ") == "공백 많은 제목"


def test_moves_career_tag_to_end_in_standard_form():
    assert clean_title("신입·경력 로봇 개발자") == "로봇 개발자 (신입/경력)"
    assert clean_title("로봇 개발자(신입, 경력)") == "로봇 개발자 (신입/경력)"
    assert clean_title("로봇 개발자 경력무관") == "로봇 개발자 (신입/경력)"
    assert clean_title("로봇 개발자 (신입) 모집") == "로봇 개발자 (신입)"
    assert clean_title("로봇 개발자 경력 3년 이상") == "로봇 개발자 (경력 3년 이상)"


def test_removes_site_prefix_decor_and_hire_words():
    assert clean_title("[사람인] 로봇 SW 개발자 채용") == "로봇 SW 개발자"
    assert clean_title("【필독】 로봇 개발자 ★ 채용") == "로봇 개발자"


def test_unifies_terms():
    assert clean_title("로봇 소프트웨어 개발자 (신입/경력)") == "로봇 SW 개발자 (신입/경력)"
    assert clean_title("Embedded Software Engineer") == "Embedded SW Engineer"
    assert clean_title("인공지능 연구원") == "AI 연구원"


def test_idempotent():
    samples = ["[사람인] 로봇 소프트웨어 개발자 채용합니다 ★", "신입·경력 로봇 개발자", "AI 엔지니어 채용합니다."]
    for s in samples:
        once = clean_title(s)
        assert clean_title(once) == once


def test_semicolon_keeps_only_title_part():
    assert clean_title("임베디드 SW 개발자; 센서 모듈 펌웨어, MCU 센서 제어") == "임베디드 SW 개발자"


def test_drops_reposting_marker():
    assert clean_title("로봇 개발자 재공고") == "로봇 개발자"
    assert clean_title("머신비전 SW 개발자(신입·과장급) 재공고") == "머신비전 SW 개발자 (신입)"


def test_join_role_title_is_posting_name_dash_role():
    from app.title_clean import join_role_title
    assert join_role_title("[사람인] 머신비전 SW 개발자 채용", "검사 SW 개발") == "머신비전 SW 개발자 - 검사 SW 개발"
    assert join_role_title("상시인재Pool (희망직무: 필드엔지니어)", "필드엔지니어") == "상시인재Pool - 필드엔지니어"
    assert join_role_title("로봇 SW 개발자", "로봇 SW 개발자") == "로봇 SW 개발자"
