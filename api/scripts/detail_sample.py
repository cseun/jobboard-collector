"""공고 본문 한 개를 AI 상세 확인에 넣고, 칸별로 어떻게 나뉘었는지 보여 준다. DB에는 저장하지 않는다.

    python -m scripts.detail_sample --file ~/posting.txt --company "(주)센싱플러스" --title "AI·디지털트윈 SW 개발자"
"""
import argparse
import json

from scripts.detail_check import ai_reader, grounded, roles_of, req_tech_terms, ground_req


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="공고 본문 한 개의 AI 칸 분리 결과 확인(저장 안 함)")
    ap.add_argument("--file", required=True, help="공고 본문 텍스트 파일 경로")
    ap.add_argument("--company", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--model", default=None)
    a = ap.parse_args(argv)
    body = open(a.file, encoding="utf-8").read()
    data = ai_reader(a.model)(a.company, a.title, body)
    roles = [grounded(r, body) for r in roles_of(data if isinstance(data, dict) else {})]
    out = {
        "AI 원본 결과": data,
        "직무별 칸(원문 근거 확인 후)": roles,
        "요구 기술(목록·원문 확인 후)": ground_req(data, body, req_tech_terms()),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
