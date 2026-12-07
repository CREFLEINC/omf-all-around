#!/usr/bin/env bash
# 실증 환경 도구 — omf-all-around 폴더에서 실행한다.
#
#   manual/verify/env/venv.sh status            서버·화면 응답, DB·스냅샷 목록
#   manual/verify/env/venv.sh up                서버(3350)·관리웹(5390)·POP(5391)·PDA(5394) 띄우기(떠 있으면 그대로)
#   manual/verify/env/venv.sh snapshot <이름>   지금 DB 를 vsnap_<이름> 으로 떠 둔다(같은 이름이면 덮어씀)
#   manual/verify/env/venv.sh restore <이름>    DB 를 vsnap_<이름> 상태로 되돌린다(서버는 다시 붙는다)
#   manual/verify/env/venv.sh rebuild           덤프로 DB 를 처음부터 다시 만들고 마이그레이션·seed 후 base 스냅샷
#
# 쓰는 DB 는 omf_mes_verify 와 vsnap_* 뿐이다. 다른 DB 이름은 다루지 않는다.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
CFG="$HERE/config.json"
j() { python3 -c "import json,sys;d=json.load(open('$CFG'));print(eval('d'+sys.argv[1]))" "$1"; }
DB="$(j "['db']")"; C="$(j "['db_container']")"
[[ "$DB" == omf_mes_verify* ]] || { echo "실증 DB 이름이 아니다: $DB" >&2; exit 1; }
LOGS="$ROOT/manual/verify/runs/_env"; mkdir -p "$LOGS"
psqlc() { docker exec "$C" sh -c "psql -U \"\$POSTGRES_USER\" -d postgres -v ON_ERROR_STOP=1 -Atc \"$1\""; }
kick() { psqlc "select pg_terminate_backend(pid) from pg_stat_activity where datname in ('$1') and pid<>pg_backend_pid()" >/dev/null; }

case "${1:-status}" in
  status)
    curl -s -o /dev/null -w "서버 3350: %{http_code}\n" http://localhost:3350/api/health || true
    for p in 5390 5391 5394; do curl -s -o /dev/null -w "화면 $p: %{http_code}\n" http://localhost:$p/ || true; done
    psqlc "select datname from pg_database where datname like 'omf_mes_verify%' or datname like 'vsnap_%' order by 1" ;;
  up)
    python3 - "$ROOT" <<'EOF' | while IFS=$'\t' read -r n port cmd; do
import json,sys
for c in json.load(open(sys.argv[1]+'/.claude/launch.json'))['configurations']:
    if c['name'].startswith('verify-'): print(c['name'].split()[0], c['port'], c['runtimeArgs'][-1], sep='\t')
EOF
      if curl -s -o /dev/null "http://localhost:$port/"; then echo "$n: 이미 떠 있음"; continue; fi
      (cd "$ROOT" && nohup bash -c "$cmd" > "$LOGS/$n.log" 2>&1 < /dev/null & disown) ; echo "$n: 띄움 (로그 manual/verify/runs/_env/$n.log)"
    done ;;
  snapshot)
    n="vsnap_${2:?이름}"; kick "$DB"; psqlc "drop database if exists $n" >/dev/null
    kick "$DB"; psqlc "create database $n template $DB" >/dev/null; echo "스냅샷 $n" ;;
  restore)
    n="vsnap_${2:?이름}"; psqlc "select 1 from pg_database where datname='$n'" | grep -q 1 || { echo "스냅샷 없음: $n" >&2; exit 1; }
    kick "$DB"; psqlc "drop database if exists $DB" >/dev/null; psqlc "create database $DB template $n" >/dev/null; echo "$DB ← $n" ;;
  rebuild)
    dump="$(j "['dump']")"; dump="${dump/#\~/$HOME}"
    kick "$DB"; psqlc "drop database if exists $DB" >/dev/null; psqlc "create database $DB" >/dev/null
    docker exec -i "$C" sh -c "psql -U \"\$POSTGRES_USER\" -d $DB -v ON_ERROR_STOP=1 -q" < "$dump" > "$LOGS/restore.log" 2>&1
    (cd "$ROOT/../omf-mes-server" && set -a && . ./.env && set +a \
      && export DATABASE_URL="$(node -e 'const u=new URL(process.env.DATABASE_URL);u.pathname="/'"$DB"'";process.stdout.write(u.toString())')" \
      && case "$DATABASE_URL" in */$DB*) ;; *) exit 1;; esac && pnpm -s prisma migrate deploy > "$LOGS/migrate.log" 2>&1)
    node "$ROOT/manual/verify/env/seed.cjs"
    "$0" snapshot base ;;
  *) sed -n '2,10p' "$0"; exit 1 ;;
esac
