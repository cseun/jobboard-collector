# 11월 29일 로컬 보강 결과 운영 반영

현재 이 PC에서는 Oracle 서버의 SSH 22번 포트가 시간 초과된다. `work/saramin_background_status.json`의 `state`가 `complete`, `site_blocked` 또는 `round_limit`로 바뀐 뒤 Cloud Shell에서 아래 파일 2개를 **Cloud Shell 홈 디렉터리**로 업로드한다. `running` 중에는 데이터 ZIP이 아직 최종본이 아니다. 이 문서는 실행 절차이며, 운영 DB 반영 완료 기록이 아니다.

- `work/jobboard_update_2026-11-29.zip`: 수집·검수·패치 코드와 보드 화면
- `work/server_data_update_2026-11-29.zip`: 공고 변경분과 계정별 회사 조사 자료. 이 파일에는 공고 원문이 들어 있으므로 공개 GitHub에 올리지 않는다.

## 1. Cloud Shell → 서버

```bash
scp -i ~/ssh-key-2026-11-20.key ~/jobboard_update_2026-11-29.zip ~/server_data_update_2026-11-29.zip ubuntu@129.225.169.60:/home/ubuntu/
ssh -i ~/ssh-key-2026-11-20.key ubuntu@129.225.169.60
```

## 2. 서버 백업·코드 배포

```bash
cd ~/jobboard
set -o pipefail
sudo docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip -c > ~/backup_before_local_patch_2026-11-29.sql.gz
gzip -t ~/backup_before_local_patch_2026-11-29.sql.gz
unzip -o ~/jobboard_update_2026-11-29.zip -d ~/jobboard
unzip -o ~/server_data_update_2026-11-29.zip -d ~
sudo docker compose up -d --build api
sudo docker compose cp ~/local_patch.json api:/srv/files/local_patch.json
```

## 3. 충돌 검사 후 패치 적용

```bash
cd ~/jobboard
sudo docker compose exec -T api python -m scripts.local_patch apply --patch /srv/files/local_patch.json
```

출력의 `conflict_count`가 **0**이면 다음 명령을 실행한다. 운영 DB가 11월 28일 백업 이후 바뀌었으면 충돌이 날 수 있다. 충돌이 하나라도 있으면 `--commit` 실행도 전체 롤백되므로, 먼저 충돌 필드와 최신 운영 값을 대조한다.

```bash
sudo docker compose exec -T api python -m scripts.local_patch apply --patch /srv/files/local_patch.json --commit
sudo docker compose exec -T api python -m scripts.local_patch apply --patch /srv/files/local_patch.json
```

마지막 명령에서 `conflict_count: 0`, `jobs_changed: 0`, `shared_changed: 0`이면 적용된 것이다. 회사 조사 자료는 계정별 개인 자료이므로 별도 가져오기 전까지 보드에 표시되지 않는다. 사용자 계정 이메일을 확인한 뒤 아래처럼 가져온다.

```bash
sudo docker compose cp ~/company_research_2026-11-29.json api:/srv/files/company_research_2026-11-29.json
sudo docker compose exec -T api python -m scripts.import_company_research --email '보드 계정 이메일' --input /srv/files/company_research_2026-11-29.json
sudo docker compose exec -T api python -m scripts.import_company_research --email '보드 계정 이메일' --input /srv/files/company_research_2026-11-29.json --apply
```

패치에는 11월 28일 사본 대비 공고 920건·공용 자료 5개 키의 변경이 있다. 사람인 재조회는 아직 전체 완료가 아니며, 11월 29일 로컬 DB 기준 활성 공고 1,470건 중 상세 재조회 미시도 1,132건, 필수 공란 765건이 남는다. 운영 DB의 실제 건수는 적용 후 다시 집계해야 한다.
