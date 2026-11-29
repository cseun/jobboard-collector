from pathlib import Path

from scripts.collect import parse_detail
from scripts.text_requirements import parse_requirements, parse_sections

FX = Path(__file__).parent / "fixtures"


def test_real_sample_text():
    t = parse_detail((FX / "saramin_detail_text.html").read_text(encoding="utf-8"))["text"]
    r = parse_requirements(t)
    assert "경력 3년 이상" in r["필수"] and "대학교졸업" in r["필수"]
    assert "임베디드 리눅스 어플리케이션" not in r["필수"]       # 업무 구역은 섞이지 않음


def test_basic_sections_and_bullets():
    t = "주요업무\n- ROS 개발\n자격요건\n1. 컴퓨터공학 전공\n2) C++ 가능자\n우대사항\n• ROS2 경험자\n• 영어 가능자\n근무조건\n정규직"
    r = parse_requirements(t)
    assert r["필수"] == "- 컴퓨터공학 전공\n- C++ 가능자" and r["우대"] == "- ROS2 경험자\n- 영어 가능자"


def test_sections_keep_work_benefits_and_process_separate():
    text = "주요업무\n- 로봇 제어\n필수 요건\n- C++ 개발\n우대 사항\n- ROS2\n복리후생\n- 식대 지원\n채용절차\n서류 → 면접"
    sections = parse_sections(text)
    assert sections == {"담당 업무": "- 로봇 제어", "필수": "- C++ 개발", "우대": "- ROS2",
                        "복지": "- 식대 지원", "전형 절차": "- 서류 → 면접"}


def test_inline_and_bracket_headings():
    t = "[필수 요건] : 경력 무관\n[우대 사항]\n- 자격증 보유자\n※ 채용 절차\n서류 → 면접"
    assert parse_requirements(t) == {"필수": "- 경력 무관", "우대": "- 자격증 보유자"}


def test_mixed_heading_is_not_split():
    t = "📋 주요업무\n[주요업무 / 자격요건]\n- 개발 업무\n- C/C++ 경험자\n📋 우대사항\n- 펌웨어 경험"
    r = parse_requirements(t)
    assert "필수" not in r and r["우대"] == "- 펌웨어 경험"


def test_nothing_found_and_long_sentence_not_heading():
    assert parse_requirements("") == {}
    assert parse_requirements("저희 회사는 자격요건을 엄격히 봅니다. 많은 지원 바랍니다.") == {}


def test_emoji_variation_selector_starts_new_section():
    text = "채용절차\n서류 → 면접\n🛎️ 유의사항\n서류를 반환하지 않습니다."
    assert parse_sections(text)["전형 절차"] == "- 서류 → 면접"


def test_conversational_korean_headings_do_not_bleed_into_following_section():
    text = ("🧠 이런 일을 합니다\n영상처리 알고리즘 개발\n🚀 이런 분을 찾습니다\nC++ 경험\n"
            "⭐ 이런 경험이 있다면 더욱 좋습니다\nPyTorch 경험\n💡 우리가 만드는 것\n의료기기 소개")
    assert parse_sections(text) == {"담당 업무": "- 영상처리 알고리즘 개발",
                                    "필수": "- C++ 경험", "우대": "- PyTorch 경험"}


def test_english_headings_and_growth_do_not_bleed_into_previous_section():
    text = ("THE ROLE\nRobot control\nREQUIREMENTS\nC++ experience\n"
            "PREFERRED\nROS2 experience\nGROWTH\nCareer path\n"
            "CONDITIONS\nFull time")
    assert parse_sections(text) == {"담당 업무": "- Robot control",
                                    "필수": "- C++ experience", "우대": "- ROS2 experience"}


def test_workplace_heading_ends_preferences():
    text = "우대사항\nPython 경험\n이렇게 일하게 돼요\n재택 근무"
    assert parse_sections(text) == {"우대": "- Python 경험"}
