"""LS ITC 2027 채용연계형 인턴 공고를 직무별로 등록한다.

    python -m scripts.add_ls_itc_2026          # 운영 DB 조회·미리보기
    python -m scripts.add_ls_itc_2026 --apply  # 없으면 추가, 합본은 숨김

AI API 호출 없음. 기존 수기 내용은 덮어쓰지 않는다.
"""
import argparse
import json
import re
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Job
from scripts.sync_sheet import classify


OFFICIAL = "https://lsitc.recruiter.co.kr/career/jobs/134608"
SARAMIN = "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=55586393"
CATCH = "https://www.catch.co.kr/Comp/CompSummary/MB6692"
DETAIL_SOURCE = "https://www.work24.go.kr/wk/a/b/1500/empDetailAuthView.do?infoTypeCd=OEW&infoTypeGroup=tb_workinfoopen&wantedAuthNo=185878"
JOBKOREA = "https://www.jobkorea.co.kr/Recruit/GI_Read/50376620"
JOBPLANET = "https://www.jobplanet.co.kr/companies/377089/reviews/%EC%97%98%EC%97%90%EC%8A%A4%EC%95%84%EC%9D%B4%ED%8B%B0%EC%94%A8"
KST = timezone(timedelta(hours=9))
DUE = datetime(2026, 11, 29, 23, 59, tzinfo=KST)
COMPANY = "엘에스아이티씨"
PREFIX = "role:lsitc:134608:"
ROLES = (
    {
        "key": PREFIX + "ai_service_plan_development",
        "title": "AI 서비스 기획 및 개발",
        "tasks": [
            "LS그룹 생성형 AI 서비스 기능 기획 및 요구사항 정의 지원",
            "프롬프트 설계, RAG·에이전트 기능 구현, 사용자 의견 분석과 개선",
            "LLM·MCP 등 AI 신기술 조사 및 보고 자료 작성",
            "사내 AI 활용 가이드 및 교육 자료 작성 지원",
        ],
        "required": [
            "한 가지 이상의 프로그래밍 언어로 기본적인 개발 가능",
            "생성형 AI 서비스 활용 경험과 LLM 기본 이해",
            "조사 내용을 논리적으로 문서화하고 전달할 수 있는 역량",
        ],
        "preferred": [
            "컴퓨터공학·AI·데이터사이언스·산업공학 관련 전공",
            "LLM API를 활용한 서비스 또는 프로젝트 개발 경험",
            "RAG·MCP·LangChain·LangGraph 활용 경험",
        ],
    },
    {
        "key": PREFIX + "ai_service_system_operation",
        "title": "AI 서비스 시스템 운영",
        "tasks": [
            "계열사 생성형 AI 서비스 구축 및 운영",
            "AI 바이브 코딩을 활용한 계열사 과제 수행",
        ],
        "required": [
            "생성형 AI를 활용한 바이브 코딩 역량",
            "프론트엔드·백엔드·Framework·Non-SQL DB·RBMS의 이해 (원문 표기)",
        ],
        "preferred": [
            "컴퓨터공학 또는 AI 관련 전공",
            "생성형 AI에 대한 이해",
            "RAG 구현, LLM 파인튜닝, 그래프 DB 또는 벡터 검색 기능 구현 경험",
        ],
    },
)


def company_key(name):
    return re.sub(r"\(주\)|㈜|주식회사|[\s()·-]", "", name or "").lower()


def is_ls_itc(name):
    key = company_key(name)
    return "엘에스아이티씨" in key or "lsitc" in key


def is_parent(job):
    if not is_ls_itc(job.company):
        return False
    blob = " ".join((job.source_key, str((job.raw or {}).get("원문 URL", "")), job.title))
    return ("134608" in blob or "55586393" in blob or
            ("채용연계형" in blob and "인턴" in blob)) and not job.source_key.startswith(PREFIX)


def lines(items):
    return "\n".join("- " + item for item in items)


def raw_for(role, now):
    title = role["title"]
    return {
        "구분": "[신규·직무별 확인]",
        "기업명": COMPANY,
        "공고명·담당 업무": title,
        "원문 공고명": "2027 LS ITC 채용연계형 인턴 모집",
        "원문 URL": f"[LS ITC 채용](%s)" % OFFICIAL,
        "관련 공고": f"[사람인](%s)" % SARAMIN,
        "접수 상태": "접수중" if now <= DUE else "마감",
        "마감(KST)": "11/29 23:59",
        "근무 위치": "서울",
        "신입·경력": "채용연계형 인턴",
        "학력 요건": "학사(4년제 대졸) 이상 또는 2027년 2월 졸업예정자",
        "공통 지원 자격": "2027년 4월부터 정규 입사 가능 · 해외여행 결격사유 없음 · 남성은 병역필 또는 면제",
        "담당 업무": lines(role["tasks"]),
        "필수": lines(role["required"]),
        "우대": lines(role["preferred"]),
        "전형 절차": "서류 심사 → 면접 → 인턴십(3개월) → AI 역량검사 → 최종 면접 → 입사",
        "인턴 기간": "2027년 1~3월 (정규직 전환 가능 시기: 2027년 4월)",
        "급여(공고)": "회사 내규에 따름 (잡코리아 표기 · 인턴 급여액 미공개)",
        "회사 복지(외부)": "구내식당·식사 지원, 교육비, 성과급, 자녀교육비, 가족 의료비, 주거비 지원 등 (잡코리아 기업정보 · 인턴 적용 여부 미확인)",
        "회사 복지 출처": JOBKOREA,
        "회사 설명·제품": "LS 계열사 · 컴퓨터 시스템 통합 자문 및 구축 서비스업",
        "기업형태": "대기업",
        "사원수": "216명 (캐치, 2026.03 기준)",
        "매출액": "1,369억 원 (캐치, 2025.12 기준)",
        "회사 주소": "서울 용산구 한강대로 92",
        "회사 정보 출처": CATCH,
        "잡플래닛 리뷰": "2.8/5 (81건 · 조회 시점 기준, 재직자 평가)",
        "잡플래닛 출처": JOBPLANET,
        "상세 본문 출처": DETAIL_SOURCE,
        "직무별 공고 키": role["key"],
        "합본 공고 키": OFFICIAL,
        "등록일": "2026-11-18",
        "최초 수집": now.date().isoformat(),
        "최종 확인": now.strftime("%m/%d"),
        "출처": "공식 공고·직무별 상세 사본·캐치",
        **classify(title, COMPANY),
    }


def add_jobs(db, apply=False, now=None):
    now = now or datetime.now(KST)
    jobs = list(db.scalars(select(Job)))
    parents = [j for j in jobs if is_parent(j)]
    outcome = {"mode": "저장" if apply else "미리보기", "deadline": DUE.isoformat(),
               "parent_ids": [j.id for j in parents], "roles": []}
    for role in ROLES:
        existing = next((j for j in jobs if j.source_key == role["key"] or
                         (is_ls_itc(j.company) and
                          j.title.strip() == role["title"])), None)
        raw = raw_for(role, now)
        outcome["roles"].append({"title": role["title"], "source_key": role["key"],
                                 "action": "기존 공고 보강" if existing else "새 공고 추가",
                                 "existing_id": existing.id if existing else None})
        if not apply:
            continue
        if existing:
            before = dict(existing.raw or {})
            for key, value in raw.items():
                if not before.get(key):
                    before[key] = value
            existing.raw = before
            if not existing.deadline_date:
                existing.deadline_date, existing.deadline_time = DUE.date(), "23:59"
                existing.deadline_text = "11/29 23:59"
        else:
            db.add(Job(source_key=role["key"], company=COMPANY, title=role["title"],
                       location=raw["근무 위치"], status=raw["접수 상태"],
                       deadline_text=raw["마감(KST)"], deadline_date=DUE.date(),
                       deadline_time="23:59", last_checked=raw["최종 확인"],
                       posted_date=date(2026, 11, 18), first_seen=now.date(), raw=raw))
    if apply:
        for parent in parents:
            before = dict(parent.raw or {})
            before["합본 공고 표시"] = "직무별 공고로 분리됨"
            before["직무별 공고 키"] = [role["key"] for role in ROLES]
            parent.raw = before
        db.commit()
    return outcome


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    with SessionLocal() as session:
        print(json.dumps(add_jobs(session, args.apply), ensure_ascii=False, indent=2))
