"""같은 이미지 공고를 두 방식으로 읽어 비용과 결과를 비교한다. (서버에서 실행, DB는 바꾸지 않음)

    python -m scripts.compare_image_modes <원문 URL 또는 rec_idx>

방식 A: 기존 방식 — 항목별 내용만 읽음 (ai_read_images)
방식 B: 새 방식 — 항목별 내용과 직무 목록을 한 번에 읽음
각 방식은 이미지 조각을 똑같이 보내고, 호출 한 번씩만 한다.
"""
import json
import sys

from scripts.collect import AI_MODEL, ai_read_images
from scripts.test_image_read import estimate_cost

PROMPT_B = (
    "이 이미지는 채용공고 상세입니다(세로로 긴 한 장을 위에서부터 잘라 순서대로 보냈습니다). "
    "보이는 글자만 읽고, 아래 JSON 객체 하나로만 답하세요. 설명 문장은 쓰지 마세요.\n"
    "이미지에 직무(포지션)가 여러 개면 직무마다 하나씩 나누세요. 한 개뿐이면 하나만 넣으세요.\n"
    "구직 대상 직무만 roles에 넣으세요. 대상: 로봇(제어·ROS·AMR·협동로봇), 제조·반도체·디스플레이 장비 SW, 머신비전·비전·영상처리·검사 SW, 스마트팩토리·공장자동화(PLC·MES), 임베디드·펌웨어, AI·LLM·AX 개발, SW 테스트·검증(QA), 자율주행. 영업·마케팅·회계·인사·총무·구매·생산직·품질관리·웹/앱 개발 같은 직무는 넣지 마세요. 사내 ERP·그룹웨어 운영 직무는 제조 회사일 때만 넣으세요. 대상이 하나도 없으면 roles를 빈 배열로 두세요.\n"
    "{\"직무\": [{\"직무명\": \"\", \"근무 위치\": \"\", \"신입·경력\": \"\", \"학력 요건\": \"\", "
    "\"담당 업무\": [], \"필수\": [], \"우대\": [], \"전형 절차\": \"\", \"급여\": \"\", \"복지\": []}]}\n"
    "규칙: 보이지 않는 항목은 빈 문자열이나 빈 배열로 두세요. 추측하거나 요약하지 마세요. "
    "목록 항목은 글자를 그대로 옮기세요."
)


B_MAX_TOKENS = 128000   # 모델 최대 출력 한도(128K). 직무가 많은 긴 이미지 공고가 8192·16000에서도 잘림


def image_urls(raw: dict) -> list[str]:
    return list((raw or {}).get("이미지 주소") or [])


def run_b(urls: list[str], key: str, model: str) -> dict:
    from app.routers import ai as ai_mod
    from scripts.test_image_read import fetch_image, slice_image
    from scripts.collect import SLICE_H, SLICE_OVERLAP
    import base64
    images = []
    for u in urls:
        data, media, _ = fetch_image(u)
        parts, _ = slice_image(data, media, SLICE_H, SLICE_OVERLAP)
        images += [{"media_type": m, "data": base64.b64encode(d).decode()} for d, m in parts]
    msgs = [{"role": "user", "text": PROMPT_B}]
    res = ai_mod._call("anthropic", key, model, msgs, images, B_MAX_TOKENS)
    data = ai_mod._parse_json(res["text"]) if not res.get("truncated") else None
    return {"data": data, "tokens_in": res["in"] or 0, "tokens_out": res["out"] or 0, "truncated": bool(res.get("truncated")),
            "images": len(images), "cost_usd": estimate_cost("anthropic", model, res["in"], res["out"]) or 0.0}


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    from scripts.sync_sheet import canon
    from scripts.collect import _ai_key
    arg = (argv or sys.argv[1:])[0]
    key_hint = arg if arg.startswith("http") else f"saramin:{arg}"
    with SessionLocal() as db:
        job = next((j for j in db.query(Job).all() if canon(j.source_key) == canon(key_hint)), None)
        if job is not None:
            urls = image_urls(job.raw)
            title, company = job.title, job.company
        else:
            # 보드에 없으면 사람인 상세 페이지에서 이미지 주소를 직접 읽는다(DB는 바꾸지 않음)
            from scripts import collect as co
            from scripts.collect import DETAIL_URL, parse_detail
            rid = canon(key_hint).split(":")[1]
            html = co.Fetcher(sleep=(0, 0), max_requests=5).get(DETAIL_URL.format(id=rid))
            info = parse_detail(html)
            urls = list(info.get("images") or [])
            title, company = f"(보드 밖) rec_idx={rid}", "(보드 밖)"
        if not urls:
            print("이미지 주소를 찾지 못했습니다. 이미지 공고가 아니거나 페이지 구조가 다릅니다.")
            return 1
        api_key = _ai_key(db, None)
    model = AI_MODEL
    a = ai_read_images(urls, api_key, model)
    b = run_b(urls, api_key, model)
    summary = {
        "공고": f"{company} | {title[:40]}",
        "이미지 조각 수": a.get("images"),
        "A(항목만)": {"입력 토큰": a["tokens_in"], "출력 토큰": a["tokens_out"], "비용 $": round(a["cost_usd"] or 0, 5),
                    "결과 글자 수": len(json.dumps(a["data"], ensure_ascii=False))},
        "B(항목+직무)": {"입력 토큰": b["tokens_in"], "출력 토큰": b["tokens_out"], "비용 $": round(b["cost_usd"], 5),
                       "결과 글자 수": len(json.dumps(b["data"], ensure_ascii=False))},
        "B 잘림 여부": b.get("truncated"),
        "B 직무 수": len((b["data"] or {}).get("직무", [])) if isinstance(b["data"], dict) else None,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\n=== A 결과 ===")
    print(json.dumps(a["data"], ensure_ascii=False, indent=2)[:3000])
    print("\n=== B 결과 ===")
    print(json.dumps(b["data"], ensure_ascii=False, indent=2)[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
