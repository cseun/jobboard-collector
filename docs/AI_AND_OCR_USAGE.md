# AI·OCR 사용 목록

> 모든 기능을 **종류**(OCR / AI 모델 / 규칙)와 **사용 파일**로 적었습니다.
> - **OCR**: Tesseract 같은 글자 인식 엔진. 신경망(머신러닝) 기반이지만 외부 API는 호출하지 않습니다 (서버 로컬).
> - **AI**: Claude Haiku (`claude-haiku-5-5`, 외부 Anthropic API 호출).
> - **규칙**: 정규식, 키워드, 유사도, HTML 파싱처럼 사람이 정한 규칙으로 처리합니다.
>
> 실행 상태는 2026-12-01 기준 설계 문서와 대화 기록에 따른 것이며, 서버에서 다시 확인해야 합니다.

## 1. 종류별 정리

| 종류 | 엔진·모델 | 외부 API 호출 | 쓰이는 곳 |
|---|---|---|---|
| OCR | Tesseract 5 (LSTM), 언어 `kor+eng` | 아니오 (서버 로컬) | 글씨 있는 조각 필터, 이미지 글자 읽기 |
| AI | Claude Haiku (`claude-haiku-5-5`) | 예 (Anthropic API) | 제목 판정, 직급 확인, 항목 채우기, 이미지 판독 |
| 규칙 | 정규식, 키워드, 유사도, HTML 파싱 | 아니오 | 상세 읽기 HTML 파싱, 회사 정보, 제목 정리, 중복 정리, 복지·경력·직무 분류 |
| 시험 후보 (미설치) | RapidOCR, PaddleOCR | 아니오 | 시험 계획만 있음 |

## 2. 기능별 사용 파일

| 기능 | 종류 | 주요 파일 | 입력 | 출력 | 실행 상태 |
|---|---|---|---|---|---|
| 제목 판정 | AI (Haiku) | `api/scripts/title_judge.py` (`judge`, `JUDGE_MODEL`, `PROFILE`), `api/scripts/collect.py` (`apply_judge`) | 공고 제목 (배치 30건) | ○·△·× (`judge_state`) | 신규 공고가 있을 때 |
| 상세 읽기 (HTML) | 규칙 | `api/scripts/collect.py` (`parse_detail`, `DETAIL_URL`, `_two_phase`) | 상세 페이지 HTML | 본문 텍스트, 이미지 주소 | 현재 실행 중 |
| 상세 읽기 (이미지) | OCR → AI | `api/scripts/image_ocr.py` (`filter_parts`), `collect.py` (`ai_read_images`) | 이미지 조각 | 글씨 있는 조각만 AI로 | 현재 꺼짐 |
| 회사 정보 확인 | 규칙 | `api/scripts/collect.py` (`saramin_company_parse`, 회사 캐시 `known_companies`) | 회사 번호 (`csn`) | 회사 상태 (`company_state`) | 현재 실행 중 |
| 직급 확인 | AI (Haiku, 옵션) | `api/scripts/collect.py` (`senior_check`), `api/scripts/title_judge.py` (`judge_senior`) | 상세 본문 (80자 이상) | 팀원도 뽑는지 여부 | 현재 꺼짐 (`--no-senior-ai`) |
| 항목 채우기 | AI (Haiku) | `api/scripts/detail_check.py` (`PROMPT`, `ai_reader`), `api/app/routers/ai.py` (`_call`), `api/seed/shared.json` (`reqTech`) | 상세 본문 텍스트 | 업무·필수·우대·요구 기술 등 | 수집 후 별도 실행 |
| 이미지 판독 | OCR 필터 + AI (Haiku) | `api/scripts/image_roles.py` (`read`, `build_prompt`), `collect.py` (`ai_read_images`), `api/scripts/test_image_read.py` (`PROMPT`, `slice_image`) | 글씨 있는 이미지 조각 (900px, 겹침 150px) | 직무별 항목, 공통 항목 | 현재 꺼짐 |
| 글씨 있는 조각 필터 | OCR (Tesseract) | `api/scripts/image_ocr.py` (`ocr_text`, `has_text`, `filter_parts`), `IMAGE_OCR_MIN_CHARS` (기본 20자) | 이미지 조각 | 글씨 있음/없음 | 이미지 판독 직전 (코드 반영, 서버 배포 필요) |
| 이미지 글자 읽기 (시험) | OCR (Tesseract) | `api/scripts/image_compare.py`, `api/scripts/ocr_lab.py` | 이미지 | 텍스트 | 시험 전용 |
| 중복 정리 | 규칙 | `api/scripts/dedupe_cross_site.py` (`norm`, `similar`, `same_posting`) | 저장된 공고 | 삭제 표시 (`deleted_at`) | 수동, 미리보기 기본 |
| 복지 분류 | 규칙 | `api/app/welfare.py` (`DEFAULT_WELFARE`, `welfare_categories`) | 복지 본문 | 대표 항목 (최대 6개) | 저장 시 적용 |
| 직무 분류 | 규칙 | `api/scripts/sync_sheet.py` (`ROLE_RULES`, `FIELD_RULES`) | 제목·본문 | 직무 분류 | 수집 시 적용 |
| 경력 파싱 | 규칙 | `api/scripts/collect.py` (`career_min`) | 경력 문구 | 최소 연차 | 수집 시 적용 |
| 제목 정리 | 규칙 | `api/app/title_clean.py` (`clean_title`, `join_role_title`) | 원문 제목 | 정리된 제목 | 수집 시 적용 |

## 3. 상세 읽기 자세히

### 3-1. 단계별 흐름

| 순서 | 무엇을 하나 | 종류 | 파일·함수 | 결과 |
|---|---|---|---|---|
| 1 | 상세 페이지 HTML 가져오기 (사람인 `view-detail?rec_idx=`, 잡코리아 `GI_Read`) | 규칙 (HTTP 요청) | `collect.py` (`DETAIL_URL`, Fetcher) | 원본 HTML. 요청 간격 3~6초 |
| 2 | 본문 영역 찾기 (`.user_content`, 없으면 전체 본문) | 규칙 (HTML 파싱) | `collect.py` (`parse_detail`) | 텍스트, 이미지 주소 목록, 접수 시작일 |
| 3 | 텍스트 길이와 이미지 여부로 분기 | 규칙 | `parse_detail` (`IMAGE_TEXT_MAX` = 150자) | 아래 3-2 참고 |
| 4 | 회사 정보 확인 (사람인만 `csn`으로 기업정보 페이지 조회, 캐시 우선) | 규칙 (HTML 파싱) | `collect.py` (`saramin_company_parse`, `known_companies`) | 회사 상태 |
| 5 | 접수 상태·마감 확인 | 규칙 | `collect.py` (`quality_reason`의 `live`) | 마감이면 저장 안 함 |
| 6 | 저장 가능 여부 판단 | 규칙 | `collect.py` (`quality_reason`) | 저장 또는 보류·거절 사유 기록 |
| 7 | (옵션) 직급 확인: 본문을 AI가 읽어 팀원도 뽑는지 확인 | AI (Haiku) | `collect.py` (`senior_check`) | 책임급만이면 제외. 본문 80자 미만이면 △로 남김 |

### 3-2. 어떤 경우에 무엇을 쓰나

| 상황 | 쓰는 것 | 결과 | 다음 단계 |
|---|---|---|---|
| 텍스트 공고 (본문 150자 이상, 또는 이미지 없음) | 규칙 (HTML 파싱) | 본문을 `원문 본문`에 저장 | 항목 채우기 (AI, 수집 후) |
| 이미지 공고 (본문 150자 미만 + 이미지 있음) | 규칙으로 이미지 주소 추출 | 이미지 주소를 `이미지 주소`에 저장, 공고는 **보류** (사유: "이미지 본문 OCR 검증 대기") | 이미지 판독 (OCR 필터 → AI) |
| 본문도 이미지도 없음 | 없음 | 저장 안 함 (사유: "상세 본문 없음") | 확인 필요 |
| 사람인 회사 번호(`csn`) 없음 | 없음 | 사람인 공고는 저장 대상에서 제외 | — |
| 잡코리아 공고 | 규칙 (HTML 파싱) | 본문 저장 | 회사 정보는 사람인 기업정보 기준이라 잡코리아는 별도 확인 필요 |
| 직급 확인 옵션 켜짐 + 본문 80자 이상 | AI (Haiku) | 팀원도 뽑는지 판정 | 책임급만이면 제외 |
| 직급 확인 옵션 켜짐 + 본문 80자 미만 | 없음 | △로 남기고 "상세 미확인" 기록 | 사람이 확인 |

### 3-3. 이미지 공고가 이 단계에서 보류되는 이유

이미지 공고는 글자가 이미지 안에 있어서 HTML만으로는 항목을 나눌 수 없습니다. 그래서 이 단계에서는 저장하지 않고, 이미지 주소만 남긴 뒤 **이미지 판독 단계에서 OCR로 글씨 있는 조각만 골라 AI에 보냅니다.**

## 4. 설정·데이터 파일

| 파일 | 내용 | 사용처 |
|---|---|---|
| `api/app/config.py` | API 키 설정, `AI_MAX_IMAGE_BYTES` (4MB) | 모든 AI 호출 |
| `api/seed/shared.json` | 요구 기술 목록 (`reqTech`, 24개) | 항목 채우기 |
| `api/app/welfare.py` (`DEFAULT_WELFARE`) | 복지 대표 항목 | 복지 분류 |
| `api/scripts/keywords.txt`, `keywords_ax_ai.txt` | 수집 검색어 | 검색·수집 |
| `api/scripts/senior_words.txt`, `exclude_words.txt` | 직급·제외 단어 | 제목 판정, 직급 확인 |
| `api/scripts/watch_companies.txt`, `watch_ax_ai.txt` | 관심 회사 목록 | 수집 |
| `api/Dockerfile` | `tesseract-ocr`, `tesseract-ocr-kor` 설치 | 서버 OCR |
| `ops/collect_daily.sh` | 일일 수집 옵션 (`--apply --details --no-senior-ai`, `IMAGE_ROLES_MAX=20`) | 자동 수집 |

## 5. Tesseract 언어 데이터

| 언어 | 파일 | 확인 상태 |
|---|---|---|
| 한국어 | `kor.traineddata` (apt `tesseract-ocr-kor`) | 서버 Dockerfile에 설치 |
| 영어 | `eng.traineddata` | 설치 여부 확인 필요 |

- 서버 경로는 Debian 기본 경로(`/usr/share/tesseract-ocr/5/tessdata/`)로 추정합니다. 확인 명령: `docker compose exec api tesseract --list-langs`
- PC 시험에서는 `tessdata_best` 또는 `tessdata_fast`를 `TESSDATA_PREFIX`로 지정해 썼습니다 (`docs/OCR_LOCAL_REVIEW.md` 참고). 서버는 apt 기본 데이터입니다. 두 데이터는 정확도와 속도가 다릅니다.

## 6. 실행 현황 (2026-12-01 기준)

### 6-1. 지금 돌고 있는 것 (`collect --details --no-senior-ai`)

| 단계 | 종류 | 무엇을 하나 | 왜 | 확인 상태 |
|---|---|---|---|---|
| 검색·목록 수집 | 규칙 (HTML 파싱) | 사람인·잡코리아 키워드 검색 결과 | 새 공고 후보 찾기 | 명령 옵션 기준 |
| 제목 판정 (신규분) | AI (Haiku) | 새 공고 제목을 ○·△·× 판정 (배치 30건) | 상세를 읽을 가치 있는 공고만 남기기 | 신규 공고가 있을 때만 |
| 상세 읽기 | 규칙 (HTML 파싱) | 판정 1·2 공고의 본문을 받아 10건씩 저장 (3-2 참고) | 업무·요건 원문 확보 | 요약 기록 기준 |
| 회사 정보 확인 | 규칙 | 사람인 기업정보 조회 (캐시 우선) | 회사 정보를 같이 저장 | 요약 기록 기준 |
| 직급 확인 | AI (Haiku, 옵션) | (꺼짐) | 직급 판정 비용·오류 감소 | 옵션 기준 |
| 이미지 판독 | OCR + AI (Haiku) | (꺼짐) | 별도로 실행하기로 함 | 명령 기준 |

- 요청 간격 3~6초, 최대 요청 4,000건. 차단이 나면 멈추도록 되어 있습니다.
- 이 실행에서 **OCR(Tesseract)과 AI(Haiku)의 이미지 판독은 쓰이지 않습니다.** 이미지 경로가 꺼져 있기 때문입니다.
- AI 호출은 **제목 판정**만 해당합니다. 신규 공고가 없으면 AI 호출도 없습니다.
- 판정 0건(1,204건)은 처리하지 않습니다.

### 6-2. 지금은 안 돌지만 나중에 돌릴 것

| 기능 | 종류 | 파일 | 언제 | 왜 |
|---|---|---|---|---|
| 항목 채우기 | AI (Haiku) | `api/scripts/detail_check.py` (`ai_reader`, `PROMPT`), `api/app/routers/ai.py` (`_call`) | 상세 읽기 완료 후, 저장된 텍스트 공고 대상 | 필수·우대·업무·복지 칸을 본문 기준으로 채우기 위해 |
| 이미지 판독 | OCR 필터 → AI (Haiku) | `api/scripts/image_ocr.py`, `api/scripts/image_roles.py` (`read`, `build_prompt`), `collect.py` (`ai_read_images`), `api/scripts/test_image_read.py` (`PROMPT`, `slice_image`) | 이미지 공고 처리 때 (정기는 `IMAGE_ROLES_MAX`, 기본 20건) | 이미지 글씨를 읽어 항목 채우기 |
| 글씨 있는 조각 필터 | OCR (Tesseract) | `api/scripts/image_ocr.py` (`ocr_text`, `has_text`, `filter_parts`), `kor.traineddata` | 이미지 판독 직전 | 사진·장식 조각을 빼서 AI 호출 비용 줄이기 |
| 중복 정리 | 규칙 | `api/scripts/dedupe_cross_site.py` | 수집과 항목 채우기 완료 후, 수동 | 같은 공고를 하나만 남기기 |
| 판정 0건 판정 | AI (Haiku) | 미구현 (`title_judge.py` 재사용 예정) | 미구현 | 판정 안 된 1,204건 처리 |

### 6-3. 자동으로 도는 것과 수동인 것

| 구분 | 내용 | 파일 | 상태 |
|---|---|---|---|
| 자동 (정기) | 매일 수집 스크립트 | `ops/collect_daily.sh` | 현재 실행이 끝난 뒤 재개 예정 |
| 자동 (타이머) | 자동 수집 타이머 | `jobboard-collect.timer` (systemd, 위치 확인 필요) | **꺼 둔 상태**여야 함 |
| 수동 | 백필 (밀린 공고 채우기) | `api/scripts/backfill_details.py` (본문), 밀린 공고 AI 처리 (`collect.py` 내부, 확인 필요) | 자동 실행하지 않기로 함 |

### 6-4. 주의

- 항목 채우기와 이미지 판독은 수집이 끝난 뒤 따로 돌립니다.
- 표의 "확인 필요" 항목은 서버 코드나 실행 인자로 한 번 더 확인해야 합니다.
