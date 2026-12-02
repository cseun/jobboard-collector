# 🖥️ 내 PC Chrome으로 회사 정보 정리하기 (예약) — 초안

> 잡플래닛·캐치·잡코리아 회사 페이지·원티드 회사 페이지를 **내 계정으로 로그인한 내 Chrome**에서 읽고, 회사별로 요약해 저장합니다.
> 상태: **초안(실제 사이트에서 검증 전)**. 첫 실행은 회사 2~3곳만 돌려 구조와 가려짐을 확인합니다.

## 원칙

- 읽기 전용입니다. 가입·결제·좋아요·댓글·지원 등 아무것도 누르지 않고, 비밀번호는 입력하지 않습니다.
- **요약 중심**으로 저장합니다. 다른 사람이 쓴 리뷰·면접 후기는 길게 옮기지 않고(문장 단위 인용 1개까지), 질문은 한 줄 요약으로 적습니다.
- 로그인·멤버십 안내가 화면을 덮거나 본문이 `???`로 가려지면 그 항목은 건너뛰고 `"가려짐"`으로 적습니다.
- 저장 위치는 **내 계정 전용**(`companyResearch`)입니다. 공용 데이터(`shared_data`)에는 넣지 않습니다.
- 연봉은 **대졸 신입 · 개발/IT**를 먼저 보고, 없으면 **연구개발·연구**, 그래도 없으면 `"해당 없음"`으로 적습니다. 다른 직무 연봉을 대신 넣지 않습니다. 국민연금 기반 평균연봉과 사용자 입력 연봉은 섞지 않고 `출처`를 따로 적습니다.

## 흐름

```
예약(내 PC, Claude 데스크톱 앱) ─→ Chrome에서 회사 페이지 읽기 ─→ ~/company_research/<회사>.json 저장
                                                          └→ (서버로 올리기) import_company_research.py --apply
```

## 예약 프롬프트 (초안)

```
채용 보드 회사 정보 정리(내 PC Chrome, 내 계정). 아래 순서대로 하고, 마지막에 회사별 결과를 표로 보고해 줘.

0) Claude in Chrome 도구를 불러오고 새 탭을 연다. 사이트마다 로그인이 안 되어 있으면 그 사이트는 건너뛰고 "로그인 필요: 사이트명"으로 보고한다. 비밀번호는 절대 입력하지 않는다.
1) 대상 회사는 아래 [회사 목록]만 쓴다. 목록에 없는 회사는 읽지 않는다. 한 번에 최대 10곳. 첫 실행은 앞의 3곳만.
2) 회사마다 아래 사이트를 순서대로 읽는다. 페이지 사이 4~6초, 회사 사이 10초 이상 쉰다. 403·429·로그인 만료가 나오면 그 자리에서 전체를 중단하고 이유를 보고한다.

   A) 잡플래닛 (https://www.jobplanet.co.kr/search?query=회사명 → 회사 번호 확인)
      - 회사 페이지: 총점, 항목별 점수(승진·복지·워라밸·문화·경영진), 산업, 사원수, 설립, 대표, 주소
      - /companies/번호/reviews/회사명: 최신 리뷰 최대 5건. 날짜·직무·재직 상태·장점·단점을 각각 한두 문장으로 요약
      - /companies/번호/salaries/회사명: 국민연금 기반 평균연봉과 입퇴사 인원. 직무별 연봉이 보이면 "개발/IT 신입 → 없으면 연구개발·연구" 순서로 찾아 적는다(출처 "국민연금" 또는 "사용자 입력"을 구분)
      - /companies/번호/interviews/회사명: 면접 통계(난이도·경로·결과)와 후기 최대 5건. 후기마다 날짜·직무·경력·면접 방식·전형 단계 순서·단계별 질문(한 줄 요약, 최대 10개)·난이도·결과·분위기 한두 문장
      - /companies/번호/benefits/회사명: 제공 복지 목록과 복지 평점
      - 이 회사의 "채용 중인 공고" 목록이 보이면 공고명과 링크만 적는다(본문은 읽지 않음)

   B) 캐치 (로그인되어 있을 때만): 기업 개요, 면접 후기 최대 5건(위 면접 항목과 같은 형식), 연봉 정보(개발/IT 신입 → 연구개발 순). 가려지면 "가려짐".

   C) 잡코리아 회사 페이지 (https://www.jobkorea.co.kr/Recruit/Co_Read/C/번호): 기업 개요(업종·사원수·설립·매출), 복지, 연봉 정보(개발/IT 신입 → 연구개발 순). 회사 번호는 잡코리아 검색에서 확인.

   D) 원티드 회사 페이지 (https://www.wanted.co.kr/company/번호): 회사 소개, 복지, 평균연봉·인원(공개된 범위). 열린 공고는 읽기만 하고 목록(공고명·링크)만 적는다. 공고 수집 자체는 별도 원티드 예약이 맡는다.

3) 읽은 내용을 회사마다 JSON으로 정리해 ~/company_research/<회사명>.json 파일로 저장한다. 형식:
   {"board_company": "보드에 있는 회사명", "checked_at_kst": "오늘 날짜", 
    "잡플래닛": {"url": "", "총점": "", "항목 점수": {}, "산업": "", "사원수": "", "평균연봉(국민연금)": "", "신입 연봉": {"직무": "개발/IT|연구개발|해당 없음", "금액": "", "출처": ""}, "복지": [], "복지 평점": "", "리뷰": [{"날짜": "", "직무": "", "재직": "", "장점": "", "단점": ""}], "면접 통계": {}, "면접": [{"날짜": "", "직무": "", "경력": "", "방식": "", "전형 단계": [], "질문": [], "난이도": "", "결과": "", "분위기": ""}], "공고": [{"제목": "", "url": ""}], "가려짐": []},
    "캐치": {…같은 형식…}, "잡코리아": {"url": "", "개요": {}, "복지": [], "신입 연봉": {}}, "원티드": {"url": "", "소개": "", "복지": [], "평균연봉": "", "공고": []}}
   읽지 못한 사이트·항목은 키를 비우지 말고 사유를 적는다(예: "로그인 필요", "가려짐", "페이지 없음").
4) 읽기 전용이다. 파일 저장 말고 다른 곳으로 데이터를 보내지 않는다.
5) 마지막에 회사별 표를 보고한다: 회사 | 잡플래닛(리뷰·면접·복지 건수) | 캐치 | 잡코리아 | 원티드 | 가려짐 | 중단 이유.

[회사 목록]
(여기에 회사명을 한 줄씩 적는다)
```

## 서버에 올리기

PC에서 저장한 JSON을 합쳐 `{"checked_at_kst": "...", "companies": [ … ]}` 한 파일로 만든 뒤 서버 컨테이너에 복사해서 가져옵니다. 처음에는 `--apply` 없이 미리 봅니다.

```bash
docker compose cp company_research.json api:/srv/files/company_research.json
docker compose exec -T api python -m scripts.import_company_research --email 내@메일 --input /srv/files/company_research.json
docker compose exec -T api python -m scripts.import_company_research --email 내@메일 --input /srv/files/company_research.json --apply
```

주의: 내 계정 개인 문서는 크기 상한(`MAX_KV_BYTES`, 기본 1,000,000바이트)이 있어서 회사 수가 많거나 면접 내용이 길면 넘을 수 있습니다. 넘으면 회사 수를 줄이거나 항목을 요약해야 합니다.

## 첫 실행 확인할 것

- 잡플래닛 회사 번호를 검색 결과에서 정확히 찾는지(동명 회사 구분)
- 리뷰·면접 본문이 가려지는지, 가려진 항목이 보고에 나오는지
- 연봉 탭에서 직무별(개발/IT 신입) 값이 실제로 보이는지
- 캐치 로그인 상태와 후기 페이지 구조
- 사이트 이용 약관을 벗어나지 않는지(대량 복제 금지, 사람이 보는 범위의 요약)

## 사람인 면접후기 (PC 예약, 연구개발·IT 직무, 최대 100건)

> 목록 페이지의 카드에 필요한 내용이 모두 있어서, 카드를 읽기만 하면 됩니다. 상세 페이지는 열지 않습니다.
> 저장은 `~/company_research/saramin_interviews.json`에 하고, 마지막 단계에서 서버 가져오기 API로 올립니다.

### 예약 프롬프트 (초안)

```
사람인 면접후기 수집(내 PC Chrome). 아래 순서대로 하고, 마지막에 결과를 표로 보고해 줘.

0) Claude in Chrome 도구를 불러오고 새 탭을 연다. https://www.saramin.co.kr/zf_user/interview-review 를 연다. 로그인 팝업이 떠도 닫고 목록을 그대로 읽는다. 비밀번호는 절대 입력하지 않는다.
1) 직무 필터에서 "연구개발" 또는 "IT"(개발·IT 계열)를 선택하고, 정렬은 최신순(orderby=registration)으로 둔다. 필터 값이 안 보이면 "필터를 찾지 못함"이라고 보고하고 중단한다.
2) 페이지를 1페이지부터 넘기며 카드(.box_review)를 읽는다. 누적 100건에 닿으면 멈춘다. 페이지 사이 4~6초 쉰다. 403·429나 로그인 화면이 전체를 덮으면 그 자리에서 중단하고 이유를 보고한다.
3) 카드마다 아래 항목을 읽는다.
   - 회사명(txt_company), 결과 배지(합격·불합격 등), 작성일(txt_date)
   - 직무·기술(info_interview 첫 항목), 시기(두 번째), 경력(세 번째)
   - 전반적 평가, 난이도, 결과(dl.result)
   - 면접 유형(목록), 면접 인원, 전형 및 진행 방식(본문)
   - 면접 질문(목록, 원문 그대로)
   - TIP 및 특이사항(본문)
   카드에 없는 항목(평점 수치, 추천·공감 수)은 "없음"이라고 적는다. 추측하지 않는다.
4) 결과를 ~/company_research/saramin_interviews.json 에 저장한다(Windows에서는 $HOME\company_research\saramin_interviews.json). 형식:
   {"source": "saramin", "filter": "직무 필터 값", "collected_at_kst": "오늘 날짜",
    "items": [{"회사": "", "결과": "", "작성일": "", "직무·기술": "", "시기": "", "경력": "",
              "전반적 평가": "", "난이도": "", "면접 유형": [], "면접 인원": "", "전형·진행": "",
              "질문": [], "TIP": "", "카드 순서": 1}]}
   - 같은 회사·작성일·질문이 겹치는 카드는 한 번만 넣는다.
   - items는 1~100건이어야 한다. 0건이면 업로드하지 않고 "수집 0건"이라고 보고한다.
5) 업로드: PowerShell에서 아래 명령을 실행한다. 토큰은 환경 변수 IMPORT_TOKEN에서만 읽고, 채팅이나 파일에 적지 않는다.
   $body = Get-Content -Raw -Encoding UTF8 "$HOME\company_research\saramin_interviews.json"
   Invoke-RestMethod -Uri "https://129.225.169.60.sslip.io/api/import/interviews" -Method Post -Headers @{ "X-Import-Token" = $env:IMPORT_TOKEN } -ContentType "application/json; charset=utf-8" -Body $body
   응답의 "새로 저장"과 "갱신" 건수를 기록한다. 401이면 토큰 오류로 보고하고 끝낸다.
6) 읽기 전용이다. 좋아요·댓글·신고·가입 등 아무것도 누르지 않는다. 업로드 주소 말고 다른 곳으로 데이터를 보내지 않는다.
7) 마지막에 보고: 읽은 페이지 수, 저장한 건수, 결과별 건수(합격·불합격·기타), 업로드 결과(새로 저장·갱신 건수), 중단 이유.
```

### 유의

- 원문 질문과 TIP은 다른 사람이 쓴 글입니다. 모의 면접 탭에서 쓰려고 **내 계정 전용**으로 두고, 공용 데이터에는 넣지 않습니다.
- 질문은 원문 그대로 저장하지만, 긴 본문은 복제하지 않도록 TIP은 한두 문장으로 줄여 저장하는 것을 권합니다.

### 남은 작업

- 업로드 통로(`/api/import/interviews`)는 완성되었습니다. 서버 토큰 설정과 PC 환경 변수 `IMPORT_TOKEN`만 맞으면 됩니다.
- 모의 면접 탭에서 이 데이터를 보여 주는 화면은 아직 없습니다.

## 업로드 (잡코리아·잡플래닛·캐치, 모두 PC 예약으로 처리)

서버 수동 복사 대신, 예약의 마지막 단계에서 토큰 API로 올립니다. 토큰은 PC 환경 변수에서만 읽습니다.

| 무엇 | 저장 파일 | 올리는 주소 | 설정 |
|---|---|---|---|
| 회사 정보 (잡플래닛·캐치·잡코리아·원티드 회사 페이지) | `~/company_research/companies.json` | `POST /api/import/company-research` | `IMPORT_TOKEN`, `BOARD_EMAIL` |
| 면접 후기 (사람인·잡플래닛·캐치·잡코리아) | 출처별 `~/company_research/<출처>_interviews.json` | `POST /api/import/interviews` | `IMPORT_TOKEN` |

### 회사 정보 파일 형식

```json
{"checked_at_kst": "오늘 날짜", "companies": [{"board_company": "보드 회사명", "잡플래닛": {}, "캐치": {}, "잡코리아": {}, "원티드": {}}]}
```

`board_company`는 필수입니다. 같은 회사를 다시 올리면 그 회사만 새 내용으로 바뀝니다.

### 업로드 명령 (PowerShell)

```powershell
# 회사 정보 (계정 이메일은 환경 변수 BOARD_EMAIL)
$body = @{ email = $env:BOARD_EMAIL } + (Get-Content -Raw -Encoding UTF8 "$HOME\company_research\companies.json" | ConvertFrom-Json -AsHashtable)
Invoke-RestMethod -Uri "https://129.225.169.60.sslip.io/api/import/company-research" -Method Post -Headers @{ "X-Import-Token" = $env:IMPORT_TOKEN } -ContentType "application/json; charset=utf-8" -Body ($body | ConvertTo-Json -Depth 20)

# 면접 후기 (출처마다 파일을 따로 올림. 파일의 "source" 값을 맞춤: saramin, jobplanet, catch, jobkorea)
$body = Get-Content -Raw -Encoding UTF8 "$HOME\company_research\jobplanet_interviews.json"
Invoke-RestMethod -Uri "https://129.225.169.60.sslip.io/api/import/interviews" -Method Post -Headers @{ "X-Import-Token" = $env:IMPORT_TOKEN } -ContentType "application/json; charset=utf-8" -Body $body
```

면접 후기는 한 번에 100건까지입니다. 100건을 넘으면 나눠서 올립니다.

### 예약 프롬프트에 넣을 단계 (요지)

- 각 사이트를 읽고, 회사 정보는 `companies.json`, 면접 후기는 출처별 JSON으로 저장한다.
- 저장이 끝나면 위 PowerShell 명령으로 올린다. 응답의 건수를 보고한다.
- 401이면 토큰 오류로 보고하고 끝낸다. 올릴 것이 없으면 "0건"이라고 보고하고 올리지 않는다.
- 토큰과 계정 이메일은 채팅이나 파일에 적지 않는다.

## 면접 후기 수집·요약 (최종, PC 예약 2개)

역할을 둘로 나눕니다. 수집은 사이트에서 후기를 모으기만 하고, 요약은 모은 파일만 읽습니다.

- 수집 프롬프트: 사람인, 잡플래닛, 캐치, 잡코리아의 후기를 상세까지 읽어 저장하고 업로드합니다.
- 요약 프롬프트: 수집 파일에서 회사별로 직군을 나눠 요약하고 업로드합니다. 사이트는 다시 읽지 않습니다.
- 직군 기준: "개발·IT", "연구개발", "연구"는 보이는 후기를 전부 저장합니다. 그 밖의 직군은 최신순 10건까지만 저장합니다.
- 상한: 질문 한 후기당 100개, 한 질문 1,000자. 업로드는 100건씩 나눕니다.

### 프롬프트 A: 후기 수집

```
면접 후기 수집(내 PC Chrome, PowerShell 5.1). 로그인은 사람이 미리 해 둔 상태만 쓴다. 요약은 하지 않는다. 마지막에 결과를 표로 보고한다.

[규칙]
- 비밀번호 입력, 로그인 시도, CAPTCHA 풀기, 가려진 내용 우회를 하지 않는다.
- 좋아요, 댓글, 신고, 가입, 지원, 결제 등 아무것도 누르지 않는다.
- 토큰은 환경 변수에서만 읽는다: EXPORT_TOKEN, IMPORT_TOKEN. 채팅, 파일, 로그에 적지 않는다.
- 원문을 길게 옮기지 않는다. TIP은 한두 문장으로 줄인다.

[0] 준비: $HOME\company_research 폴더를 만들고 state.json, run_log.txt를 읽거나 만든다. state.json에는 done_reviews(읽은 후기 키 목록)가 있다.

[1] 회사 목록: 내보내기 API에서 받는다.
  $since = (Get-Date).AddDays(-30).ToString("yyyy-MM-dd")
  $resp = Invoke-RestMethod -Uri "https://129.225.169.60.sslip.io/api/export/companies?since=$since" -Headers @{ "X-Export-Token" = $env:EXPORT_TOKEN }
- "회사"의 회사명을 쓴다. 한 번에 최대 10곳.
- 401은 토큰 오류, 404는 내보내기 꺼짐으로 보고하고 끝낸다.

[2] 사이트별로 후기 목록과 상세를 읽는다 (로그인된 사이트만)
- 사람인: 회사명으로 면접후기 검색 → 후기 목록 → 후기마다 상세 페이지.
- 잡플래닛: 회사 페이지 → 면접 탭 → 후기마다 상세.
- 캐치: 회사 면접 후기 → 후기마다 상세.
- 잡코리아: 회사 페이지 → 면접 정보가 있으면 후기마다 상세. 없으면 "면접 정보 없음".
- 회사마다 그 사이트에 보이는 후기를 전부 읽는다. 목록은 최신순으로 넘긴다.
- 이미 done_reviews에 있는 후기는 건너뛴다.
- 로그인 화면, 블러, CAPTCHA가 보이면 그 사이트를 건너뛰고 사유를 적는다.
- 페이지나 상세 사이 4~6초, 회사 사이 10초 이상 쉰다. 403, 429면 그 사이트를 중단한다.

[3] 후기마다 아래 항목을 채운다.
  회사, 사이트, 결과(합격·불합격·모름), 작성일, 직군, 직무·기술, 시기, 경력, 전반적 평가, 난이도, 면접 유형, 면접 인원, 전형 단계 순서, 질문(전부), TIP(1~2문장), 후기 주소(https).
  직군은 개발·IT 계열이면 "개발·IT", 연구개발이면 "연구개발", 연구면 "연구", 그 밖이면 실제 직군명(예: 기구설계, 영업)으로 쓴다.
  상세에 없는 항목은 "없음"이라고 적는다. 추측하지 않는다.
- 직군 기준:
  · "개발·IT", "연구개발", "연구"는 보이는 후기를 전부 저장한다. 상한 없음.
  · 그 밖의 직군은 작성일 최신순으로 최대 10건까지만 저장한다. 10건이 차면 그 회사의 나머지 목록은 읽지 않는다.
- 상세는 저장할 후기에 대해서만 연다.

[4] 저장: 사이트별 파일에 누적한다.
  $HOME\company_research\jobplanet_interviews.json, catch_interviews.json, jobkorea_interviews.json, saramin_interviews.json
  형식: {"source": "출처", "collected_at_kst": "오늘", "items": [후기 객체들]}
  읽은 후기 키(회사|작성일|직무·기술|질문 앞 3개)를 done_reviews에 넣고 state.json을 저장한다.

[5] 업로드 (PowerShell 5.1, 파일마다)
  $bytes = [System.IO.File]::ReadAllBytes("$HOME\company_research\<파일명>")
  Invoke-RestMethod -Uri "https://129.225.169.60.sslip.io/api/import/interviews" -Method Post -Headers @{ "X-Import-Token" = $env:IMPORT_TOKEN } -ContentType "application/json; charset=utf-8" -Body $bytes
- 파일의 items가 100건을 넘으면 100건씩 나눠서 여러 번 보낸다.
- 실패는 상태 코드와 함께 적는다.

[6] 안전 종료: 내가 연 탭만 닫는다. 실행 종료 시각을 run_log.txt에 적는다.

[7] 보고 (표)
- 맨 위에 실패 사항.
- 회사 | 사람인 | 잡플래닛 | 캐치 | 잡코리아 | 직군별 건수 | 가려짐
- 건너뛴 사이트와 사유, 업로드 결과.
```

### 프롬프트 B: 회사별 요약

```
면접 후기 요약(PC, PowerShell 5.1). 사이트를 새로 읽지 않는다. 수집 단계에서 저장한 파일($HOME\company_research\*_interviews.json)만 읽는다. 마지막에 결과를 표로 보고한다.

[규칙]
- 요약은 내 말로 쓴다. 후기 원문을 그대로 옮기지 않는다. 인용은 한 문장까지.
- 개인 정보(이름, 연락처, 계정 정보)는 적지 않는다.
- 토큰은 환경 변수에서만 읽는다: IMPORT_TOKEN. 값을 적지 않는다.
- 후기에 없는 내용은 쓰지 않는다. 숫자(후기 수, 합격 수)는 세서 쓴다.

[1] 후기 모으기: 네 파일의 items를 모두 합친다. 회사명은 공백과 (주), 주식회사를 뺀 값으로 같은 회사끼리 묶는다.

[2] 직군별로 나눈다: 직군이 "개발·IT", "연구개발", "연구"인 후기를 먼저 묶는다. 그 밖의 직군은 직군명별로 따로 묶는다(예: 기구설계, 영업). 각 묶음에 후기가 최소 1건 이상 있어야 요약을 만든다.

[3] 묶음마다 요약을 쓴다.
- 후기 수: 묶음의 건수. 합격 수: 결과가 "합격"인 건수.
- 전형 흐름: 여러 후기에 공통으로 나온 단계 순서를 " · "로 잇는다. 한 후기에만 나온 단계는 뺀다.
- 나온 질문: 비슷한 질문 유형을 최대 6개, 한 줄씩. 한 후기에만 나온 질문은 뺀다.
- 준비 포인트: 후기들의 TIP을 바탕으로 2~3문장.
- 요약: 이 직군 면접의 특징을 2~3문장으로. 난이도와 결과 경향을 포함한다.
- 직군이 개발·IT, 연구개발, 연구가 아니면 role 앞에 직군명을 붙인다. 예: "기타 · 기구설계".

[4] 업로드 (회사마다, 묶음마다 한 행)
  행 형식: {"src": "사이트들 (예: 사람인·잡플래닛)", "url": "https://사이트 검색주소?company=회사명&group=직군&d=오늘날짜", "role": "직군(연도)", "flow": "전형 흐름", "qs": "나온 질문", "tips": "준비 포인트 + 요약", "n": 후기 수}
  $body = @{ company = "회사명"; rows = @( <행들> ) }
  $bytes = [System.Text.Encoding]::UTF8.GetBytes(($body | ConvertTo-Json -Depth 10))
  Invoke-RestMethod -Uri "https://129.225.169.60.sslip.io/api/import/review-summary" -Method Post -Headers @{ "X-Import-Token" = $env:IMPORT_TOKEN } -ContentType "application/json; charset=utf-8" -Body $bytes
- url은 https로 시작해야 하고, 날짜를 넣어 매일 다르게 한다.
- 401은 토큰 오류, 400은 형식 오류, 그 밖의 오류는 상태 코드와 함께 적는다.

[5] 보고 (표)
- 회사 | 직군 | 후기 수 | 합격 수 | 업로드 결과
- 요약이 없는 회사와 이유
```
