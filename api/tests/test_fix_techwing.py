import types

from scripts import fix_techwing as f

CARD = "반도체 후공정 검사장비(Probe Station,HBM Handler,Memory),공정검사 자동화장비 제조,도소매 · 568명"


def test_split_mashed_card_text():
    desc, ind, emp = f.split_mashed(CARD)
    assert desc == "반도체 후공정 검사장비(Probe Station,HBM Handler,Memory),공정검사 자동화장비 제조"
    assert ind == "도소매" and emp == "568명"


def test_plain_text_is_untouched():
    assert f.split_mashed("광학·기판 검사기, 디스플레이 자동화") == ("광학·기판 검사기, 디스플레이 자동화", "", "")


def test_plan_cleans_and_classifies_blank_field():
    j = types.SimpleNamespace(company="(주)테크윙", title="각 부문 채용", raw={"회사 설명·제품": CARD, "분야": None})
    ch = f.plan_job(j)
    assert ch["회사 설명·제품"].startswith("반도체 후공정")
    assert ch["회사 업종"] == "도소매" and ch["규모·사원수"] == "568명"
    assert "🔬 반도체·디스플레이 장비" in ch["분야"]


def test_existing_field_is_kept():
    j = types.SimpleNamespace(company="(주)테크윙", title="x", raw={"회사 설명·제품": CARD, "분야": ["🤖 로봇"], "규모·사원수": "100명"})
    ch = f.plan_job(j)
    assert "분야" not in ch and "규모·사원수" not in ch
