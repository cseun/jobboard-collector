from scripts.clean_company_text import classify_text, plan_job, split_mashed

CARD = "반도체 후공정 검사장비(Probe Station,HBM Handler,Memory),공정검사 자동화장비 제조,도소매 · 568명"


def test_split_card_text():
    desc, ind, emp = split_mashed(CARD)
    assert desc.startswith("반도체 후공정 검사장비") and ind == "도소매" and emp == "568명"


def test_plan_fills_blank_fields_only_and_is_generic():
    ch = plan_job({"회사 설명·제품": CARD, "분야": None})
    assert ch["회사 설명·제품"].startswith("반도체") and ch["회사 업종"] == "도소매" and ch["규모·사원수"] == "568명"
    assert "🔬 반도체·디스플레이 장비" in ch["분야"]


def test_existing_values_kept_and_no_change_returns_none():
    assert "분야" not in plan_job({"회사 설명·제품": CARD, "분야": ["🤖 로봇"], "규모·사원수": "100명"})
    assert plan_job({"회사 설명·제품": "광학·기판 검사기", "분야": ["🔬 반도체·디스플레이 장비"]}) is None


def test_classify_text_for_non_manufacturing_is_empty():
    assert classify_text("도소매 · 568명") == []
