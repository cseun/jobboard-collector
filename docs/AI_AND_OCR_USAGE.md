# AI·OCR 사용 목록

> 모든 기능을 **종류**(AI 모델 / OCR 엔진 / 규칙)와 **사용 파일**로 적었습니다. OCR도 머신러닝 기반이므로 AI 범주에 포함합니다. 외부 API 호출 여부를 따로 표시했습니다.
> 실행 상태는 2026-12-01 기준 설계 문서와 대화 기록에 따른 것이며, 서버에서 다시 확인해야 합니다.

## 1. 종류별 정리

| 종류 | 엔진·모델 | 외부 API 호출 | 비고 |
|---|---|---|---|
| 언어 모델 (Claude) | `claude-haiku-5-5` | 예 (Anthropic API) | 제목 판정, 항목 채우기, 이미지 판독 |
| OCR (신경망) | Tesseract 5 (LSTM), `kor+eng` | 아니오 (서버 로컬) | 글씨 있는 조각 필터, 이미지 글자 읽기 |
| OCR 후보 (미설치) | RapidOCR, PaddleOCR | 아니오 | 시험 계획만 있음 |
| 규칙 | 정규식, 키워드, 유사도 | 아니오 | 제목 정리, 중복 정리, 복지 키워드, 경력 파싱 |

## 2. 기능별 사용 파일

| 기능 | 종류 | 주요 파일 | 입력 | 출력 | 실행 상태 |
|---|---|---|---|---|---|
| 제목 판정 | Claude Haiku | `api/scripts/title_judge.py` (`JUDGE_MODEL`, `PROFILE` 프롬프트), `api/scripts/collect.py` (`apply_judge`) | 공고 제목 (배치 30건) | ○·△·× 판정, `judge_state` | 신규 공고가 있을 때 실행 |
| 상세 읽기 | 규칙 (HTML 파싱) | `api/scripts/collect.py` (`parse_detail`), `api/scripts/detail_probe.py` | 상세 페이지 HTML | 본문, 이미지 주소, 회사 번호 | 현재 실행 중 |
| 회사 정보 확인 | 규칙 | `api/scripts/collect.py`, 회사 캐시 | 회사 번호 (csn) | 회사 상태 (`company_state`) | 현재 실행 중 |
| 직급 확인 | Claude Haiku (옵션) | `api/scripts/compare_senior_prompts.py`, `collect.py` (`--no-senior-ai`로 끔) | 본문 | 대상 직무 여부, 신입·팀원 여부 | 현재 꺼짐 |
| 항목 채우기 | Claude Haiku | `api/scripts/detail_check.py` (`PROMPT`, `ai_reader`, `REQ_TECH` from `api/seed/shared.json`), `api/app/routers/ai.py` (`_call`) | 상세 본문 텍스트 | 업무·필수·우대·요구 기술 등 | 수집 후 별도 실행 |
| 이미지 판독 | Claude Haiku + Tesseract | `api/scripts/image_roles.py` (`build_prompt`, `read`), `api/scripts/collect.py` (`ai_read_images`), `api/scripts/test_image_read.py` (`PROMPT`, `slice_image`) | 이미지 조각 (900px, 겹침 150px) | 직무별 항목, 공통 항목 | 현재 꺼짐, 수동 또는 일일 20건 |
| 글씨 있는 조각 필터 | Tesseract OCR | `api/scripts/image_ocr.py` (`ocr_text`, `has_text`, `filter_parts`), `IMAGE_OCR_MIN_CHARS` (기본 20자) | 이미지 조각 | 글씨 있음/없음 | 이미지 판독 직전 (상세 수집 경로에 적용 코드 추가됨) |
| 이미지 글자 읽기 (비교 시험) | Tesseract OCR | `api/scripts/image_compare.py`, `api/scripts/ocr_lab.py` | 이미지 | 텍스트 | 시험 전용 |
| 중복 정리 | 규칙 | `api/scripts/dedupe_cross_site.py` (`norm`, `similar`, `same_posting`) | 저장된 공고 | 삭제 표시 (`deleted_at`) | 수동, 미리보기 기본 |
| 복지 분류 | 규칙 (키워드 LIKE) | `api/app/welfare.py` (`DEFAULT_WELFARE`, `welfare_categories`) | 복지 본문 | 복지 대표 항목 (최대 6개) | 항목 저장 시 적용 |
| 직무 분류 | 규칙 | `api/scripts/sync_sheet.py` (`ROLE_RULES`, `FIELD_RULES`) | 공고 제목·본문 | 직무 분류 | 수집 시 적용 |
| 경력 파싱 | 규칙 | `api/scripts/collect.py` (`career_min`) | 경력 문구 | 최소 연차 | 수집 시 적용 |
| 제목 정리 | 규칙 | `api/app/title_clean.py` (`clean_title`, `join_role_title`) | 원문 제목 | 정리된 제목 | 수집 시 적용 |

## 3. 설정·데이터 파일

| 파일 | 내용 | 사용처 |
|---|---|---|
| `api/app/config.py` | API 키 설정, `AI_MAX_IMAGE_BYTES` (4MB) | 모든 Claude 호출 |
| `api/seed/shared.json` | 요구 기술 목록 (`reqTech`, 24개) | 항목 채우기 |
| `api/app/welfare.py` (`DEFAULT_WELFARE`) | 복지 대표 항목 목록 | 복지 분류 |
| `api/scripts/keywords.txt`, `keywords_ax_ai.txt` | 수집 검색어 | 검색·수집 |
| `api/scripts/senior_words.txt`, `exclude_words.txt` | 직급·제외 단어 | 제목 판정, 직급 확인 |
| `api/scripts/watch_companies.txt`, `watch_ax_ai.txt` | 관심 회사 목록 | 수집 |
| `api/Dockerfile` | `tesseract-ocr`, `tesseract-ocr-kor` 설치 | 서버 Tesseract |
| `ops/collect_daily.sh` | 일일 수집 옵션 (`--apply --details --no-senior-ai`, `IMAGE_ROLES_MAX=20`) | 자동 수집 |

## 4. Tesseract 언어 데이터

| 언어 | 파일 | 확인 상태 |
|---|---|---|
| 한국어 | `kor.traineddata` (apt `tesseract-ocr-kor`) | 서버 Dockerfile에 설치 |
| 영어 | `eng.traineddata` | 설치 여부 확인 필요 (기본 패키지 포함 여부 미확인) |

- 서버 경로는 Debian 기본 경로(`/usr/share/tesseract-ocr/5/tessdata/`)로 추정합니다. 확인 명령: `docker compose exec api tesseract --list-langs`
- PC 시험에서는 `tessdata_best` 또는 `tessdata_fast`를 `TESSDATA_PREFIX`로 지정해 썼습니다 (`docs/OCR_LOCAL_REVIEW.md` 참고). 서버는 apt 기본 데이터입니다. 두 데이터는 정확도와 속도가 다릅니다.

## 5. 확인이 필요한 것

- 서버 Tesseract 버전과 `eng.traineddata` 설치 여부
- 이미지 판독 경로에서 조각 필터가 상세 수집에 실제로 적용되는지 (코드는 반영됨, 서버 배포 필요)
- 항목 채우기 실행 시점 (수집 후 별도)

## 6. 실행 현황 (2026-12-01 기준, 보완본)

### 6-1. 지금 돌고 있는 것 (`collect --details --no-senior-ai`)

| 단계 | 종류 | 무엇을 하나 | 사용 파일·함수 | 왜 | 확인 상태 |
|---|---|---|---|---|---|
| 검색·목록 수집 | 규칙 (HTML 파싱) | 사람인·잡코리아 키워드 검색 결과를 가져옴 | `api/scripts/collect.py` (`crawl`), `api/scripts/keywords.txt` | 새 공고 후보를 찾기 위해 | 명령 옵션 기준 |
| 제목 판정 (신규분) | Claude Haiku (외부 API) | 새 공고 제목을 ○·△·× 판정 (배치 30건) | `api/scripts/title_judge.py` (`judge`, `PROFILE`), `collect.py` (`apply_judge`), `senior_words.txt`, `exclude_words.txt` | 상세를 읽을 가치가 있는 공고만 남기려고 | 신규 공고가 있을 때만 |
| 상세 읽기 | 규칙 (HTML 파싱) | 판정 1·2 공고의 HTML 본문을 받아 10건씩 저장 | `collect.py` (`parse_detail`, `_two_phase`) | 업무·요건·회사 정보 원문 확보 | 요약 기록 기준 |
| 회사 정보 확인 | 규칙 (HTML 파싱) | 사람인 기업정보에서 회사 상태 확인 (회사 번호 `csn`) | `collect.py`, 회사 캐시 | 회사 정보를 같이 저장 | 요약 기록 기준 |
| 직급 확인 AI | Claude Haiku (옵션) | (꺼짐) | `collect.py` `--no-senior-ai`, `api/scripts/compare_senior_prompts.py` (추정) | 직급 판정 비용·오류 감소 | 옵션 이름 기준 추정 |
| 이미지 공고 판독 | Claude Haiku + Tesseract (꺼짐) | (꺼짐) | `collect.py` (`ai_read_images`), `image_roles.py` | 이미지 판독은 별도로 실행하기로 함 | 명령 기준 |

- 요청 간격은 3~6초, 최대 요청 4,000건입니다. 차단이 나면 멈추도록 되어 있습니다.
- 이 실행에서 **Tesseract는 사용되지 않습니다.** 이미지 경로가 꺼져 있기 때문입니다.
- 이 실행은 판정 1·2 공고의 상세를 읽는 단계입니다. 판정 0건(1,204건)은 처리하지 않습니다.

### 6-2. 지금은 안 돌지만 나중에 돌릴 것

| 기능 | 종류 | 파일 | 언제 | 왜 |
|---|---|---|---|---|
| 항목 채우기 | Claude Haiku | `api/scripts/detail_check.py` (`ai_reader`, `PROMPT`), `api/app/routers/ai.py` (`_call`), `api/seed/shared.json` (`reqTech`) | 상세 읽기 완료 후, 저장된 공고 대상 | 필수·우대·업무·복지 같은 칸을 본문 기준으로 채우기 위해 |
| 이미지 공고 판독 | Claude Haiku | `api/scripts/image_roles.py` (`read`, `build_prompt`), `collect.py` (`ai_read_images`), `api/scripts/test_image_read.py` (`PROMPT`, `slice_image`) | 이미지 공고 처리 때 (정기는 `ops/collect_daily.sh`의 `IMAGE_ROLES_MAX`, 기본 20건) | 이미지 안 글을 읽어 항목 채우기 |
| 글씨 있는 조각 필터 | Tesseract OCR (로컬, 신경망) | `api/scripts/image_ocr.py` (`ocr_text`, `has_text`, `filter_parts`), 언어 데이터 `kor.traineddata` | 이미지 판독 직전 | 사진·장식 조각을 빼서 Claude 호출 비용을 줄이기 위해 |
| 중복 정리 | 규칙 | `api/scripts/dedupe_cross_site.py` (`norm`, `similar`, `same_posting`) | 수집과 항목 채우기가 끝난 뒤, 수동 | 같은 공고를 하나만 남기기 위해 |
| 판정 0건 판정 | Claude Haiku | 미구현 (`title_judge.py` 재사용 예정) | 아직 미구현 | 판정 안 된 1,204건을 처리하기 위해 |

### 6-3. 자동으로 도는 것과 수동인 것

| 구분 | 내용 | 파일 | 상태 |
|---|---|---|---|
| 자동 (정기) | 매일 수집 스크립트 | `ops/collect_daily.sh` | 현재 실행이 끝난 뒤 재개 예정 |
| 자동 (타이머) | 자동 수집 타이머 | `jobboard-collect.timer` (systemd, 위치 확인 필요) | **꺼 둔 상태**여야 함 |
| 수동 | 백필 (밀린 공고 채우기) | `api/scripts/backfill_details.py` (본문), 밀린 공고 AI 처리 함수 (`collect.py` 내부, 확인 필요) | 자동 실행하지 않기로 함 |

### 6-4. 주의

- 지금 AI 호출은 **제목 판정**이 전부입니다. 신규 공고가 없으면 AI 호출도 없습니다.
- 판정 0건(1,204건)은 아직 판정이 안 된 상태입니다. 이 실행이 그 건을 처리하지는 않습니다.
- 항목 채우기와 이미지 판독은 수집이 끝난 뒤 따로 돌립니다.
- 표의 "추정" 또는 "확인 필요" 항목은 서버 코드나 실행 인자로 한 번 더 확인해야 합니다.
