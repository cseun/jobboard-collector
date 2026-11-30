from scripts.clean_business import filter_business


def test_drops_items_unrelated_to_posting():
    text = "영상처리검사장비,시험장비 제조,디자인/부동산 임대,전대.매매,분양"
    out = filter_business(text, "머신비전 검사 SW 개발", "검사 알고리즘 영상처리 로직 개선")
    assert "부동산" not in out and "분양" not in out
    assert "영상처리검사장비" in out and "시험장비 제조" in out


def test_keeps_original_when_everything_would_go():
    text = "부동산 임대, 분양"
    assert filter_business(text, "마케팅", "") == text
