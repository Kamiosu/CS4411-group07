#!/usr/bin/env bash
# Experiment 5 benchmark runner. It runs inside the "exp5" container:
#
#   docker compose run --rm exp5 mariadb    benchmark the MariaDB server
#   docker compose run --rm exp5 mysql      benchmark the MySQL server
#   docker compose run --rm exp5 analyze    tables and charts from all results
#
# Add  -e QUICK=1  after "run --rm" for a short test run (about 3 minutes per
# server) before the real one. Other settings can be overridden the same way,
# e.g. -e DURATION=30.
set -euo pipefail

TARGET="${1:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${OUT:-/results}"

if [[ "$TARGET" == "analyze" ]]; then
  exec python3 "$HERE/analyze.py" "$OUT"
fi
if [[ "$TARGET" != "mariadb" && "$TARGET" != "mysql" ]]; then
  echo "Usage: bench.sh mariadb | mysql | analyze" >&2
  exit 2
fi

# ---- Settings --------------------------------------------------------------
if [[ "${QUICK:-0}" == "1" ]]; then
  d_duration=10; d_warmup=2; d_repeats=1; d_table_size=20000; d_first_warmup=5
else
  d_duration=60; d_warmup=10; d_repeats=3; d_table_size=250000; d_first_warmup=60
fi
SOCK="${SOCK:-/sock/$TARGET/mysqld.sock}"
DURATION="${DURATION:-$d_duration}"        # seconds measured per run
WARMUP="${WARMUP:-$d_warmup}"              # unrecorded seconds before each run
REPEATS="${REPEATS:-$d_repeats}"           # runs per workload and client count
TABLES="${TABLES:-8}"
TABLE_SIZE="${TABLE_SIZE:-$d_table_size}"  # rows per table
THREADS="${THREADS:-1 8 16}"               # concurrent clients
# Inserts go last: they are the only workload that makes the tables bigger.
WORKLOADS="${WORKLOADS:-oltp_read_only oltp_read_write oltp_update_non_index oltp_insert}"

RAW="$OUT/raw/$TARGET"
mkdir -p "$RAW"
rm -f "$RAW"/*.txt

# Credentials live in a small option file so passwords are not on the command line.
CNF="$(mktemp)"
printf '[client]\nuser=sbtest\npassword=sbtest\nsocket=%s\n' "$SOCK" > "$CNF"
trap 'rm -f "$CNF"' EXIT
SQL=(mysql --defaults-extra-file="$CNF" sbtest)
SB=(sysbench --db-driver=mysql --mysql-socket="$SOCK" --mysql-user=sbtest
    --mysql-password=sbtest --mysql-db=sbtest --tables="$TABLES" --table-size="$TABLE_SIZE")

log() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }

# ---- Wait for the server ---------------------------------------------------
# On first start each image runs a temporary setup server with networking off.
# Wait for the real one: the server that has skip_networking = 0.
log "Waiting for $TARGET ..."
for i in $(seq 1 90); do
  if v=$("${SQL[@]}" -Nse 'SELECT @@skip_networking' 2>/dev/null) && [[ "$v" == "0" ]]; then
    break
  fi
  if [[ $i -eq 90 ]]; then
    echo "Could not reach $TARGET through $SOCK." >&2
    echo "Start it first:  docker compose up -d --wait $TARGET" >&2
    exit 1
  fi
  sleep 2
done

# ---- Record the version and the settings that matter ----------------------
VERSION=$("${SQL[@]}" -Nse 'SELECT VERSION()')
echo "$VERSION" > "$RAW/version.txt"
"${SQL[@]}" -e "SHOW GLOBAL VARIABLES WHERE Variable_name IN (
  'version','innodb_buffer_pool_size','innodb_log_buffer_size','innodb_log_file_size',
  'innodb_redo_log_capacity','innodb_flush_log_at_trx_commit','innodb_io_capacity',
  'innodb_io_capacity_max','innodb_adaptive_hash_index','log_bin','performance_schema',
  'character_set_server','collation_server','max_connections')" > "$RAW/settings.txt"
{
  echo "server=$TARGET"; echo "version=$VERSION"; echo "started=$(date -Iseconds)"
  echo "duration=$DURATION warmup=$WARMUP repeats=$REPEATS"
  echo "tables=$TABLES table_size=$TABLE_SIZE threads=$THREADS"
  echo "workloads=$WORKLOADS"
} > "$RAW/run_info.txt"

log "Connected to $TARGET $VERSION"
# innodb_io_capacity is 2000 only if our config file loaded (the defaults are
# 200 in MariaDB and 10000 in MySQL). The buffer pool is no good for this check:
# MySQL rounds it up to fit its pool instances, so 1 GB can show as 1.125 GB.
io=$("${SQL[@]}" -Nse 'SELECT @@innodb_io_capacity')
bp=$("${SQL[@]}" -Nse 'SELECT @@innodb_buffer_pool_size')
log "Buffer pool: $(( bp / 1048576 )) MB"
if [[ "$io" != "2000" ]]; then
  log "WARNING: innodb_io_capacity is $io, not 2000. The config file in ./config was not loaded."
fi

# ---- Load the test data ----------------------------------------------------
log "Loading $TABLES tables of $TABLE_SIZE rows ..."
"${SB[@]}" oltp_read_write cleanup > /dev/null 2>&1 || true
"${SB[@]}" --threads="$TABLES" oltp_read_write prepare > "$RAW/prepare.log"

log "Warm-up: ${d_first_warmup}s of mixed reads and writes (not recorded)"
"${SB[@]}" --threads=8 --time="$d_first_warmup" oltp_read_write run > /dev/null

# ---- Measured runs ---------------------------------------------------------
n_wl=$(wc -w <<< "$WORKLOADS"); n_t=$(wc -w <<< "$THREADS")
total=$(( n_wl * n_t * REPEATS )); n=0
mins=$(( total * (DURATION + WARMUP) / 60 ))
log "Starting $total runs, about $mins minutes"
for wl in $WORKLOADS; do
  for rep in $(seq 1 "$REPEATS"); do
    for t in $THREADS; do
      n=$((n + 1))
      log "[$n/$total] $wl, $t client(s), run $rep"
      "${SB[@]}" --threads="$t" --time="$WARMUP" "$wl" run > /dev/null
      "${SB[@]}" --threads="$t" --time="$DURATION" --percentile=95 --histogram=on \
        "$wl" run > "$RAW/${wl}_t${t}_r${rep}.txt"
    done
  done
done

log "Done with $TARGET. Raw output is in exp5-mariadb-vs-mysql/results/raw/$TARGET."
log "Next: stop it (docker compose stop $TARGET), then run the other server or 'analyze'."
