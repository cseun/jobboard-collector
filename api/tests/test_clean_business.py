from scripts.clean_business import filter_business


def test_drops_items_unrelated_to_posting():
    text = "영상처리검사장비,시험장비 제조,디자인/부동산 임대,전대.매매,분양"
    out = filter_business(text, "머신비전 검사 SW 개발", "검사 알고리즘 영상처리 로직 개선")
    assert "부동산" not in out and "분양" not in out
    assert "영상처리검사장비" in out and "시험장비 제조" in out


def test_keeps_original_when_everything_would_go():
    text = "부동산 임대, 분양"
    assert filter_business(text, "마케팅", "") == text


def test_commas_inside_parentheses_do_not_split_items():
    from scripts.clean_business import split_items
    assert split_items("의약품(램시마,트룩시마,허쥬마) 연구,개발,제조") == ["의약품(램시마,트룩시마,허쥬마) 연구", "개발", "제조"]
    assert split_items("전자상거래(도서,음반,화장품 인터넷판매)/중고서적 판매") == ["전자상거래(도서,음반,화장품 인터넷판매)/중고서적 판매"]
