import json
import io
import urllib.request

import pytest
from PIL import Image

from scripts.ocr_lab import read_source, sample_ids


def test_fixed_sample_requires_explicit_all_to_run_every_image(tmp_path):
    (tmp_path / "sample.json").write_text(json.dumps({"tune": ["1"], "holdout": ["2"]}), encoding="utf-8")
    with pytest.raises(ValueError):
        sample_ids(tmp_path, None)
    assert sample_ids(tmp_path, "tune") == {"1"}
    assert sample_ids(tmp_path, "all") is None


def test_unicode_image_url_is_escaped_before_request(monkeypatch):
    image = io.BytesIO()
    Image.new("RGB", (1, 1), "white").save(image, format="PNG")
    seen = []

    class Response:
        url = "https://example.org/ok.png"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _):
            return image.getvalue()

    def fake_open(request, timeout):
        seen.append(request.full_url)
        assert timeout == 30
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    read_source({"url": "https://example.org/공고 이미지.png?name=한글&x=1"})
    assert seen == ["https://example.org/%EA%B3%B5%EA%B3%A0%20%EC%9D%B4%EB%AF%B8%EC%A7%80.png?name=%ED%95%9C%EA%B8%80&x=1"]
