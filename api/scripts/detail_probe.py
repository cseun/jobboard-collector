"""상세 읽기만 따로 테스트한다. 검색·판정·저장을 하지 않고 DB도 건드리지 않는다.

    python -m scripts.detail_probe 55640774 55628861 --sleep 3 5

공고마다: 요청 시간, 응답 크기, 본문 글자 수, 이미지 공고 여부, 접수 상태, 막힘 여부를 보여 준다.
"""
import argparse
import json
import time

from scripts.collect import DETAIL_URL, Blocked, Fetcher, parse_detail


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="사람인 상세 읽기 테스트(저장 안 함)")
    ap.add_argument("ids", nargs="+", help="사람인 공고 번호(rec_idx)")
    ap.add_argument("--sleep", type=float, nargs=2, default=(3.0, 5.0), metavar=("MIN", "MAX"))
    a = ap.parse_args(argv)
    f = Fetcher(sleep=tuple(a.sleep))
    rows = []
    for rid in a.ids:
        row = {"id": rid}
        t0 = time.time()
        try:
            html = f.get(DETAIL_URL.format(id=rid))
            row["응답(초)"] = round(time.time() - t0, 1)
            row["응답 크기"] = len(html or "")
            info = parse_detail(html or "")
            text = info.get("text") or ""
            row["본문 글자 수"] = len(text)
            row["이미지 공고"] = bool(info.get("is_image"))
            row["그림 주소 수"] = len(info.get("images") or [])
            row["본문 앞부분"] = text[:80].replace("\n", " ")
            if len(text) < 100 and not info.get("is_image"):
                row["판정"] = "본문이 짧거나 없음 → 상세 페이지 구조가 바뀌었거나 차단 페이지일 수 있음"
            else:
                row["판정"] = "본문 읽기 정상" if not info.get("is_image") else "이미지 공고(OCR 필요)"
        except Blocked as e:
            row["판정"] = f"차단/한도: {e}"
        except Exception as e:  # 한 건 실패가 전체를 멈추지 않게
            row["판정"] = f"오류: {type(e).__name__}: {str(e)[:120]}"
        rows.append(row)
    print(json.dumps({"요청 수": f.n, "결과": rows}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
