from scripts.compare_image_modes import PROMPT_B, image_urls


def test_image_urls_reads_saved_list():
    assert image_urls({"이미지 주소": ["https://x/1.png"]}) == ["https://x/1.png"]
    assert image_urls({}) == []


def test_prompt_b_asks_for_roles_and_fields():
    assert "직무" in PROMPT_B and "담당 업무" in PROMPT_B and "필수" in PROMPT_B


def test_prompt_b_asks_target_roles_only():
    assert "구직 대상 직무만" in PROMPT_B
