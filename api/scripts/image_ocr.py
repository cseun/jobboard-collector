"""이미지 조각에 글씨가 있는지만 본다(OCR). 공고 여부는 판단하지 않는다.

- 글씨가 없는 조각(사진·장식·여백)만 AI 호출에서 뺀다.
- Tesseract가 서버에 없으면 모든 조각을 그대로 보낸다(정보가 빠지지 않도록).
- 글자 수 기준: 공백을 뺀 글자 수가 IMAGE_OCR_MIN_CHARS(기본 20) 이상이면 글씨가 있다고 본다.
"""
import os
import shutil
import subprocess
import tempfile

MIN_CHARS = int(os.environ.get("IMAGE_OCR_MIN_CHARS", "20"))


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def ocr_text(data: bytes, media: str) -> str:
    """조각 하나의 글자. Tesseract가 없으면 None."""
    if not tesseract_available():
        return None
    ext = ".png" if "png" in (media or "") else ".jpg"
    with tempfile.NamedTemporaryFile(suffix=ext) as f:
        f.write(data)
        f.flush()
        out = subprocess.run(["tesseract", f.name, "stdout", "-l", "kor+eng"],
                             capture_output=True, text=True, timeout=60)
    return out.stdout


def has_text(text: str | None) -> bool:
    if text is None:
        return True          # OCR을 쓸 수 없으면 판단하지 않고 보낸다
    return len("".join(text.split())) >= MIN_CHARS


def filter_parts(parts, ocr=ocr_text):
    """parts: [(bytes, media)]. 글씨 있는 조각만 돌려준다. 전부 없으면 []."""
    kept = [(d, m) for d, m in parts if has_text(ocr(d, m))]
    return kept
