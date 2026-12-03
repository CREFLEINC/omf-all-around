# 생산 창고 → 실적 흐름 직접 시험 — 다른 PC 준비

가이드 본문은 [`guide.md`](guide.md)(브라우저로 보려면 [`index.html`](index.html))이다. 이 문서는 **새 PC 에서 시험 환경을 세우는 순서**만 다룬다.

## 필요한 것

- Node.js·pnpm, 로컬 PostgreSQL(원본 개발 DB `omf_mes` 가 이미 있는 PC).
- 이 저장소(`omf-all-around`) 아래 또는 바로 옆 폴더에 서버·클라 클론:
  - `omf-all-around/omf-mes-server` — `origin/main` (`c98a2944` 이후)
  - `omf-all-around/omf-mes-client` — `origin/main` (`815a8d20` 이후)
- 서버 `.env`(`omf-mes-server/.env`) — 평소 개발용 그대로. **DB 이름만 시험 복사본으로 바꿔 띄운다**(아래 2).

> 원칙: 시험은 **복사 DB `omf_mes_flow`** 에서만 한다. 원본 `omf_mes` 에는 쓰지 않는다(prep 스크립트도 원본 이름이면 멈춘다).

## 1. 코드 받기·설치

```bash
cd omf-all-around
git -C omf-mes-server fetch && git -C omf-mes-server switch --detach origin/main
git -C omf-mes-client fetch && git -C omf-mes-client switch --detach origin/main
pnpm --dir omf-mes-server install
pnpm --dir omf-mes-server prisma generate   # 서버를 새로 당겼으면 꼭 — 안 하면 옛 스키마로 P2022(없는 컬럼) 오류
pnpm --dir omf-mes-client install
```

클론이 저장소 옆 폴더(`../omf-mes-server` 등)에 있으면 위·아래 명령의 경로만 그쪽으로 바꾼다. prep 은 옆 폴더도 스스로 찾는다.

이미 다른 작업 중인 클론이면 `git worktree add` 로 따로 받아 쓰고, 아래 명령의 경로와 prep 의 `SRV` 를 그 폴더로 준다.

## 2. 복사 DB 만들기·마이그레이션

```bash
# 원본을 틀로 복사(원본은 읽기만 한다. 원본에 접속한 프로그램이 있으면 실패하니 서버를 잠시 끈다)
createdb -T omf_mes omf_mes_flow

# 복사본에만 최신 마이그레이션 적용
cd omf-mes-server
set -a; . ./.env; set +a
export DATABASE_URL="$(node -e 'const u=new URL(process.env.DATABASE_URL);u.pathname="/omf_mes_flow";process.stdout.write(u.toString())')"
echo "$DATABASE_URL" | grep -q '/omf_mes_flow' && pnpm prisma migrate deploy
```

**`createdb` 가 없고 PostgreSQL 이 Docker 로 떠 있는 PC** 는 컨테이너 안에서 만든다. 원본 DB 이름이 `omf_mes` 가 아닐 수 있으니(`.env` 의 `DATABASE_URL` 끝 이름) 먼저 확인한다.

```bash
docker ps --format '{{.Names}}\t{{.Ports}}'          # .env 의 포트로 열린 컨테이너를 고른다
docker exec <컨테이너> sh -c 'psql -U "$POSTGRES_USER" -d postgres -Atc "select datname from pg_database"'
docker exec <컨테이너> sh -c 'createdb -U "$POSTGRES_USER" -T <원본 DB> omf_mes_flow'
```

마이그레이션은 위와 같이 `.env` 를 읽고 DB 이름만 바꿔 적용한다(`.env` 의 호스트·포트가 그 컨테이너를 가리키면 된다).

**공장 번호 확인** — prep 기본 `PLANT_ID=2` 가 원본에 없을 수 있다(e2e 용 DB 는 1번뿐인 경우가 있다). 있는 번호를 보고 4 에서 `PLANT_ID` 로 준다.

```bash
docker exec <컨테이너> sh -c 'psql -U "$POSTGRES_USER" -d omf_mes_flow -Atc "select plant_id, plant_code, plant_name from mdm.plant order by 1"'
```

다시 처음부터 하고 싶으면 `dropdb omf_mes_flow` 뒤 2 를 다시 한다(prep 만 다시 돌려도 새 번호로 새 데이터가 생긴다).

## 3. 서버·화면 띄우기 (터미널 5개)

서버(위 2 의 `DATABASE_URL` 을 export 한 터미널에서):

```bash
cd omf-mes-server && PORT=3340 pnpm start:dev
```

관리웹·POP 2개·PDA(각각 다른 터미널, `omf-mes-client` 폴더에서):

```bash
VITE_API_PROXY_TARGET=http://localhost:3340 VITE_API_BASE_URL=/api pnpm --filter @omf-mes/web dev --port 5380 --strictPort --host 127.0.0.1
```

```bash
VITE_API_PROXY_TARGET=http://localhost:3340 VITE_API_BASE_URL=/api VITE_POP_VIRTUAL_PRINTERS=1 pnpm --filter @omf-mes/web dev:pop --port 5381 --strictPort --host 127.0.0.1
```

```bash
VITE_API_PROXY_TARGET=http://localhost:3340 VITE_API_BASE_URL=/api VITE_POP_VIRTUAL_PRINTERS=1 pnpm --filter @omf-mes/web dev:pop --port 5382 --strictPort --host 127.0.0.1
```

```bash
MOBILE_API_PROXY_TARGET=http://localhost:3340 VITE_API_BASE_URL=/api pnpm --filter @omf-mes/mobile dev --port 5384 --strictPort --host 127.0.0.1
```

| 화면 | 주소 |
|---|---|
| 관리웹 | http://localhost:5380 |
| POP A — 작업 시작 | http://127.0.0.1:5381 |
| POP B — 자재 투입·반납 | http://127.0.0.1:5382 |
| POP C — 실적·완료·마감 | http://localhost:5382 (B 와 같은 서버, 주소만 달라 브라우저가 따로 저장 → 따로 등록) |
| PDA | http://127.0.0.1:5384 (개발자 도구 휴대폰 크기 390×844) |

> POP A·B·C 의 이름은 시험에서 맡는 일이다. CREFLEINC/omf-all-around#402 1단계부터 POP 단말은 배정한 공정에서 모든 기능을 쓰므로 어느 단말로 해도 막히지 않는다.

## 4. 시험 데이터 만들기

서버가 떠 있는 상태에서 `omf-all-around` 폴더에서:

```bash
node scenarios/flow-1202/prep/prep.cjs
```

- 결과: `prep/last-run.md`(W/O·지시서·LOT 번호), `prep/login.local.md`(관리웹 계정 `vflow` 의 임시 비밀번호·작업자 사번·단말 등록 코드 4개, 권한 600). 둘 다 **이 PC 에서 새로 생기는 값이라 저장소에 올리지 않는다**(`.gitignore`).
- 경로·이름이 다르면 환경 변수로 준다:

| 변수 | 기본값 | 뜻 |
|---|---|---|
| `SRV` | `omf-all-around/omf-mes-server`, 없으면 옆 폴더 `../omf-mes-server` | 서버 코드 폴더(`node_modules` 필요, `permissions.ts` 읽음). 상대경로도 된다 |
| `SRV_ENV` | `<SRV>/.env` | DB 접속 값·`JWT_SECRET` 을 읽을 파일(DB 이름만 바꿔 씀) |
| `FLOW_DB` | `omf_mes_flow` | 복사 DB 이름(`omf_mes` 는 거부) |
| `API_BASE` | `http://localhost:3340/api` | 서버 주소 |
| `PLANT_ID` | `2` | 시험 데이터를 만들 공장 |

- `JWT_SECRET` 은 서버를 띄운 `.env` 와 같아야 단말 등록 코드가 통한다.

## 5. 시험

[`guide.md`](guide.md) 의 「0-3 단말 등록」부터 따라 한다. 스크린샷 번호는 리허설 데이터라 `last-run.md` 값과 다르고, 수량·문구는 같다.
