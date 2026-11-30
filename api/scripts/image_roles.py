"""이미지 공고를 AI(방식 B)로 읽어 직무별 공고로 나눈다. 검증(원문 대조) 없이 저장한다.

- 한 번 호출로 공통 항목(근무지·전형 절차·복지)과 직무 목록을 함께 받는다.
- 공통 항목은 끌 수 있다(IMAGE_COMMON=0 또는 common=False). 끄면 프롬프트에서도 빠진다.
- 출력 한도는 직무 4개 기준으로 잡았다(IMAGE_MAX_TOKENS). 넘으면 '확인 필요' 알림을 띄운다.
"""
import base64
import os
from datetime import date

from scripts import multi_role as mr
from scripts import sync_sheet as ss

# 직무 4개 기준 예측: 2개 직무에서 5,441 토큰(복지 반복 포함) → 4개는 약 1만 토큰. 여유를 두어 16,000.
IMAGE_MAX_TOKENS = 16000
TARGET = ("로봇(제어·ROS·AMR·협동로봇), 제조·반도체·디스플레이 장비 SW, 머신비전·비전·영상처리·검사 SW, "
          "스마트팩토리·공장자동화(PLC·MES), 임베디드·펌웨어, AI·LLM·AX 개발, SW 테스트·검증(QA), 자율주행")
COMMON_TEXT = ("공고 하단에 한 번만 적힌 공통 정보는 '공통'에 넣으세요: 근무지, 전형 절차, 복지(목록). "
               "직무마다 따로 적힌 경우에만 직무 안에 넣으세요. ")


def common_enabled() -> bool:
    return os.environ.get("IMAGE_COMMON", "1") != "0"


def build_prompt(common: bool = True) -> str:
    head = ("이 이미지는 채용공고 상세입니다(세로로 긴 한 장을 위에서부터 잘라 순서대로 보냈습니다). "
            "보이는 글자만 읽고, 아래 JSON 객체 하나로만 답하세요. 설명 문장은 쓰지 마세요.\n"
            "이미지에 직무(포지션)가 여러 개면 직무마다 하나씩 나누세요. 한 개뿐이면 하나만 넣으세요. "
            "직무는 최대 4개까지만 넣으세요.\n")
    target = (f"구직 대상 직무만 직무 목록에 넣으세요. 대상: {TARGET}. 영업·마케팅·회계·인사·총무·구매·생산직·"
              "품질관리·웹/앱 개발 같은 직무는 넣지 마세요. 사내 ERP·그룹웨어 운영 직무는 제조 회사일 때만 넣으세요. "
              "대상이 하나도 없으면 직무를 빈 배열로 두세요.\n")
    shape_common = '{"공통": {"근무지": "", "전형 절차": "", "복지": []}, '
    shape_roles = ('"직무": [{"직무명": "", "근무 위치": "", "신입·경력": "", "학력 요건": "", '
                   '"담당 업무": [], "필수": [], "우대": [], "신입또는팀원": "예/아니오/모름"}]}')
    rules = ("연차·직급 규칙: 신입, 신입·경력, 경력무관 → 예 / 「경력」만 있고 연차 없음 → 팀원급 예 / "
             "경력 N년(N≤5) → 예, 6년 이상 → 아니오 / 팀장·책임·수석·리드만 → 아니오 / 표기가 전혀 없으면 모름. ")
    if common:
        return head + COMMON_TEXT + "\n" + target + rules + "\n" + shape_common + shape_roles + \
            "\n규칙: 보이지 않는 항목은 빈 문자열이나 빈 배열로 두세요. 추측하거나 요약하지 마세요. 목록 항목은 글자를 그대로 옮기세요."
    return head + target + rules + "\n{" + shape_roles + \
        "\n규칙: 보이지 않는 항목은 빈 문자열이나 빈 배열로 두세요. 추측하거나 요약하지 마세요. 목록 항목은 글자를 그대로 옮기세요."


def normalize(data: dict, common: bool) -> list[dict]:
    """AI 결과 → multi_role 직무 목록. 공통 근무지는 직무 근무지가 비었을 때만 채운다."""
    if not isinstance(data, dict):
        return []
    shared = (data.get("공통") or {}) if common else {}
    out = []
    for r in (data.get("직무") or [])[:4]:
        if not isinstance(r, dict):
            continue
        title = str(r.get("직무명") or "").strip()
        if not title or r.get("신입또는팀원") == "아니오":
            continue
        role = {"title": title,
                "location": str(r.get("근무 위치") or shared.get("근무지") or "").strip(),
                "career": str(r.get("신입·경력") or "").strip(),
                "education": str(r.get("학력 요건") or "").strip(),
                "tasks": list(r.get("담당 업무") or []),
                "required": list(r.get("필수") or []),
                "preferred": list(r.get("우대") or [])}
        if common:
            role["process"] = str(shared.get("전형 절차") or "").strip()
            role["benefits"] = list(shared.get("복지") or [])
        out.append(role)
    return out


def read(urls: list[str], key: str, model: str, common: bool = True) -> dict:
    """이미지 조각을 한 번 호출해 결과를 돌려준다. {'data','truncated','tokens_in','tokens_out','cost_usd','images'}"""
    from app.routers import ai as ai_mod
    from scripts.collect import AI_MODEL, SLICE_H, SLICE_OVERLAP
    from scripts.test_image_read import estimate_cost, fetch_image, slice_image
    from scripts.image_ocr import filter_parts
    parts_all = []
    for u in urls:
        data, media, _ = fetch_image(u)
        parts, _ = slice_image(data, media, SLICE_H, SLICE_OVERLAP)
        parts_all += parts
    kept = filter_parts(parts_all)          # 글씨 없는 조각은 AI에 보내지 않는다
    if not kept:
        return {"data": {"직무": []}, "truncated": False, "tokens_in": 0, "tokens_out": 0,
                "images": 0, "cost_usd": 0.0, "skipped": "글씨 없음"}
    images = [{"media_type": m, "data": base64.b64encode(d).decode()} for d, m in kept]
    res = ai_mod._call("anthropic", key, model or AI_MODEL, [{"role": "user", "text": build_prompt(common)}], images, IMAGE_MAX_TOKENS)
    truncated = bool(res.get("truncated"))
    data = None if truncated else ai_mod._parse_json(res["text"])
    return {"data": data, "truncated": truncated, "tokens_in": res["in"] or 0, "tokens_out": res["out"] or 0,
            "images": len(images), "cost_usd": estimate_cost("anthropic", model or AI_MODEL, res["in"], res["out"]) or 0.0}


SINGLE_FILL = {"필수": "required", "우대": "preferred", "근무 위치": "location", "신입·경력": "career",
               "학력 요건": "education", "전형 절차": "process", "복지": "benefits", "급여(공고)": "pay"}


def fill_single(job, role: dict, today: date, by: str = "image") -> dict:
    """직무가 하나인 이미지 공고: 빈칸만 채운다. 담당 업무는 빈칸일 때만 직접 넣는다."""
    from app.gaps import apply_fill
    def flat(v):
        return " / ".join(str(x).strip() for x in v if str(x).strip()) if isinstance(v, list) else v
    fields = {col: flat(role[k]) for col, k in SINGLE_FILL.items() if role.get(k)}
    res = apply_fill(job, fields, by=by, today=today)
    applied, skipped = list(res["applied"]), dict(res["skipped"])
    raw = dict(job.raw or {})
    tasks = role.get("tasks") or []
    if tasks and not str(raw.get("담당 업무") or "").strip():
        raw["담당 업무"] = " / ".join(str(x).strip() for x in tasks if str(x).strip())
        log = dict(raw.get("채움 기록") or {}); log["담당 업무"] = f"{by} {today.isoformat()}"; raw["채움 기록"] = log
        applied.append("담당 업무")
        job.raw = raw
    return {"applied": applied, "skipped": skipped}


def run_images(db, max_n: int, apply: bool, reader, today: date | None = None, common: bool | None = None) -> dict:
    """아직 검사하지 않은 이미지 공고를 읽어 직무 2개 이상이면 나눈다. 잘리면 '확인 필요' 알림."""
    from sqlalchemy import select
    from app.alerts import add_alert
    from app.models import Job
    today = today or date.today()
    common = common_enabled() if common is None else common
    out = {"mode": "저장함" if apply else "미리보기", "검사": 0, "나눔": 0, "잘림(확인 필요)": 0, "단일·없음": 0, "결과": []}
    jobs = [j for j in db.execute(select(Job).order_by(Job.id.desc())).scalars()
            if (j.raw or {}).get("이미지 공고") and (j.raw or {}).get("이미지 주소")
            and not (j.raw or {}).get("합본 공고 표시") and not (j.raw or {}).get("이미지 직무 검사")
            and not str(j.status or "").startswith("마감")]
    for j in jobs[:max_n]:
        out["검사"] += 1
        res = reader(list((j.raw or {}).get("이미지 주소") or []), common)
        if res.get("skipped"):
            out["글씨 없음"] = out.get("글씨 없음", 0) + 1
            if apply:
                raw = dict(j.raw or {}); raw["이미지 직무 검사"] = today.isoformat(); j.raw = raw
            continue
        if res.get("truncated"):
            out["잘림(확인 필요)"] += 1
            out["결과"].append({"id": j.id, "회사": j.company, "제목": j.title[:40], "상태": "잘림"})
            if apply:
                add_alert(db, "출력 잘림", f"{j.company} · {j.title[:40]}",
                          f"id {j.id}: 이미지 공고 출력이 한도({IMAGE_MAX_TOKENS} 토큰)를 넘어 잘렸습니다. 직접 확인하세요.", today)
                raw = dict(j.raw or {}); raw["이미지 직무 검사"] = today.isoformat(); j.raw = raw
            continue
        roles = normalize(res.get("data"), common)
        from app.welfare import welfare_categories as _wc
        for r in roles:
            r["benefits"] = _wc(db, " / ".join(str(x) for x in (r.get("benefits") or [])))
        if len(roles) == 1:
            # 직무가 하나면 나누지 않고, 그 직무 내용으로 이 공고의 빈칸만 채운다(이미 있는 값은 건드리지 않음).
            out["단일·채움"] = out.get("단일·채움", 0) + 1
            filled = fill_single(j, roles[0], today) if apply else None
            out.setdefault("단일 결과", []).append({"id": j.id, "회사": j.company, "직무": roles[0]["title"],
                                                  "채운 칸": (filled or {}).get("applied", [])})
            if apply:
                raw = dict(j.raw or {}); raw["이미지 직무 검사"] = today.isoformat(); j.raw = raw
            continue
        if len(roles) == 0:
            out["단일·없음"] += 1
            if apply:
                raw = dict(j.raw or {}); raw["이미지 직무 검사"] = today.isoformat(); j.raw = raw
            continue
        payload = {"parent_source_key": j.source_key, "roles": roles}
        result = mr.import_roles(db, payload, apply)
        out["나눔"] += 1
        out["결과"].append({"id": j.id, "회사": j.company, "직무": [r["title"] for r in roles],
                            "저장 대상": [s["title"] for s in result.get("selected", [])], "제외": result.get("excluded", [])})
        if apply:
            raw = dict(j.raw or {}); raw["이미지 직무 검사"] = today.isoformat(); j.raw = raw
    if apply:
        db.commit()
    return out
