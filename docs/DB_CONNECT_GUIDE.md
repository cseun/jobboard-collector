# DB 접속 가이드 (DataGrip과 SSH 터널)

> 대상: 채용 보드 운영 DB(Postgres, Docker 컨테이너)를 PC의 DataGrip으로 보고 싶을 때.
> 비밀번호, 키 파일 내용은 이 문서에 적지 않습니다. 필요한 값은 서버 `.env`와 본인 PC의 키 파일에서 확인합니다.

## 1. 왜 이렇게 접속하나

- 운영 DB는 인터넷에 공개하지 않습니다. 서버의 Docker 설정에 DB 포트(`ports`)를 열지 않았습니다.
- 그래서 DataGrip이 DB에 직접 붙을 수 없습니다.
- 대신 **SSH 터널**을 씁니다. 서버에 SSH로 들어가는 길을 빌려서, PC의 특정 포트를 서버 안의 DB로 이어 주는 방식입니다.

## 2. 연결 그림

```mermaid
flowchart LR
  A[DataGrip<br/>PC] -->|localhost:5433| B[SSH 터널<br/>PC → 서버]
  B -->|172.18.0.2:5432| C[(Postgres 컨테이너<br/>서버 Docker 네트워크)]
```

- DataGrip은 PC의 `localhost:5433`에 접속합니다.
- SSH 터널이 그 요청을 서버로 전달합니다.
- 서버는 Docker 네트워크 안의 DB 컨테이너(`172.18.0.2:5432`)로 넘깁니다.

## 3. 용어 정리

| 용어 | 뜻 |
|---|---|
| 포트 | 같은 컴퓨터 안에서 프로그램을 구분하는 번호. Postgres 기본은 5432 |
| localhost | 내 PC 자신 |
| SSH | 원격 서버에 안전하게 접속하는 방법 |
| 포트 포워딩(`-L`) | 내 PC의 포트 요청을 서버 안의 주소로 넘겨 주는 설정 |
| 터널 | 포트 포워딩으로 만든 전달 통로 |
| Docker 컨테이너 주소 | 서버 안에서 컨테이너끼리 쓰는 내부 주소 (예: 172.18.0.2). 재시작하면 바뀔 수 있음 |
| Tailscale | 서버와 PC를 가상 사설망으로 잇는 도구. 100.x.x.x 주소를 씀 |

## 4. 명령으로 터널 열기 (PowerShell)

```powershell
ssh -i "$env:USERPROFILE\.ssh\jobboard.key" -N -L 5433:<DB_컨테이너_IP>:5432 ubuntu@<서버_주소>
```

- `-i`: 키 파일 지정
- `-N`: 명령을 실행하지 않고 연결만 유지 (출력이 없는 것이 정상)
- `-L 5433:IP:5432`: PC의 5433을 서버의 IP:5432로 연결

터널이 열렸는지 확인:

```powershell
Test-NetConnection localhost -Port 5433
```

`TcpTestSucceeded : True`면 성공입니다.

DB 컨테이너 IP 확인 (서버에서):

```bash
sudo docker inspect jobboard-db-1 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
```

## 5. DataGrip 설정

| 항목 | 값 |
|---|---|
| 드라이버 | PostgreSQL |
| 호스트 | `localhost` (터널이 PC에서 여는 포트이므로) |
| 포트 | `5433` |
| 데이터베이스 | 서버 `.env`의 `POSTGRES_DB` |
| 사용자 | 서버 `.env`의 `POSTGRES_USER` |
| 비밀번호 | 서버 `.env`의 `POSTGRES_PASSWORD` |

서버 `.env` 값은 서버 터미널에서만 확인합니다.

```bash
grep -E '^POSTGRES_(DB|USER|PASSWORD)=' ~/jobboard/.env
```

### DataGrip이 터널을 대신 열게 하기 (권장)

매번 PowerShell 창을 열 필요가 없도록 DataGrip의 **SSH/SSL** 탭에서 터널을 저장합니다.

1. SSH 터널 사용을 켭니다.
2. 호스트: 서버 주소, 사용자: `ubuntu`, 인증: 키 파일 지정
3. 일반 탭에서 호스트를 DB 컨테이너 IP(`172.18.0.2`), 포트를 `5432`로 바꿉니다.

이 설정을 저장하면 DataGrip이 연결할 때마다 터널을 자동으로 열고, 끊을 때 닫습니다. 이때 호스트는 DB 컨테이너 IP이고, `localhost`가 아닙니다. 터널을 DataGrip이 대신 열기 때문입니다.

## 6. 자주 나는 문제

| 증상 | 원인과 해결 |
|---|---|
| 연결 테스트 실패 (비밀번호 입력 후에도) | 터널이 안 열렸거나 DB 컨테이너 IP가 바뀜. IP를 다시 확인 |
| `Permission denied` | 키 파일이 틀렸거나 권한이 너무 넓음. 키 파일 권한을 본인만 읽도록 설정 |
| 서버 주소에 연결 안 됨 | Tailscale이 꺼져 있음. PC에서 Tailscale을 켬 |
| `Test-NetConnection`은 되는데 DataGrip만 실패 | 호스트, 포트, 비밀번호 중 하나가 틀림 |
| 서버 재시작 후 갑자기 안 됨 | DB 컨테이너 IP가 바뀜. 5번 항목에서 IP 다시 확인 |

## 7. 보안 메모

- 키 파일과 비밀번호는 문서, 채팅, 저장소에 남기지 않습니다.
- 터널은 필요할 때만 열고, 작업이 끝나면 닫습니다.
- DB 포트를 인터넷에 직접 열지 않습니다.
- 개선이 필요하면 서버 Docker 설정에서 DB 포트를 `127.0.0.1:5433:5432`로만 여는 방법이 있습니다. 서버 안에서만 접근되고 IP가 바뀌지 않습니다. 이 변경은 별도로 검토합니다.
