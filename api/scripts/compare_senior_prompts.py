"""직급 확인 프롬프트 두 개를 확정된 정답 3건에 돌려 비교한다. (서버에서 실행, DB는 바꾸지 않음)

    python -m scripts.compare_senior_prompts

프롬프트 A: 직무를 먼저 나누고 직무마다 대상·신입/팀원을 판정 (긴 버전)
프롬프트 B: 공고 전체를 한 번에 판정 (짧은 버전)
정답은 사람이 본문을 보고 정한 값이다.
"""
import json

# id: (정답_대상직무, 정답_신입또는팀원)
LABELS = {2623: ("예", "예"), 2624: ("예", "예"), 2408: ("예", "예")}   # 2408: 채용 구분「경력」→ 팀원 처리

PROMPT_A = (
    "아래 공고의 직무를 하나씩 나눠서 판단하세요.\n"
    "각 직무마다:\n"
    "1) 구직 대상 분야인지 판단(로봇·제조 장비 SW·머신비전·스마트팩토리·임베디드·AI·QA·자율주행). "
    "사내 ERP·그룹웨어 운영 직무는 제조 회사일 때만 대상으로 봅니다.\n"
    "2) 신입·팀원급을 뽑는지 판단. 아래 규칙을 따르세요:\n"
    "   - 신입, 신입·경력, 경력무관 → 예\n"
    "   - 「경력」만 적혀 있고 연차가 없으면 경력 처리 → 팀원급 예\n"
    "   - 경력 N년 이상(N이 5 이하) → 예, 경력 6년 이상 → 아니오\n"
    "   - 팀장·책임·수석·리드 직급만 뽑으면 아니오\n"
    "   - 채용 구분, 경력 표기가 전혀 없으면 모름. 추측하지 마세요.\n"
    "3) 1)과 2)가 모두 예인 직무만 roles에 넣으세요.\n"
    "JSON 객체 하나로만 답하세요: {\"roles\": [...], \"대상\": \"예/아니오\", \"신입또는팀원\": \"예/아니오/모름\"}\n"
    "대상과 신입또는팀원은 공고 전체 기준입니다(직무 중 하나라도 예면 예).\n\n"
)
PROMPT_B = (
    "아래 채용공고를 보고 JSON 객체 하나로만 답하세요: {\"대상\": \"예/아니오\", \"신입또는팀원\": \"예/아니오/모름\"}\n"
    "대상: 로봇·제조 장비 SW·머신비전·스마트팩토리·임베디드·AI·QA·자율주행 직무가 하나라도 있으면 예.\n"
    "신입또는팀원: 신입이거나 경력 5년 이하 팀원급을 뽑으면 예, 팀장·책임급만이면 아니오, 본문으로 알 수 없으면 모름.\n\n"
)


def score(label: tuple[str, str], got: dict | None) -> dict:
    if not isinstance(got, dict):
        return {"대상": "실패", "신입또는팀원": "실패", "맞음": 0}
    d_ok = got.get("대상") == label[0]
    s_ok = got.get("신입또는팀원") == label[1]
    return {"대상": got.get("대상"), "신입또는팀원": got.get("신입또는팀원"), "맞음": int(d_ok) + int(s_ok)}


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    from app.routers import ai as ai_mod
    from scripts.collect import _ai_key
    model = "claude-haiku-5-5"   # 텍스트 판정 모델(고정: 서버의 collect.py 버전에 기대지 않음)
    results = {}
    with SessionLocal() as db:
        key = _ai_key(db, None)
        for jid, label in LABELS.items():
            job = db.get(Job, jid)
            if job is None:
                print(f"id {jid}: 보드에 없음")
                continue
            body = (job.raw or {}).get("원문 본문") or ""
            text = f"회사: {job.company}\n제목: {job.title}\n본문:\n{body[:6000]}"
            row = {"정답": label, "제목": job.title[:30]}
            for name, prompt in (("A", PROMPT_A), ("B", PROMPT_B)):
                res = ai_mod._call("anthropic", key, model, [{"role": "user", "text": prompt + text}], [], 4000)
                data = ai_mod._parse_json(res["text"])
                row[name] = {**score(label, data), "출력 토큰": res.get("out") or 0}
            results[jid] = row
    print(json.dumps(results, ensure_ascii=False, indent=2))
    a_total = sum(r["A"]["맞음"] for r in results.values())
    b_total = sum(r["B"]["맞음"] for r in results.values())
    print(f"\n정답 칸 맞은 수(최대 {2 * len(results)}): A {a_total}, B {b_total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
