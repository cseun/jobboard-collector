"""사람인 면접후기 페이지 구조 확인용 (DB를 쓰지 않음). 받은 HTML을 파일로 저장하고 요약만 보여 준다.

    python -m scripts.interview_probe --url "면접후기 목록 주소" [--detail "후기 상세 주소"] --out ~/probe
"""
import argparse
import re
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def fetch(url: str) -> str:
    r = httpx.get(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}, timeout=20, follow_redirects=True)
    return f"HTTP {r.status_code}\n" + r.text


def summarize(html: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    links = sorted({a["href"] for a in soup.select("a[href]") if "interview" in a["href"]})
    print("면접 관련 링크 수:", len(links))
    for h in links[:15]:
        print("  ", h[:160])
    print("반복 카드 후보(class):")
    counts = {}
    for el in soup.select("li, article, div"):
        c = " ".join(el.get("class") or [])
        if c and re.search(r"(list|item|card|review|interview)", c, re.I):
            counts[c] = counts.get(c, 0) + 1
    for c, n in sorted(counts.items(), key=lambda x: -x[1])[:10]:
        print(f"   {n:>3} × {c[:120]}")
    print("본문 글자 수:", len(soup.get_text(strip=True)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="사람인 면접후기 구조 확인(저장만, DB 쓰지 않음)")
    ap.add_argument("--url", required=True)
    ap.add_argument("--detail")
    ap.add_argument("--out", default="~/probe")
    a = ap.parse_args(argv)
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    for name, url in (("list", a.url), ("detail", a.detail)):
        if not url:
            continue
        html = fetch(url)
        (out / f"{name}.html").write_text(html, encoding="utf-8")
        print(f"== {name}: 저장 {out / (name + '.html')}")
        summarize(html)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
