from scripts.collect import career_min
from scripts.prune_career import decide


def test_keep_core_categories_regardless_of_career():
    assert decide({"직무 분류": ["AI·LLM·AX"], "신입·경력": "경력 5년 이상"}, career_min) == "keep"


def test_delete_three_years_or_more_outside_core():
    assert decide({"직무 분류": ["PLC·자동화 제어"], "신입·경력": "경력 3년 이상"}, career_min) == "delete"
    assert decide({"직무 분류": ["MES·스마트팩토리 SW"], "신입·경력": "경력 5~10년"}, career_min) == "delete"


def test_keep_new_grad_and_unknown_career():
    assert decide({"직무 분류": ["SW 테스트·검증(QA)"], "신입·경력": "신입"}, career_min) == "keep"
    assert decide({"직무 분류": ["장비 제어 SW(PC제어)"], "신입·경력": ""}, career_min) == "unknown"


def test_drop_category_deleted_unless_core_category_present():
    import scripts.prune_career as pc
    pc.DROP_CATS.add("웹·앱·서버")
    try:
        assert pc.decide({"직무 분류": ["웹·앱·서버"], "신입·경력": "신입"}, career_min) == "delete"
        assert pc.decide({"직무 분류": ["웹·앱·서버", "AI·LLM·AX"]}, career_min) == "keep"
    finally:
        pc.DROP_CATS.clear()
