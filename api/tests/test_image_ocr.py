from scripts.image_ocr import filter_parts, has_text


def test_keeps_only_slices_with_text():
    parts = [(b"a", "image/png"), (b"b", "image/png")]
    fake = {b"a": "채용 공고 모집 분야 및 내용 AI Enablement 채용 구분 경력", b"b": "   "}
    kept = filter_parts(parts, ocr=lambda d, m: fake[d])
    assert kept == [(b"a", "image/png")]


def test_no_ocr_keeps_everything():
    parts = [(b"a", "image/png")]
    assert filter_parts(parts, ocr=lambda d, m: None) == parts


def test_threshold_counts_non_space_chars():
    assert has_text("가" * 20) and not has_text("가" * 19)
