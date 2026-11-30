"""공고 제목을 저장할 때 문장 어미(입니다·합니다 등)를 떼어낸다.

예: 'AI 엔지니어 채용합니다.' → 'AI 엔지니어 채용'
    'SW 개발자입니다' → 'SW 개발자'
"""
import re

ENDING = re.compile(r"\s*(?:입니다|합니다|습니다|니다|해요|이에요|예요)\s*[.!?]*\s*$")


def clean_title(title: str) -> str:
    t = re.sub(r"\s+", " ", (title or "")).strip()
    prev = None
    while prev != t:                      # '합니다.'처럼 여러 번 겹쳐도 한 번에 떼기
        prev = t
        t = ENDING.sub("", t).strip()
    return t
