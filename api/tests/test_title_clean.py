from app.title_clean import clean_title


def test_removes_sentence_endings():
    assert clean_title("AI 엔지니어 채용합니다.") == "AI 엔지니어 채용"
    assert clean_title("SW 개발자입니다") == "SW 개발자"
    assert clean_title("로봇 제어 엔지니어 모집합니다!") == "로봇 제어 엔지니어 모집"


def test_keeps_normal_titles():
    assert clean_title("머신비전 SW 개발자 (신입/경력)") == "머신비전 SW 개발자 (신입/경력)"
    assert clean_title("  공백   많은   제목 ") == "공백 많은 제목"
