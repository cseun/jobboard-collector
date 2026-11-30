"""공고 제목을 한 가지 규격으로 맞춘다.

규격: '<직무명> (<신입/경력 표기>)'  — 표기가 없으면 괄호 없이 직무명만.
  예) '[사람인] 로봇 소프트웨어 개발자 채용합니다 ★' → '로봇 SW 개발자 (신입/경력)'
      'SW 개발자 (신입) 모집합니다.' → 'SW 개발자 (신입)'

정리 순서
  1. 문장 어미(입니다·합니다·습니다·해요 …)와 장식 기호(★ ● ※ …) 제거
  2. 앞의 [사이트명] · 【】 · <> 꼬리표 제거
  3. 신입/경력 표기를 찾아 뒤로 뺀다(괄호든 끝 단어든) → 표준 표기로 통일
  4. 뒤의 '채용·모집·구인' 문구 제거
  5. 용어 통일(소프트웨어→SW 등)
  6. 표준 형식으로 다시 붙인다
같은 입력을 여러 번 넣어도 결과가 같아야 한다(idempotent).
"""
import re

ENDING = re.compile(r"\s*(?:입니다|합니다|습니다|니다|해요|이에요|예요)\s*[.!?]*\s*$")
DECOR = re.compile(r"[★☆●○◆◇■□▶▷※◎]+")
PREFIX = re.compile(r"^\s*(?:\[[^\]]*\]|【[^】]*】|<[^>]*>)\s*")
HIRE_TAIL = re.compile(r"\s*(?:인재\s*)?(?:채용|모집|구인)(?:\s*공고)?\s*[.!?]*\s*$")

# 신입/경력 표기 (괄호 안, 또는 제목 끝의 단독 표기)
_TAG_BODY = r"(?:신입\s*[/·,&]\s*경력|경력\s*[/·,&]\s*신입|신입\s*(?:및|or)\s*경력|경력\s*무관|신입|경력\s*\d+\s*년\s*(?:이상|이하)?|경력|인턴)"
TAG_PAREN = re.compile(r"\s*\(\s*(" + _TAG_BODY + r")[^()]*\)\s*$")
TAG_TAIL = re.compile(r"\s+(" + _TAG_BODY + r")\s*$")
TAG_HEAD = re.compile(r"^\s*\(?\s*(" + _TAG_BODY + r")\s*\)?\s+(?=\S)")

TERMS = [
    (re.compile(r"소프트웨어"), "SW"),
    (re.compile(r"하드웨어"), "HW"),
    (re.compile(r"인공지능"), "AI"),
    (re.compile(r"\bsoftware\b", re.IGNORECASE), "SW"),
    (re.compile(r"\bhardware\b", re.IGNORECASE), "HW"),
]


def _tag(raw: str) -> str:
    """신입/경력 표기를 표준 한 가지로 바꾼다."""
    t = re.sub(r"\s+", "", raw)
    if "신입" in t and "경력" in t or "경력무관" in t:
        return "신입/경력"
    if t == "인턴":
        return "인턴"
    if t.startswith("신입"):
        return "신입"
    m = re.search(r"경력(\d+)년(이상|이하)?", t)
    if m:
        return f"경력 {m.group(1)}년 {m.group(2) or '이상'}"
    return "경력"


HOPE_ROLE = re.compile(r"\s*\(\s*희망\s*직무[^)]*\)")


def join_role_title(posting_title: str, role: str) -> str:
    """공고명을 정리한 뒤 ' - 직무'를 붙인다. 이미 직무가 들어 있으면 그대로 둔다.
    예) '상시인재Pool (희망직무: 필드엔지니어)' + '필드엔지니어' → '상시인재Pool - 필드엔지니어'"""
    base = HOPE_ROLE.sub("", clean_title(posting_title or "")).strip(" -·,/")
    role = re.sub(r"\s+", " ", str(role or "")).strip()
    if not role:
        return base
    if not base or role in base:
        return base or role
    return f"{base} - {role}"


def clean_title(title: str) -> str:
    t = re.sub(r"\s+", " ", (title or "")).strip()
    t = DECOR.sub(" ", t)
    t = re.sub(r"\s*재(?:공고|모집)\s*", " ", t)          # 재공고·재모집은 공고 재게시 표시라 뺀다
    if ";" in t and t.split(";")[0].strip():      # '직무명; 담당 업무 설명…' 형태면 앞부분(직무명)만
        t = t.split(";")[0].strip()
    prev = None
    while prev != t:                      # '합니다.'처럼 여러 번 겹쳐도 한 번에 떼기
        prev = t
        t = ENDING.sub("", t).strip()
    while PREFIX.search(t):
        t = PREFIX.sub("", t, count=1)
    t = re.sub(r"\s+", " ", t).strip()
    for _ in range(3):                    # '신입 채용' 같은 꼬리 문구를 떼고 나서 표기를 찾는다
        t = HIRE_TAIL.sub("", t).strip()
    tag = ""
    m = TAG_PAREN.search(t) or TAG_TAIL.search(t)
    if m:
        tag = _tag(m.group(1))
        t = t[:m.start()].strip()
    else:
        h = TAG_HEAD.search(t)
        if h:
            tag = _tag(h.group(1))
            t = t[h.end():].strip()
    for _ in range(3):
        t = HIRE_TAIL.sub("", t).strip()
    for rx, rep in TERMS:
        t = rx.sub(rep, t)
    t = re.sub(r"\s+", " ", t).strip(" -·,/")
    return f"{t} ({tag})" if tag and t else t
