"""상세 확인: 공고 본문을 한 번만 보내서 직무 분할 · 구직 대상 · 신입·팀원 · 관련도를 한꺼번에 판정한다.

    python -m scripts.detail_check --max 50            # 미리보기 (AI 호출은 함, 저장 안 함)
    python -m scripts.detail_check --max 50 --apply    # 저장

대상: 활성 공고, 본문 있음, 관련도 △ 이거나 제목에 직급 말이 있는 공고, 아직 상세 확인 안 한 공고.
판정: 대상 예 + 신입·팀원 예 → ○ (세모 지움) / 대상 아니오 → × / 그 밖(모름 포함) → △ 유지.
직무가 2개 이상이면 직무별 공고로 나눈다(multi_role). 잘리면 저장하지 않고 '확인 필요' 알림.
"""
import argparse
import re
from datetime import date

from scripts import multi_role as mr
from scripts import sync_sheet as ss

MARK = "상세 확인"
MIN_BODY = 100
MAX_TOKENS = 16000
BATCH_MAX_TOKENS = 128000    # 여러 공고를 한 번에 보낼 때의 출력 상한
USAGE = {"호출": 0, "입력 토큰": 0, "출력 토큰": 0, "누락": 0}   # 실행 한 번의 AI 호출 수와 토큰 (비교 측정용)
DEFAULT_BATCH = 3            # 한 번에 보내는 공고 수
TITLE_PAT = re.compile(r"팀장|책임|수석|리드|파트장|실장|그룹장|매니저|Lead|Manager|연구원|선임|주임|사원|팀원", re.I)
TARGET = ("로봇(제어·ROS·AMR·협동로봇), 제조·반도체·디스플레이 장비 SW, 머신비전·비전·영상처리·검사 SW, "
          "스마트팩토리·공장자동화(PLC·MES), 임베디드·펌웨어, AI·LLM·AX 개발, SW 테스트·검증(QA), 자율주행")
PROMPT = (
    "아래 채용공고를 하나씩 나눠서 판단하세요. JSON 객체 하나로만 답하세요.\n"
    "직무(포지션)가 여러 개면 직무마다 하나씩 나누세요(최대 4개).\n"
    f"직무마다: 구직 대상 여부(대상: {TARGET}). 사내 ERP·그룹웨어 운영은 제조 회사일 때만 대상.\n"
    "신입·팀원 여부 규칙:\n"
    "- 신입, 신입·경력, 경력무관 → 예\n"
    "- 「경력」만 있고 연차가 없으면 경력 처리 → 팀원급 예\n"
    "- 경력 N년 (N≤5) → 예, 6년 이상 → 아니오\n"
    "- 팀장·책임·수석·리드 직급만이면 아니오\n"
    "- 채용 구분·경력 표기가 전혀 없으면 모름. 추측하지 마세요.\n"
    "직무 중 대상이 하나라도 있으면 공고의 대상은 예, 대상 직무 중 신입·팀원이 하나라도 있으면 공고의 신입또는팀원은 예입니다.\n"
    "고용형태는 본문에 적힌 대로 정규직·계약직·인턴·파견·프리랜서 중 하나, 없으면 모름.\n"
    "요구: 필수·우대 문장에 실제로 나온 기술만 아래 목록에서 고르세요. 필수가 '또는'으로 묶이면 'A|B'로 쓰세요. 목록에 없으면 쓰지 마세요.\n"
    "요구 기술 목록: {TECH_LIST}\n"
    "담당 업무는 핵심 키워드형으로 3~6개, 한 항목 15자 안팎(예: '검사 SW 개발·유지보수', 'C++/MFC 앱', '카메라·조명 연동'). "
    "필수·우대는 한 항목 25자 안팎으로 최대 10개(원문에 있는 것만, 많으면 중요한 것부터). 전형 절차·복지·급여는 짧게. 목록 기호 없이 명사형으로 쓰세요(예: '과제 제출 필수'). "
    "기술·경험·자격·절차처럼 구체적인 것만 쓰고, '문제를 분석하는 분'처럼 추상적인 문장은 빼세요. 본문에 없으면 빈 값으로 두세요. 추측하지 마세요.\n"
    "직무들이 공통으로 쓰는 조건(학력·근무지·전형 절차·복지·급여)은 '공통'에 한 번만 적으세요.\n"
    "형식: {\"대상\": \"예/아니오\", \"신입또는팀원\": \"예/아니오/모름\", \"고용형태\": \"\", \"요구\": {\"필수\": [], \"우대\": []}, \"공통\": {\"학력 요건\": \"\", \"근무 위치\": \"\", \"전형 절차\": \"\", \"복지\": [], \"급여(공고)\": \"\"}, \"직무\": [{\"직무명\": \"\", \"근무 위치\": \"\", "
    "\"신입·경력\": \"\", \"학력 요건\": \"\", \"담당 업무\": [], \"필수\": [], \"우대\": [], \"전형 절차\": \"\", \"복지\": [], \"급여(공고)\": \"\", \"신입또는팀원\": \"예/아니오/모름\"}]}\n"
    "보이지 않는 항목은 빈 값으로 두고, 추측하거나 요약하지 마세요.\n\n"
)


EMP_RULES = [("정규", "정규직"), ("계약", "계약직"), ("인턴", "인턴"), ("파견", "파견직"), ("프리랜서", "프리랜서")]


def normalize_emp(v) -> str:
    """고용형태 표기를 보드 값(정규직·계약직·인턴·파견직·프리랜서)으로. 모르면 빈 문자열."""
    t = str(v or "")
    for key, val in EMP_RULES:
        if key in t:
            return val
    return ""


def set_emp(raw: dict, emp: str, today: date) -> None:
    """고용 형태 칸 저장. 상세 요강을 다시 읽어 값이 달라지면 바꾸고 이전 값은 '고용 형태 이력'에 남긴다. 직접 입력한 값은 건드리지 않는다."""
    if not emp or str(raw.get("고용 형태 출처") or "").startswith("직접"):
        return
    prev = raw.get("고용 형태")
    if prev and prev != emp:
        raw.setdefault("고용 형태 이력", []).append({"값": prev, "날짜": today.isoformat()})
    raw["고용 형태"] = emp
    raw["고용 형태 출처"] = f"상세 요강 {today.isoformat()}"


def verdict(data: dict) -> str:
    """○ / × / △ 중 하나. 판정이 안 되면 △ (세모 유지)."""
    d, s = data.get("대상"), data.get("신입또는팀원")
    if d == "아니오":
        return "×"
    if d == "예" and s == "예":
        return "○"
    return "△"


def roles_of(data: dict) -> list[dict]:
    out = []
    for r in (data.get("직무") or [])[:4]:
        if not isinstance(r, dict) or not str(r.get("직무명") or "").strip():
            continue
        if r.get("신입또는팀원") == "아니오" or r.get("신입또는팀원") is False:
            continue
        out.append({"title": str(r["직무명"]).strip(), "location": str(r.get("근무 위치") or "").strip(),
                    "career": str(r.get("신입·경력") or "").strip(), "education": str(r.get("학력 요건") or "").strip(),
                    "tasks": list(r.get("담당 업무") or []), "required": list(r.get("필수") or []),
                    "preferred": list(r.get("우대") or []), "process": str(r.get("전형 절차") or "").strip(),
                    "benefits": list(r.get("복지") or []), "pay": str(r.get("급여(공고)") or "").strip()})
    return out


def _flat(s) -> str:
    return re.sub(r"\s+", "", str(s or "")).lower()


def clean_item(v) -> str:
    """'- ', '•', '·' 같은 목록 기호와 앞뒤 공백을 뗀다."""
    return re.sub(r"^[\s\-•·ㆍ*]+", "", str(v or "")).strip()


def supported(v, body: str) -> bool:
    """AI가 줄여 쓴 문장이 원문의 핵심 단어를 대부분(60% 이상) 담고 있으면 원문 근거가 있다고 본다."""
    toks = [t.lower() for t in re.findall(r"[0-9A-Za-z가-힣+#.]+", str(v or "")) if len(t) >= 2]
    if not toks:
        return False
    b = (body or "").lower()
    return sum(1 for t in toks if t in b) / len(toks) >= 0.6


def grounded(role: dict, body: str) -> dict:
    """AI가 낸 항목 중 원문 근거가 있는 것만 남긴다(없으면 빈 값). 목록 기호는 뗀다."""
    out = dict(role)
    for k in ("location", "career", "education", "process", "pay"):
        v = clean_item(out.get(k))
        out[k] = v if v and supported(v, body) else ""
    caps = {"tasks": 6, "required": 10, "preferred": 10, "benefits": 6}     # 항목이 너무 많으면 칸이 길어지므로 상한
    for k, cap in caps.items():
        items = [clean_item(x) for x in (out.get(k) or [])]
        out[k] = [x for x in items if x and supported(x, body)][:cap]
    out["benefits"] = [x for x in out.get("benefits") or []]          # 대표 항목 분류는 저장할 때 DB(welfare_keywords)로
    return out


def inherit_common(roles: list[dict], data: dict, body: str) -> list[dict]:
    """직무에 비어 있는 학력·근무지·전형·복지·급여는 공통 조건(원문에 있는 것만)으로 채운다."""
    common = data.get("공통") if isinstance(data, dict) and isinstance(data.get("공통"), dict) else {}
    shared = grounded({"location": common.get("근무 위치"), "education": common.get("학력 요건"),
                       "process": common.get("전형 절차"), "benefits": common.get("복지") or [],
                       "pay": common.get("급여(공고)")}, body)
    out = []
    for r in roles:
        r = dict(r)
        for key in ("location", "education", "process", "pay"):
            if not r.get(key) and shared.get(key):
                r[key] = shared[key]
        if not r.get("benefits") and shared.get("benefits"):
            r["benefits"] = shared["benefits"]
        out.append(r)
    return out


MAX_ATTEMPTS = 2     # 같은 공고의 항목 채우기 시도 상한 (잘림·응답 실패 시 재시도)


def is_done(j) -> bool:
    """항목 채우기가 끝난 공고인가. 옛 공고(fill_state가 비어 있음)는 raw의 '상세 확인' 표시로 본다."""
    if getattr(j, "fill_state", None):
        return j.fill_state == "완료"
    return bool((j.raw or {}).get(MARK))


def mark_done(j, reason: str = "") -> None:
    j.fill_state = "완료"
    j.fill_reason = (reason or "")[:200] or None


def mark_retry(j, reason: str) -> None:
    """시도 횟수를 올린다. 상한에 닿으면 완료(사유 기록)로 바꾼다."""
    j.fill_attempts = (j.fill_attempts or 0) + 1
    if j.fill_attempts >= MAX_ATTEMPTS:
        mark_done(j, f"{reason} (재시도 {j.fill_attempts}회 후 중단)")
    else:
        j.fill_state = "미완료"
        j.fill_reason = reason[:200]


def candidates(jobs, limit: int, only_nos: set[int] | None = None):
    from app.gaps import is_active
    out = []
    for j in jobs:
        raw = j.raw or {}
        if only_nos is not None and j.job_no not in only_nos:
            continue
        if not is_active(j) or raw.get("합본 공고 표시") or is_done(j):
            continue
        if (getattr(j, "fill_attempts", None) or 0) >= MAX_ATTEMPTS:
            continue
        if len(raw.get("원문 본문") or "") < MIN_BODY:
            continue   # 본문 없는 공고는 재시도하지 않는다 (run에서 완료 처리)
        out.append(j)   # 제목 ○도 본문에서 직무 분할을 확인한다
    return out[:limit]


def req_tech_terms() -> list[str]:
    """보드의 기술 목록(reqTech). 요구 칸의 기술 이름은 이 목록에서만 쓴다."""
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "seed" / "shared.json"
    try:
        return [str(t) for t in json.loads(path.read_text(encoding="utf-8")).get("reqTech", []) if str(t).strip()]
    except Exception:
        return []


def _pieces(label: str) -> list[str]:
    return [x.lower() for x in re.split(r"[·/()\s,.]+", label) if len(x) >= 2]


def ground_req(data, body: str, terms: list[str]) -> dict | None:
    """AI가 고른 요구 기술 중 목록에 있고 필수·우대 원문에 실제로 나온 것만 남긴다. 없으면 None."""
    if not isinstance(data, dict) or not isinstance(data.get("요구"), dict) or not terms:
        return None
    b = (body or "").lower()

    def seen(name: str) -> bool:
        return name in terms and any(piece in b for piece in _pieces(name))
    out = {"필수": {"기술": [], "조건": []}, "우대": {"기술": [], "조건": []}}
    for item in (data["요구"].get("필수") or []):             # 'A|B' 는 '또는' 조건
        alts = [a.strip() for a in str(item).split("|") if a.strip()]
        if alts and all(a in terms for a in alts) and any(seen(a) for a in alts):
            joined = "|".join(alts)
            if joined not in out["필수"]["기술"]:
                out["필수"]["기술"].append(joined)
    for item in (data["요구"].get("우대") or []):
        name = str(item).strip()
        if seen(name) and name not in out["우대"]["기술"]:
            out["우대"]["기술"].append(name)
    if not out["필수"]["기술"] and not out["우대"]["기술"]:
        return None
    return out


def ai_reader(model: str | None = None):
    from app.routers import ai as ai_mod
    from app.db import SessionLocal
    from scripts.collect import TEXT_AI_MODEL, _ai_key
    model = model or TEXT_AI_MODEL

    def read(company: str, title: str, body: str):
        with SessionLocal() as db:
            key = _ai_key(db, None)
        text = f"{PROMPT.replace('{TECH_LIST}', ' / '.join(req_tech_terms()))}회사: {company}\n제목: {title}\n본문:\n{body[:6000]}"
        res = ai_mod._call("anthropic", key, model, [{"role": "user", "text": text}], [], MAX_TOKENS)
        USAGE["호출"] += 1; USAGE["입력 토큰"] += res.get("in") or 0; USAGE["출력 토큰"] += res.get("out") or 0
        if res.get("truncated"):
            return {"__truncated": True}
        return ai_mod._parse_json(res["text"])
    return read


def data_from_row(row: dict) -> dict:
    """결과 JSON 한 공고(row)를 AI 응답 모양으로 되돌린다. 저장 로직은 그대로 쓴다(AI 호출 없음)."""
    roles = []
    for r in row.get("직무 상세") or []:
        roles.append({"직무명": r.get("title", ""), "근무 위치": r.get("location", ""), "신입·경력": r.get("career", ""),
                      "학력 요건": r.get("education", ""), "담당 업무": r.get("tasks") or [], "필수": r.get("required") or [],
                      "우대": r.get("preferred") or [], "전형 절차": r.get("process", ""), "복지": r.get("benefits") or [],
                      "급여(공고)": r.get("pay", ""), "신입또는팀원": "예"})
    req = row.get("요구") or {}
    return {"대상": row.get("대상"), "신입또는팀원": row.get("신입또는팀원"), "고용형태": row.get("고용형태") or "모름",
            "요구": {"필수": ((req.get("필수") or {}).get("기술") or []), "우대": ((req.get("우대") or {}).get("기술") or [])},
            "직무": roles}


def reader_from_rows(rows: list[dict]):
    """결과 JSON을 원문 본문으로 찾아 주는 reader. 같은 본문이 없으면 None(재시도 대상으로 남음)."""
    by_body = {}
    for row in rows:
        body = row.get("원문 본문") or ""
        if body:
            by_body[body] = data_from_row(row)

    def read(company: str, title: str, body: str):
        return by_body.get(body)
    return read


def ai_reader_batch(model: str | None = None):
    """여러 공고를 한 요청에 보내고, 공고 번호별 결과를 받는다. 반환: {공고 id: 결과 dict | {'__truncated': True} | None}"""
    from app.routers import ai as ai_mod
    from app.db import SessionLocal
    from scripts.collect import TEXT_AI_MODEL, _ai_key
    model = model or TEXT_AI_MODEL

    def read_many(items: list[tuple[int, str, str, str]]) -> dict:
        with SessionLocal() as db:
            key = _ai_key(db, None)
        head = PROMPT.replace("{TECH_LIST}", " / ".join(req_tech_terms()))
        head += ("여러 공고를 한 번에 보냅니다. 각 공고를 따로 판단해서 {\"공고\": [ ... ]} 객체 하나로만 답하세요. "
                 "각 항목은 아래 형식 그대로이고 맨 앞에 \"번호\"를 공고 번호와 똑같이 넣으세요. 공고끼리 내용을 섞지 마세요.\n\n")
        body = "".join(f"=== 번호 {i} ===\n회사: {c}\n제목: {t}\n본문:\n{b[:6000]}\n\n" for i, c, t, b in items)
        res = ai_mod._call("anthropic", key, model, [{"role": "user", "text": head + body}], [], BATCH_MAX_TOKENS)
        USAGE["호출"] += 1; USAGE["입력 토큰"] += res.get("in") or 0; USAGE["출력 토큰"] += res.get("out") or 0
        if res.get("truncated"):
            return {i: {"__truncated": True} for i, *_ in items}
        data = ai_mod._parse_json(res["text"])
        got = {}
        for entry in (data.get("공고") if isinstance(data, dict) else None) or []:
            if isinstance(entry, dict) and str(entry.get("번호", "")).strip().isdigit():
                got[int(entry["번호"])] = entry
        missing = [i for i, *_ in items if got.get(i) is None]
        USAGE["누락"] += len(missing)                      # 묶음 응답에서 번호가 빠진 공고 수 (검증용)
        return {i: got.get(i) for i, *_ in items}
    return read_many


def _stream(cands, reader, reader_many, batch: int):
    """후보를 batch 건씩 묶어 (공고, 결과)를 차례로 낸다. reader_many가 없거나 1건이면 한 건씩 호출."""
    size = max(1, batch)
    for k in range(0, len(cands), size):
        chunk = cands[k:k + size]
        if reader_many and len(chunk) > 1:
            got = reader_many([(j.id, j.company or "", j.title or "", (j.raw or {}).get("원문 본문") or "") for j in chunk])
            for j in chunk:
                yield j, got.get(j.id)
        else:
            for j in chunk:
                yield j, reader(j.company or "", j.title or "", (j.raw or {}).get("원문 본문") or "")


POOL_TITLE = re.compile(r"인재\s*pool|인재\s*풀|상시\s*인재", re.I)


def single_role_title(base: str, roles: list[dict]) -> str | None:
    """직무가 하나로 확인되면 '공고명 - 직무'. 직무가 없거나 여러 개면 None."""
    from app.title_clean import join_role_title
    if len(roles) == 1 and str(roles[0].get("title") or "").strip():
        return join_role_title(base, str(roles[0]["title"]))
    return None


def pool_rename(title: str, roles: list[dict]) -> str | None:
    """상시인재 Pool 공고(제목에 인재풀 표시)가 직무 1개로 확인되면 '공고명 - 직무'. 아니면 None."""
    if POOL_TITLE.search(title or "") and len(roles) == 1 and str(roles[0].get("title") or "").strip():
        from app.title_clean import join_role_title
        return join_role_title(title, str(roles[0]["title"]))
    return None


def run(db, limit: int, apply: bool, reader, today: date | None = None, only_nos: set[int] | None = None,
        reader_many=None, batch: int = 1) -> dict:
    from sqlalchemy import select
    from app.alerts import add_alert
    from app.models import Job
    from app.gaps import is_active
    from scripts.title_judge import tag_relevance
    today = today or date.today()
    jobs = list(db.execute(select(Job).order_by(Job.id)).scalars())      # 실행마다 같은 순서로 골라 비교가 가능하게
    out = {"mode": "저장함" if apply else "미리보기", "대상": 0, "○": 0, "×": 0, "△ 유지": 0, "잘림": 0, "직무 나눔": 0, "Pool 원본 삭제": 0, "결과": []}
    from scripts.cleanup_excluded import user_text, is_referenced
    user_data = user_text(db) if apply else ""
    if apply and only_nos is None:
        # 본문이 없는 공고는 사이트에서 다시 받지 않고 완료 처리(사유 기록). 이미지 공고는 이미지 경로가 맡으므로 제외
        for j in jobs:
            raw = j.raw or {}
            if is_done(j) or not is_active(j) or raw.get("합본 공고 표시") or raw.get("이미지 공고"):
                continue
            if len(raw.get("원문 본문") or "") < MIN_BODY:
                mark_done(j, "본문 없음 (재시도 안 함)")
                out["본문 없음 완료"] = out.get("본문 없음 완료", 0) + 1
        db.commit()
    for j, data in _stream(candidates(jobs, limit, only_nos), reader, reader_many, batch):
        out["대상"] += 1
        if isinstance(data, dict) and data.get("__truncated"):
            out["잘림"] += 1
            if apply:
                add_alert(db, "출력 잘림", f"{j.company} · {j.title[:40]}", f"id {j.id}: 상세 확인 출력이 잘렸습니다. 직접 확인하세요.", today)
                mark_retry(j, "AI 출력 잘림")
                db.commit()
            continue
        if not isinstance(data, dict):
            out["△ 유지"] += 1
            if apply:
                mark_retry(j, "AI 응답 없음")
                db.commit()
            continue
        v = verdict(data)
        out["○" if v == "○" else "×" if v == "×" else "△ 유지"] += 1
        from scripts.role_split import company_context, mark_it_ops
        roles = [grounded(r, (j.raw or {}).get("원문 본문") or "") for r in roles_of(data)]
        roles = inherit_common(roles, data, (j.raw or {}).get("원문 본문") or "")   # 직무 공통 조건(학력 등)을 각 직무에도
        roles = mark_it_ops(roles, company_context(j.raw or {}))         # 사내 IT 직무: 회사 분야·사업내용으로 판단
        from app.welfare import welfare_categories as _wc
        for r in roles:                                                   # 복지 문장 → 대표 항목(DB LIKE)
            r["benefits"] = _wc(db, " / ".join(str(x) for x in (r.get("benefits") or [])))
        body_text = (j.raw or {}).get("원문 본문") or ""
        row = {"id": j.id, "회사": j.company, "제목": j.title, "원문 본문": body_text,          # 검증용: 원문 전체와 채운 내용을 같이 본다
               "판정": v, "대상": data.get("대상"), "신입또는팀원": data.get("신입또는팀원"),
               "고용형태": normalize_emp(data.get("고용형태")), "요구": ground_req(data, body_text, req_tech_terms()),
               "직무": [r["title"] for r in roles], "직무 상세": roles}
        out["결과"].append(row)
        if apply:
            raw = dict(j.raw or {})
            if v in ("○", "×"):
                tag_relevance(raw, v)
                raw["관련도 이유"] = f"상세 확인: 대상 {data.get('대상')} · 신입·팀원 {data.get('신입또는팀원')}"
            raw.pop("직급 확인", None)
            set_emp(raw, normalize_emp(data.get("고용형태")), today)
            req = ground_req(data, (j.raw or {}).get("원문 본문") or "", req_tech_terms())
            if req and not raw.get("요구"):
                raw["요구"] = {**req, "근거": f"AI 상세 확인 {today.isoformat()} · 원문 일치 기술만"}
                out["요구 기술 저장"] = out.get("요구 기술 저장", 0) + 1
            base_name = raw.get("원래 공고명") or j.title or ""
            new_title = single_role_title(base_name, roles)
            if new_title and new_title != j.title:          # 직무가 하나면 '공고명 - 직무' (원래 공고명은 보관)
                raw.setdefault("원래 공고명", j.title or "")
                raw["공고명·담당 업무"] = new_title
                row["공고명 변경"] = new_title
                j.title = new_title
            raw[MARK] = today.isoformat()
            j.raw = raw
            mark_done(j, "" if roles else "원문에 항목 없음")     # 값이 없어도 완료 처리(빈칸 유지, 사유 기록)
            if len(roles) == 1:                               # 직무가 하나면 그 내용으로 이 공고의 빈칸을 채운다(이미 있는 값은 그대로)
                from scripts.image_roles import fill_single
                fill_single(j, roles[0], today, by="AI 상세 확인")
                out["빈칸 채움"] = out.get("빈칸 채움", 0) + 1
            db.commit()
        if len(roles) >= 2:
            payload = {"parent_source_key": j.source_key, "roles": roles}
            res = mr.import_roles(db, payload, apply)
            out["직무 나눔"] += 1
            row["저장 대상 직무"] = [s["title"] for s in res.get("selected", [])]
            if apply and POOL_TITLE.search(j.title or "") and not is_referenced(j, user_data):
                from app.models import utcnow
                j.deleted_at = utcnow()                   # 상시인재 Pool 원본은 직무 공고로 나눈 뒤 삭제 표시(내 데이터가 참조하면 남김)
                db.commit()
                out["Pool 원본 삭제"] += 1
                row["Pool 원본"] = "삭제"
    return out


def main(argv=None) -> int:
    import json
    from app.db import SessionLocal
    ap = argparse.ArgumentParser(description="상세 확인(한 번 호출로 분할·대상·팀원·관련도)")
    ap.add_argument("--max", type=int, default=50)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--model", default=None)
    ap.add_argument("--job-no", help="이 공고 번호(쉼표 구분)만 확인. 예: 40,87")
    ap.add_argument("--batch", type=int, default=DEFAULT_BATCH, help="한 번의 AI 호출에 묶을 공고 수 (기본 3, 1이면 한 건씩)")
    ap.add_argument("--from-file", help="이미 받은 결과 JSON을 AI 호출 없이 DB에 적용. 예: ~/apply_10.json")
    a = ap.parse_args(argv)
    only = {int(x) for x in a.job_no.split(",") if x.strip()} if a.job_no else None
    if a.from_file:
        # 결과 파일 적용: AI를 부르지 않고, 파일의 판단을 그대로 저장한다
        with open(a.from_file, encoding="utf-8") as f:
            rows = json.load(f)["결과"]
        from sqlalchemy import select as _select
        from app.models import Job as _Job
        with SessionLocal() as db:
            ids = [r["id"] for r in rows if r.get("id") is not None]
            nos = {n for (n,) in db.execute(_select(_Job.job_no).where(_Job.id.in_(ids))) if n is not None}
            result = run(db, len(rows), a.apply, reader_from_rows(rows), only_nos=nos, batch=1)
        result["AI 사용"] = {"호출": 0, "입력 토큰": 0, "출력 토큰": 0, "출처": a.from_file}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    with SessionLocal() as db:
        result = run(db, a.max, a.apply, ai_reader(a.model), only_nos=only,
                     reader_many=ai_reader_batch(a.model), batch=a.batch)
        result["AI 사용"] = {**USAGE, "묶음 크기": a.batch, "공고당 입력 토큰": round(USAGE["입력 토큰"] / max(1, result.get("대상", 0)))}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
