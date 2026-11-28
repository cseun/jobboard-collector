# PC에서 기존 공고 보강과 서버 자동 수집 5건 검증

## 실행 범위

| 단계 | 이 PC에서 하는 일 | AI API |
| --- | --- | --- |
| 기존 공고 접수 상태 | 사람인·잡코리아 원문 재확인, 마감 제외 | 사용 안 함 |
| 저장된 회사 정보 연결 | 동일 `csn`의 회사 캐시를 빈 공고 칸에 연결 | 사용 안 함 |
| 잡코리아 본문 재시험 | Next.js 페이지가 가리키는 별도 채용 HTML을 읽음 | 사용 안 함 |
| 기존 공고 원문 재조회 | 사이트별로 소량 검증 후 확대, 원문·이미지 주소·시각·실패 이유 보존 | 사용 안 함 |
| 항목 분리 | 본문 제목을 기준으로 업무·필수·우대·복지·전형 구분. 기존 값 유지 | 사용 안 함 |
| 회사 식별 | 회사명·위치 등으로 사람인 회사 번호 후보 검색, 모호하면 보류 | 사용 안 함 |
| 새 공고 후보 확인 | PC에서 중복·이미지·채용 외 모집을 구분하고 원문을 저장 | 사용 안 함 |
| 새 공고 5건 자동 수집 시험 | 서버의 실제 자동 수집기를 5건만 대상으로 실행하고 API 호출·저장 결과를 검증 | 경량 모델, 총 호출 수를 별도로 확인 |

2026-11-29에 PC에서 Haiku로 텍스트 5건을 한 차례 잘못 시험했다. 이 호출은 서버 자동 수집기 시험을 대체하지 않는다. 추가 PC AI 호출은 하지 않는다. 원문에 없는 값을 채우거나 운영 DB를 자동 변경하지 않는다. 이미지 공고의 전량 OCR과 사용자 정답 비교는 별도 실험이다.

## 운영 DB를 PC로 가져오기

Oracle Cloud Shell은 서버 자체가 아니다. 현재 Cloud Shell 터미널에 `ubuntu@job-collector:~$`가 보이면 이미 서버 SSH에 들어온 상태이므로 아래의 SSH 연결 단계는 건너뛴다. 접속이 끊긴 경우에만 Cloud Shell의 Network 메뉴에서 인스턴스와 같은 VCN·서브넷의 private network를 활성화하고, Cloud Shell 메뉴 Upload로 SSH 키를 올린다. 인스턴스 상세 화면에서 **사설 IP**를 확인한다. 사설망 TCP 22가 보안 규칙에 허용돼 있어야 한다. [Oracle 접속 안내](https://docs.oracle.com/en/learn/access-oci-linux-instance/)

Cloud Shell에서:

```bash
chmod 600 ~/ssh-key-2026-11-20.key
ssh -i ~/ssh-key-2026-11-20.key ubuntu@<서버_사설_IP>
```

`ubuntu@job-collector` 프롬프트가 나오면 서버에서:

```bash
cd ~/jobboard
set -o pipefail
sudo docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -t public.jobs -t public.shared_data' | gzip -c > ~/jobboard_latest.sql.gz
gzip -t ~/jobboard_latest.sql.gz
ls -lh ~/jobboard_latest.sql.gz
exit
```

Cloud Shell로 돌아와서:

```bash
scp -i ~/ssh-key-2026-11-20.key ubuntu@<서버_사설_IP>:~/jobboard_latest.sql.gz ~/jobboard_latest.sql.gz
```

Cloud Shell 왼쪽 위 메뉴 **Download**에서 `jobboard_latest.sql.gz`를 PC로 내려받는다. Cloud Shell 다운로드는 홈 디렉터리의 파일을 받는다. 이 백업에는 공고와 공용 회사 정보만 들어가며 계정·지원 이력·API 키 테이블은 제외된다. [Oracle 파일 전송 안내](https://docs.oracle.com/en-us/iaas/Content/API/Concepts/devcloudshellgettingstarted.htm)

## 로컬 복원과 단계별 실행

아래 명령은 **PC PowerShell**에서 프로젝트 루트 `S:\Sangong\portfolio\work\jobboard` 기준이다. 운영 DB가 아니라 새 로컬 SQLite만 바꾼다. `pg_dump`에서 `jobs`와 `shared_data`만 가져오므로 계정·지원 이력·API 키는 로컬 DB에 복사하지 않는다.

```powershell
cd S:\Sangong\portfolio\work\jobboard
$env:PYTHONPATH = 'api'
$py = '.\work\test_venv\Scripts\python.exe'
& $py -m scripts.import_local_snapshot --sql 'C:\Users\User\Downloads\jobboard_latest.sql.gz' --db 'work\local_lab.sqlite'
$env:DATABASE_URL = 'sqlite:///S:/Sangong/portfolio/work/jobboard/work/local_lab.sqlite'
& $py -m scripts.requirements_audit --active-only
& $py -m scripts.refresh_status --apply --max 150 --source saramin,jobkorea
& $py -m scripts.enrich_companies --cached-only --apply
& $py -m scripts.backfill_details --source jobkorea --retry-failed --max 5 --apply
& $py -m scripts.fill_gaps --rules-only --fields 필수,우대 --max 5 --apply
```

`refresh_status`의 `--max 150`은 한 번에 확인할 최대 공고 수다. 전체를 확인하려면 결과를 검토하며 여러 회차 실행한다. 잡코리아 5건에서 본문 읽기·항목 구분·마감 판정을 확인한 뒤 `backfill_details --max`를 늘린다. 회사 번호가 없는 공고는 회사 검색 결과가 정확히 일치할 때만 `enrich_companies`의 `--find-max` 경로로 연결한다. 이미 입력한 공고 필드는 빈칸일 때만 채운다.

## 검증한 변경분을 운영 DB에 반영

로컬 DB 전체를 서버 DB에 복원하지 않는다. 원본 백업과 비교해 달라진 공고 필드만 JSON으로 내보낸다. `local_patch apply`는 서버의 현재 값이 백업 값과 같을 때만 바꾸며, 달라졌으면 충돌로 보고 건너뛴다. 서버에는 먼저 현재 DB의 새 백업을 남긴다. `--commit` 없는 실행은 미리보기다.

```powershell
& $py -m scripts.local_patch export --sql 'C:\Users\User\Downloads\jobboard_latest.sql.gz' --out 'work\local_patch.json'
```

`api/scripts/local_patch.py`와 `work/local_patch.json`을 서버의 `~/jobboard/api/scripts/`, `~/`에 각각 전송한 뒤 서버에서:

```bash
cd ~/jobboard
sudo docker compose cp api/scripts/local_patch.py api:/srv/scripts/local_patch.py
sudo docker compose cp /home/ubuntu/local_patch.json api:/tmp/local_patch.json
sudo docker compose exec -T api python -m scripts.local_patch apply --patch /tmp/local_patch.json
sudo docker compose exec -T api python -m scripts.local_patch apply --patch /tmp/local_patch.json --commit
```

충돌 목록을 확인한 뒤에만 `--commit`을 실행한다. 패치는 공고 `jobs`와 공용 `shared_data`의 변경분만 포함하며 사용자 계정·지원 이력·API 키는 포함하지 않는다. `shared_data`는 최상위 항목마다 충돌을 검사한다. 원문 확보나 항목 분리가 실패한 공고는 성공으로 간주하지 않는다.

### 새 공고 후보 5건

```powershell
& $py -m scripts.local_sample collect --out work\local_sample.json --limit 5
```

이 명령은 사이트 HTML만 읽는다. 최신 DB 사본의 `source_key`와 대조해 중복은 제외한다. 이 로컬 JSON은 서버 자동 수집기 시험 결과가 아니다. 서버 시험에서는 수집 대상 수와 **제목 판정·직급 확인·이미지 판독 등 모든 API 경로의 호출 수**를 별도로 제한하고 기록해야 한다. `--ai-images 5`만으로 총 호출 5건이나 새 공고 저장 5건을 보장하지 않는다.

### 서버 자동 수집 5건 시험

새 코드 배포 후, 아래 명령에서 먼저 `--apply`를 빼고 미리보기 결과를 확인한다. `--max-new 5`는 상세·AI·저장 대상 후보를 최대 5건으로 제한한다. 조건 검증에서 빠지면 실제 저장은 5건보다 적을 수 있다. 제목·직급·이미지 AI와 과거 이미지 대기열은 이 시험에서 제외된다. AI 키는 보드에 저장된 서버 계정 키를 사용한다.

```bash
cd ~/jobboard
sudo docker compose exec -T api python -m scripts.collect --source saramin,jobkorea --keywords '로봇 소프트웨어,ROS2' --max-pages 1 --max-requests 40 --max-new 5 --only-keys 'saramin:55687374,jobkorea:50432017,jobkorea:50421052,jobkorea:50336061,jobkorea:50435672' --ai-text 5 --ai-images 0 --no-judge --no-senior-ai --no-watch --apply
sudo docker compose exec -T api python -m scripts.collect --report 1
```

이 기능은 코드와 모의 AI 테스트까지만 검증됐다. 텍스트 AI는 업무·필수·우대 등의 원문 구절을 분리하며, 모델 응답이 불완전하면 규칙 결과만 사용하거나 품질 검증에서 제외한다. 여러 직무의 자동 분리는 아직 별도 검증이 필요하다.

## 검수 기준

1. 마감·무관 공고는 보강 대상에서 제외됐는지 확인한다.
2. 회사 `csn`이 같고 회사 캐시가 있는 공고만 회사 정보를 연결한다.
3. 원문·이미지 주소·수집 시각·실패 이유를 확인한다.
4. 업무·필수·우대 등의 각 값이 해당 직무의 원문 구역에 있는지 확인한다.
5. 고성엔지니어링 기준 공고와 동일한 항목별 채움률, 원문 일치율을 계산한 뒤 수집 경로별로 비교한다.
6. 이미지 원문의 OCR은 저장한 원본과 사용자가 작성한 정답을 비교한 후 별도로 채택한다.

기존에 제시된 1,436·151·62·3·1,366·1,006건은 과거 집계다. 최신 DB를 가져온 뒤 다시 계산해야 한다.
