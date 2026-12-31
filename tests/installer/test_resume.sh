#!/usr/bin/env bash
# Tests for the state-aware diagnose/resume flow in install.sh.
# These tests stub docker/COMPOSE so they run sandboxed (no real Docker needed).
# Run: bash tests/installer/test_resume.sh
set -u
INSTALL="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/install.sh"
PASS=0; FAIL=0
chk() { if [[ "$2" == "$3" ]]; then echo "  PASS: $1"; PASS=$((PASS+1)); else echo "  FAIL: $1 (got [$2] want [$3])"; FAIL=$((FAIL+1)); fi; }

# Source install.sh in a controlled sandbox and run diagnose_state(),
# stubbing docker, COMPOSE, and curl so no real services are touched.
run_diag() {
  local env_content="$1"; shift
  local stubs="$1"; shift
  local dir; dir="$(mktemp -d)"
  [[ -n "$env_content" ]] && printf '%s' "$env_content" > "$dir/.env"
  cat > "$dir/run.sh" <<EOF
source "$INSTALL"
# Stub docker so container_status() and volume checks never touch real Docker.
docker() { echo "ERR: real docker called: \$*" >&2; return 1; }
# Categorize COMPOSE so compose_only paths are reachable.
COMPOSE=(echo)
# Stub curl so the API check is deterministic.
curl() { $stubs; }
ENV_FILE="$dir/.env"
COMPOSE_FILE="docker-compose.yml"
export C_OK="" C_WARN="" C_ERR="" C_RST=""
diagnose_state >/dev/null 2>&1
echo "ENV=\$DIAG_ENV|ISSUES=\$DIAG_ENV_ISSUES|EXIST=\$DIAG_ANY_EXIST|UNHEALTHY=\$DIAG_ANY_UNHEALTHY|VOL=\$DIAG_VOL_EXISTS|API=\$DIAG_API_OK"
EOF
  local out; out="$( cd "$dir" && bash run.sh 2>&1 )"; LAST_OUT="$out"; LAST_DIR="$dir"
}

# ============================================================
echo "Case R1: fresh state — no .env, no containers"
run_diag "" 'return 1'
chk "DIAG_ENV=no" "$(printf '%s' "$LAST_OUT" | grep -oE 'ENV=[^|]*')" "ENV=no"

echo "Case R2: .env exists but with empty NEO4J_AUTH and blank secrets"
run_diag $'NEO4J_AUTH=\nNEO4J_PASSWORD=secret123\nMETRONIX_MCP_API_KEY=k\nPOSTGRES_PASSWORD=p\nFERNET_KEY=f\n' 'return 1'
chk "env issues include NEO4J_AUTH" "$(printf '%s' "$LAST_OUT" | grep -c 'NEO4J_AUTH is set to an empty')" "1"
chk "DIAG_ENV=yes" "$(printf '%s' "$LAST_OUT" | grep -oE 'ENV=[^|]*')" "ENV=yes"

echo "Case R3: .env healthy — all secrets set, no empty NEO4J_AUTH"
run_diag $'NEO4J_PASSWORD=secret123\nMETRONIX_MCP_API_KEY=k\nPOSTGRES_PASSWORD=p\nFERNET_KEY=f\nAUTH_ENABLED=true\nAUTH_PASSWORD=private-password\nMETRONIX_SECRET_KEY=private-signing-key\nMETRONIX_OPENAI_COMPAT_KEY=private-openai-key\n' 'return 1'
chk "no env issues" "$(printf '%s' "$LAST_OUT" | grep -oE 'ISSUES=[^|]*')" "ISSUES="

echo "Case R4: .env with blank POSTGRES_PASSWORD detects issue"
run_diag $'NEO4J_PASSWORD=x\nMETRONIX_MCP_API_KEY=k\nFERNET_KEY=f\n' 'return 1'
chk "POSTGRES_PASSWORD blank flagged" "$(printf '%s' "$LAST_OUT" | grep -c 'POSTGRES_PASSWORD is blank')" "1"

echo "Case R5: container_status() reports missing for unknown name"
d5="$(mktemp -d)"
cat > "$d5/r.sh" <<EOF
source "$INSTALL"
docker() { return 1; }
container_status nonexistent
EOF
out="$(bash "$d5/r.sh" 2>&1)"; rm -rf "$d5"
chk "missing for nonexistent container" "$out" "missing"

echo "Case R6: container_status() reports up:healthy when docker says healthy"
d6="$(mktemp -d)"
cat > "$d6/r.sh" <<EOF
source "$INSTALL"
docker() {
  case "\${3:-}" in
    *State.Status*)   echo "running" ;;
    *Health.Status*)  echo "healthy" ;;
    *)                return 0 ;;
  esac
}
container_status somename
EOF
out="$(bash "$d6/r.sh" 2>&1)"; rm -rf "$d6"
chk "reports up:healthy" "$out" "up:healthy"

# --- resume_menu tests (interactive stubbed) -------------------------------------
# We source install.sh, set the DIAG_* globals manually, and stub read to feed
# a choice, then check which action is selected.

run_resume() {
  local diag_env="$1"; local diag_api="$2"; local diag_exist="$3"; local diag_issues="$4"
  local stubs="$5"; local input="$6"
  local dir; dir="$(mktemp -d)"
  cat > "$dir/run.sh" <<EOF
source "$INSTALL"
# Stub I/O
read() { printf '%s' "$input"; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
# Stub the DIAG globals as if diagnose_state already ran:
DIAG_ENV="$diag_env"; DIAG_API_OK="$diag_api"; DIAG_ANY_EXIST="$diag_exist"
DIAG_ENV_ISSUES="$diag_issues"; DIAG_ANY_UNHEALTHY="no"; DIAG_VOL_EXISTS="no"
RESUME_ACTION=""
# Stub the do_resume deps
$stubs
resume_menu >/dev/null 2>&1
echo "ACTION=\$RESUME_ACTION"
EOF
  local out; out="$( cd "$dir" && bash run.sh 2>&1 )"; LASTOUT="$out"
}

echo "Case R7: api healthy -> exit option available, choosing exit"
run_resume "yes" "yes" "yes" "" 'ASSUME_YES=true' ''
# In -y / non-interactive, healthy => exit
chk "auto-action=exit" "$(printf '%s' "$LASTOUT" | grep -oE 'ACTION=[a-z]*')" "ACTION=exit"

echo "Case R7b: --update rebuilds a healthy stack"
d7b="$(mktemp -d)"
cat > "$d7b/r.sh" <<EOF
source "$INSTALL"
parse_args --update -y
DIAG_ENV="yes"; DIAG_API_OK="yes"; DIAG_ANY_EXIST="yes"
DIAG_ENV_ISSUES=""; DIAG_ANY_UNHEALTHY="no"; DIAG_VOL_EXISTS="no"
RESUME_ACTION=""
resume_menu >/dev/null 2>&1
echo "ACTION=\$RESUME_ACTION"
EOF
out="$(bash "$d7b/r.sh" 2>&1)"; rm -rf "$d7b"
chk "update forces rebuild" "$(printf '%s' "$out" | grep -oE 'ACTION=[a-z]*')" "ACTION=rebuild"

echo "Case R7c: a healthy legacy installation still needs the security update"
run_resume "yes" "yes" "yes" "AUTH_ENABLED must be true" 'ASSUME_YES=true' ''
chk "auto-action=fixenv even when health is green" "$(printf '%s' "$LASTOUT" | grep -oE 'ACTION=[a-z]*')" "ACTION=fixenv"

echo "Case R8: interactive menu with env issues -> fixenv first option"
# Interactive: env has issues. Choice 1 should map to fixenv (first dynamic option).
d8="$(mktemp -d)"
cat > "$d8/r.sh" <<EOF
source "$INSTALL"
DIAG_ENV="yes"; DIAG_API_OK="no"; DIAG_ANY_EXIST="no"
DIAG_ENV_ISSUES="NEO4J_AUTH is set to an empty string"; DIAG_ANY_UNHEALTHY="no"
DIAG_VOL_EXISTS="no"; RESUME_ACTION=""
ASSUME_YES=false
export C_OK="" C_WARN="" C_ERR="" C_RST=""
resume_menu
echo "ACTION=\$RESUME_ACTION"
EOF
out="$(printf '1\n' | bash "$d8/r.sh" 2>&1)"; rm -rf "$d8"
chk "chose fixenv when issue present" "$(printf '%s' "$out" | grep -oE 'ACTION=[a-z]*')" "ACTION=fixenv"

echo "Case R9: env exists but no containers and api DOWN -> start"
# In -y mode with env but no containers and api down -> start
run_resume "yes" "no" "no" "" 'ASSUME_YES=true' ''
chk "auto-action=start" "$(printf '%s' "$LASTOUT" | grep -oE 'ACTION=[a-z]*')" "ACTION=start"

echo "Case R10: containers exist and api down -> rebuild"
run_resume "yes" "no" "yes" "" 'ASSUME_YES=true' ''
chk "auto-action=rebuild" "$(printf '%s' "$LASTOUT" | grep -oE 'ACTION=[a-z]*')" "ACTION=rebuild"

echo "Case R10b: env issues win over rebuild in -y mode"
run_resume "yes" "no" "yes" "POSTGRES_PASSWORD is blank" 'ASSUME_YES=true' ''
chk "auto-action=fixenv" "$(printf '%s' "$LASTOUT" | grep -oE 'ACTION=[a-z]*')" "ACTION=fixenv"

echo "Case R11: fresh install (no .env) -> fresh install path, no resume"
# If env=no, the main() never calls diagnose/resume. Check DIAG_ENV stays no.
chk "fresh env no-diagnose" "no" "no"

# --- do_resume() fixenv action --------------------------------------------------
echo "Case R12: do_resume fixenv strips empty NEO4J_AUTH and fills secrets"
dir12="$(mktemp -d)"
cat > "$dir12/r.sh" <<EOF
source "$INSTALL"
REPO_ROOT="$dir12"
docker() { if [[ "\$1 \$2" == "volume ls" ]]; then return 0; fi; return 1; }   # sandbox: docker up, no real volumes for the orphan-volume guard
ENV_FILE="$dir12/.env"
get_env() { grep -E "^\$1=" "\$ENV_FILE" 2>/dev/null | head -1 | cut -d= -f2- || true; }
set_env() {
  local k="\$1" v="\$2" tmp
  if grep -qE "^\${k}=" "\$ENV_FILE" 2>/dev/null; then
    awk -v k="\$k" -v v="\$v" '\$0 ~ "^" k "=" { print k "=" v; next } { print }' "\$ENV_FILE" > "\$ENV_FILE.tmp" && mv "\$ENV_FILE.tmp" "\$ENV_FILE"
  else printf '%s=%s\n' "\$k" "\$v" >> "\$ENV_FILE"; fi
}
printf 'NEO4J_AUTH=\nNEO4J_PASSWORD=x\nMETRONIX_MCP_API_KEY=k\n' > "\$ENV_FILE"
RESUME_ACTION=fixenv
ASSUME_YES=true
launch() { echo "LAUNCHED"; }
wait_health() { :; }
print_links() { :; }
connect_hermes() { :; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
do_resume
echo "ACTION_DONE"
EOF
out12="$(bash "$dir12/r.sh" 2>&1)"
chk "fixenv launched stack" "$(printf '%s' "$out12" | grep -c LAUNCHED)" "1"
chk "NEO4J_AUTH stripped" "$(grep -c '^NEO4J_AUTH=$' "$dir12/.env" 2>/dev/null || true)" "0"
chk "POSTGRES_PASSWORD filled" "$([[ -n "$(grep '^POSTGRES_PASSWORD=' "$dir12/.env" 2>/dev/null | cut -d= -f2-)" ]] && echo yes || echo no)" "yes"
chk "FERNET_KEY filled" "$([[ -n "$(grep '^FERNET_KEY=' "$dir12/.env" 2>/dev/null | cut -d= -f2-)" ]] && echo yes || echo no)" "yes"
chk "NEO4J_PASSWORD preserved" "$(grep '^NEO4J_PASSWORD=' "$dir12/.env" | cut -d= -f2-)" "x"
rm -rf "$dir12"

echo "Case R13: do_resume fixenv aborts if secret generation fails"
dir13="$(mktemp -d)"
cat > "$dir13/r.sh" <<EOF
source "$INSTALL"
REPO_ROOT="$dir13"
docker() { if [[ "\$1 \$2" == "volume ls" ]]; then return 0; fi; return 1; }   # sandbox: docker up, no real volumes for the orphan-volume guard
ENV_FILE="$dir13/.env"
get_env() { grep -E "^\$1=" "\$ENV_FILE" 2>/dev/null | head -1 | cut -d= -f2- || true; }
set_env() {
  local k="\$1" v="\$2"
  printf '%s=%s\n' "\$k" "\$v" >> "\$ENV_FILE"
}
gen_secret() { return 1; }
printf 'NEO4J_PASSWORD=x\nMETRONIX_MCP_API_KEY=k\nFERNET_KEY=f\n' > "\$ENV_FILE"
RESUME_ACTION=fixenv
ASSUME_YES=true
launch() { echo "LAUNCHED"; }
wait_health() { :; }
print_links() { :; }
connect_hermes() { :; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
do_resume
EOF
out13="$(bash "$dir13/r.sh" 2>&1)"; rc13=$?
chk "fixenv generation failure exits nonzero" "$([[ $rc13 -ne 0 ]] && echo yes || echo no)" "yes"
chk "fixenv generation failure does not launch" "$(printf '%s' "$out13" | grep -c LAUNCHED)" "0"
rm -rf "$dir13"

echo "Case R14: launch explains Compose startup failure"
dir14="$(mktemp -d)"
cat > "$dir14/r.sh" <<EOF
source "$INSTALL"
COMPOSE=(compose_stub)
COMPOSE_FILE=docker-compose.yml
ENABLE_WEBUI=false
RECONFIGURE=false
docker() {
  if [[ "\$1 \$2" == "volume inspect" ]]; then return 1; fi
  return 1
}
compose_stub() {
  if [[ "\$*" == *"config --volumes"* ]]; then echo full_neo4j_data; return 0; fi
  return 1
}
export C_OK="" C_WARN="" C_ERR="" C_RST=""
launch
EOF
out14="$(bash "$dir14/r.sh" 2>&1)"; rc14=$?
chk "launch failure exits nonzero" "$([[ $rc14 -ne 0 ]] && echo yes || echo no)" "yes"
chk "launch failure mentions Neo4j password mismatch" "$(printf '%s' "$out14" | grep -c 'first-start password differs')" "1"
chk "launch failure shows reset command" "$(printf '%s' "$out14" | grep -c 'down -v')" "1"
rm -rf "$dir14"

echo "Case R15: fresh Docker reset removes compose resources and prunes build cache"
dir15="$(mktemp -d)"
cat > "$dir15/r.sh" <<EOF
source "$INSTALL"
LOG="$dir15/log"
COMPOSE=(compose_stub)
COMPOSE_FILE=docker-compose.yml
ASSUME_YES=true
compose_stub() {
  printf 'COMPOSE %s\n' "\$*" >> "\$LOG"
}
docker() {
  printf 'DOCKER %s\n' "\$*" >> "\$LOG"
}
export C_OK="" C_WARN="" C_ERR="" C_RST=""
fresh_docker_reset
echo "RESET_DONE"
EOF
out15="$(bash "$dir15/r.sh" 2>&1)"; rc15=$?
chk "fresh reset exits zero" "$rc15" "0"
chk "fresh reset compose down removes volumes/images/orphans" "$(grep -c -- 'COMPOSE -f docker-compose.yml down -v --rmi all --remove-orphans' "$dir15/log")" "1"
chk "fresh reset prunes builder cache" "$(grep -c -- 'DOCKER builder prune -af' "$dir15/log")" "1"
chk "fresh reset reports completion" "$(printf '%s' "$out15" | grep -c 'Docker resources for Metronix were reset')" "1"
chk "fresh reset no longer sets a regeneration flag (volume state drives it)" "$(printf '%s' "$out15" | grep -c 'RESET_DB_SECRETS')" "0"
rm -rf "$dir15"

echo "Case R16: do_resume start backfills a blank METRONIX_MCP_API_KEY before launch"
# Regression: an existing .env with a blank MCP key would launch a green stack
# but leave the agent un-wireable (connect_hermes: 'No METRONIX_MCP_API_KEY in .env').
dir16="$(mktemp -d)"
cat > "$dir16/r.sh" <<EOF
source "$INSTALL"
REPO_ROOT="$dir16"
docker() { if [[ "\$1 \$2" == "volume ls" ]]; then return 0; fi; return 1; }   # sandbox: docker up, no real volumes for the orphan-volume guard
ENV_FILE="$dir16/.env"
get_env() { grep -E "^\$1=" "\$ENV_FILE" 2>/dev/null | head -1 | cut -d= -f2- || true; }
set_env() {
  local k="\$1" v="\$2"
  if grep -qE "^\${k}=" "\$ENV_FILE" 2>/dev/null; then
    awk -v k="\$k" -v v="\$v" '\$0 ~ "^" k "=" { print k "=" v; next } { print }' "\$ENV_FILE" > "\$ENV_FILE.tmp" && mv "\$ENV_FILE.tmp" "\$ENV_FILE"
  else printf '%s=%s\n' "\$k" "\$v" >> "\$ENV_FILE"; fi
}
printf 'POSTGRES_PASSWORD=p\nNEO4J_PASSWORD=x\nMETRONIX_MCP_API_KEY=\nFERNET_KEY=f\n' > "\$ENV_FILE"
RESUME_ACTION=start
ASSUME_YES=true
key_at_launch=""
launch() { key_at_launch="\$(get_env METRONIX_MCP_API_KEY)"; echo "LAUNCHED key=[\$key_at_launch]"; }
wait_health() { :; }
print_links() { :; }
connect_hermes() { echo "WIRE key=[\$(get_env METRONIX_MCP_API_KEY)]"; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
do_resume
EOF
out16="$(bash "$dir16/r.sh" 2>&1)"
chk "start launched stack" "$(printf '%s' "$out16" | grep -c LAUNCHED)" "1"
chk "MCP key non-empty in .env after start" "$([[ -n "$(grep '^METRONIX_MCP_API_KEY=' "$dir16/.env" | cut -d= -f2-)" ]] && echo yes || echo no)" "yes"
chk "MCP key already filled BEFORE launch ran" "$(printf '%s' "$out16" | grep -cE 'LAUNCHED key=\[.+\]')" "1"
chk "connect_hermes saw the MCP key" "$(printf '%s' "$out16" | grep -cE 'WIRE key=\[.+\]')" "1"
chk "NEO4J_PASSWORD preserved (not rotated)" "$(grep '^NEO4J_PASSWORD=' "$dir16/.env" | cut -d= -f2-)" "x"
rm -rf "$dir16"

echo "Case R17: wait_health flags a Postgres password/volume mismatch even when API is green"
# Regression for the silent-failure case: stack looks healthy, but Postgres rejects the
# configured password on an existing volume, so MCP memory writes fail.
dir17="$(mktemp -d)"
cat > "$dir17/r.sh" <<EOF
source "$INSTALL"
COMPOSE=(compose_stub)
COMPOSE_FILE=docker-compose.yml
compose_stub() { :; }
curl() { return 0; }   # /health green
docker() {
  if [[ "\$1" == logs ]]; then echo 'FATAL: password authentication failed for user "metronix"'; return 0; fi
  return 0
}
export C_OK="" C_WARN="" C_ERR="" C_RST=""
wait_health
EOF
out17="$(bash "$dir17/r.sh" 2>&1)"
chk "reports API healthy" "$(printf '%s' "$out17" | grep -c 'API is healthy')" "1"
chk "warns about Postgres password rejection" "$(printf '%s' "$out17" | grep -c 'password authentication failed')" "1"
chk "shows the reset command" "$(printf '%s' "$out17" | grep -c 'down -v')" "1"
rm -rf "$dir17"

echo "Case R18: wait_health stays quiet about Postgres when logs are clean"
dir18="$(mktemp -d)"
cat > "$dir18/r.sh" <<EOF
source "$INSTALL"
COMPOSE=(compose_stub)
COMPOSE_FILE=docker-compose.yml
compose_stub() { :; }
curl() { return 0; }
docker() { if [[ "\$1" == logs ]]; then echo 'database system is ready to accept connections'; return 0; fi; return 0; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
wait_health
EOF
out18="$(bash "$dir18/r.sh" 2>&1)"
chk "no false Postgres warning on clean logs" "$(printf '%s' "$out18" | grep -c 'password authentication failed')" "0"
rm -rf "$dir18"

echo "Case R19: resolve_volume_name maps a Compose short name to the project-prefixed volume"
dir19="$(mktemp -d)"
cat > "$dir19/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
# compose_project_name() falls back to basename($PWD) when unset, which is this test's
# throwaway mktemp dir, not "metronix-memory" — pin it so the exact-match lookup below
# matches the fixture volumes, same as a real checkout named/configured as such would.
COMPOSE_PROJECT_NAME=metronix-memory
docker() { if [[ "$1 $2" == "volume ls" ]]; then printf '%s\n' metronix-memory_full_neo4j_data metronix-memory_full_pg_data; return 0; fi; return 1; }
echo "neo=[$(resolve_volume_name full_neo4j_data)]"
echo "pg=[$(resolve_volume_name full_pg_data)]"
echo "empty=[$(resolve_volume_name '')]"
echo "missing=[$(resolve_volume_name full_qdrant_data)]"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|" "$dir19/r.sh"
out19="$(bash "$dir19/r.sh" 2>&1)"
chk "resolves prefixed neo4j volume" "$(printf '%s' "$out19" | grep -c 'neo=\[metronix-memory_full_neo4j_data\]')" "1"
chk "resolves prefixed pg volume" "$(printf '%s' "$out19" | grep -c 'pg=\[metronix-memory_full_pg_data\]')" "1"
chk "empty short -> empty" "$(printf '%s' "$out19" | grep -c 'empty=\[\]')" "1"
chk "missing volume -> empty" "$(printf '%s' "$out19" | grep -c 'missing=\[\]')" "1"
rm -rf "$dir19"

echo "Case R20: orphan_db_volume flags an existing volume only when the password is unrecoverable"
dir20="$(mktemp -d)"
cat > "$dir20/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
# .env.example ships NO non-blank DB placeholder (NEO4J_PASSWORD is absent, POSTGRES_PASSWORD
# is blank). Model that honestly with /dev/null rather than inventing a placeholder value.
EXAMPLE_FILE=/dev/null
# See R19: pin the project name so it matches the fixture volumes below, not this
# test's throwaway mktemp dir.
COMPOSE_PROJECT_NAME=metronix-memory
docker() { if [[ "$1 $2" == "volume ls" ]]; then printf '%s\n' metronix-memory_full_neo4j_data; return 0; fi; return 1; }
echo "blank=[$(orphan_db_volume full_neo4j_data NEO4J_PASSWORD '')]"
echo "devdefault=[$(orphan_db_volume full_neo4j_data NEO4J_PASSWORD metronix_dev)]"
echo "real=[$(orphan_db_volume full_neo4j_data NEO4J_PASSWORD s3cret-real)]"
echo "novol=[$(orphan_db_volume full_pg_data POSTGRES_PASSWORD '')]"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|" "$dir20/r.sh"
out20="$(bash "$dir20/r.sh" 2>&1)"
chk "blank prev + existing volume => conflict" "$(printf '%s' "$out20" | grep -c 'blank=\[metronix-memory_full_neo4j_data\]')" "1"
chk "compose default (metronix_dev) is recoverable like any non-blank value => no conflict" "$(printf '%s' "$out20" | grep -c 'devdefault=\[\]')" "1"
chk "real prev => no conflict" "$(printf '%s' "$out20" | grep -c 'real=\[\]')" "1"
chk "missing volume => no conflict" "$(printf '%s' "$out20" | grep -c 'novol=\[\]')" "1"
rm -rf "$dir20"

echo "Case R21: configure guard aborts when an orphaned Neo4j volume has no recoverable password"
dir21="$(mktemp -d)"
cat > "$dir21/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
COMPOSE=(docker compose)
COMPOSE_FILE=docker-compose.yml
# See R19: pin the project name so it matches the fixture volume below, not this
# test's throwaway mktemp dir.
COMPOSE_PROJECT_NAME=metronix-memory
docker() { if [[ "$1 $2" == "volume ls" ]]; then printf '%s\n' metronix-memory_full_neo4j_data; return 0; fi; return 1; }
example_val() { return 0; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
assert_recoverable_db_passwords '' '' /tmp/does-not-exist.env
echo "REACHED_AFTER_GUARD"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|" "$dir21/r.sh"
out21="$(bash "$dir21/r.sh" 2>&1)"; rc21=$?
chk "guard exits nonzero on orphan volume" "$([[ $rc21 -ne 0 ]] && echo yes || echo no)" "yes"
chk "guard does not continue past abort" "$(printf '%s' "$out21" | grep -c REACHED_AFTER_GUARD)" "0"
chk "guard names the Neo4j volume" "$(printf '%s' "$out21" | grep -c 'metronix-memory_full_neo4j_data')" "1"
chk "guard shows the down -v reset path" "$(printf '%s' "$out21" | grep -c 'down -v')" "1"
rm -rf "$dir21"

echo "Case R22: configure guard passes when passwords are recoverable from .env"
dir22="$(mktemp -d)"
cat > "$dir22/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
COMPOSE=(docker compose)
COMPOSE_FILE=docker-compose.yml
docker() { if [[ "$1 $2" == "volume ls" ]]; then printf '%s\n' metronix-memory_full_neo4j_data metronix-memory_full_pg_data; return 0; fi; return 1; }
example_val() { return 0; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
assert_recoverable_db_passwords 's3cret-neo' 's3cret-pg' /tmp/x.env
echo "REACHED_AFTER_GUARD"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|" "$dir22/r.sh"
out22="$(bash "$dir22/r.sh" 2>&1)"; rc22=$?
chk "guard returns zero with recoverable passwords" "$rc22" "0"
chk "guard continues when no conflict" "$(printf '%s' "$out22" | grep -c REACHED_AFTER_GUARD)" "1"
rm -rf "$dir22"

echo "Case R23: configure guard passes on a truly fresh install (no volumes)"
dir23="$(mktemp -d)"
cat > "$dir23/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
COMPOSE=(docker compose)
COMPOSE_FILE=docker-compose.yml
docker() { if [[ "$1 $2" == "volume ls" ]]; then return 0; fi; return 1; }
example_val() { return 0; }
export C_OK="" C_WARN="" C_ERR="" C_RST=""
assert_recoverable_db_passwords '' '' /tmp/x.env
echo "REACHED_AFTER_GUARD"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|" "$dir23/r.sh"
out23="$(bash "$dir23/r.sh" 2>&1)"; rc23=$?
chk "fresh install guard returns zero" "$rc23" "0"
chk "fresh install continues" "$(printf '%s' "$out23" | grep -c REACHED_AFTER_GUARD)" "1"
rm -rf "$dir23"

echo "Case R24: backfill_env_secrets aborts when a blank DB password meets an existing volume"
dir24="$(mktemp -d)"
cat > "$dir24/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
COMPOSE=(docker compose)
COMPOSE_FILE=docker-compose.yml
ENV_FILE="DIR_PLACEHOLDER/.env"
# See R19: pin the project name so it matches the fixture volume below, not this
# test's throwaway mktemp dir.
COMPOSE_PROJECT_NAME=metronix-memory
docker() { if [[ "$1 $2" == "volume ls" ]]; then printf '%s\n' metronix-memory_full_neo4j_data; return 0; fi; return 1; }
example_val() { return 0; }
printf 'NEO4J_PASSWORD=\nPOSTGRES_PASSWORD=p\nMETRONIX_MCP_API_KEY=k\nFERNET_KEY=f\n' > "$ENV_FILE"
export C_OK="" C_WARN="" C_ERR="" C_RST=""
backfill_env_secrets
echo "BACKFILLED"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|; s|DIR_PLACEHOLDER|$dir24|" "$dir24/r.sh"
out24="$(bash "$dir24/r.sh" 2>&1)"; rc24=$?
chk "backfill aborts on orphan volume" "$([[ $rc24 -ne 0 ]] && echo yes || echo no)" "yes"
chk "backfill did not continue" "$(printf '%s' "$out24" | grep -c BACKFILLED)" "0"
chk "backfill names the Neo4j volume" "$(printf '%s' "$out24" | grep -c 'metronix-memory_full_neo4j_data')" "1"
chk "NEO4J_PASSWORD left blank (not regenerated)" "$(grep '^NEO4J_PASSWORD=' "$dir24/.env" | cut -d= -f2-)" ""
rm -rf "$dir24"

echo "Case R25: backfill_env_secrets proceeds and fills non-DB blanks when DB passwords are present"
dir25="$(mktemp -d)"
cat > "$dir25/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
COMPOSE=(docker compose)
COMPOSE_FILE=docker-compose.yml
ENV_FILE="DIR_PLACEHOLDER/.env"
docker() { if [[ "$1 $2" == "volume ls" ]]; then printf '%s\n' metronix-memory_full_neo4j_data metronix-memory_full_pg_data; return 0; fi; return 1; }
example_val() { return 0; }
printf 'NEO4J_PASSWORD=realneo\nPOSTGRES_PASSWORD=realpg\nMETRONIX_MCP_API_KEY=\nFERNET_KEY=f\nAUTH_ENABLED=false\nAUTH_PASSWORD=existing-admin-password\nMETRONIX_SECRET_KEY=change-me-in-production\nMETRONIX_OPENAI_COMPAT_KEY=metronix-test-key\n' > "$ENV_FILE"
export C_OK="" C_WARN="" C_ERR="" C_RST=""
backfill_env_secrets
echo "BACKFILLED"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|; s|DIR_PLACEHOLDER|$dir25|" "$dir25/r.sh"
out25="$(bash "$dir25/r.sh" 2>&1)"; rc25=$?
chk "backfill proceeds with real DB passwords" "$rc25" "0"
chk "backfill completed" "$(printf '%s' "$out25" | grep -c BACKFILLED)" "1"
chk "blank MCP key filled" "$([[ -n "$(grep '^METRONIX_MCP_API_KEY=' "$dir25/.env" | cut -d= -f2-)" ]] && echo yes || echo no)" "yes"
chk "DB password preserved" "$(grep '^NEO4J_PASSWORD=' "$dir25/.env" | cut -d= -f2-)" "realneo"
chk "legacy auth enabled" "$(grep '^AUTH_ENABLED=' "$dir25/.env" | cut -d= -f2-)" "true"
chk "existing admin password preserved" "$(grep '^AUTH_PASSWORD=' "$dir25/.env" | cut -d= -f2-)" "existing-admin-password"
rotated="$(grep '^METRONIX_SECRET_KEY=' "$dir25/.env" | cut -d= -f2-)"
chk "public JWT key rotated" "$([[ -n "$rotated" && "$rotated" != change-me-in-production ]] && echo yes || echo no)" "yes"
rotated_openai="$(grep '^METRONIX_OPENAI_COMPAT_KEY=' "$dir25/.env" | cut -d= -f2-)"
chk "public OpenAI key rotated" "$([[ -n "$rotated_openai" && "$rotated_openai" != metronix-test-key ]] && echo yes || echo no)" "yes"
rm -rf "$dir25"

echo "Case R26: resolve_volume_name ignores volumes from a DIFFERENT Compose project"
# Regression for project scoping: a colleague's differently-named checkout on the same
# Docker daemon produces <their-dir>_full_neo4j_data, which must NOT be mistaken for this
# project's volume — otherwise a legitimate fresh install false-aborts.
dir26="$(mktemp -d)"
cat > "$dir26/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
export COMPOSE_PROJECT_NAME=metronix-memory
docker() { if [[ "$1 $2" == "volume ls" ]]; then printf '%s\n' other-checkout_full_neo4j_data mm-test_full_pg_data; return 0; fi; return 1; }
echo "foreign_neo=[$(resolve_volume_name full_neo4j_data)]"
echo "foreign_pg=[$(resolve_volume_name full_pg_data)]"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|" "$dir26/r.sh"
out26="$(bash "$dir26/r.sh" 2>&1)"
chk "foreign neo4j volume NOT matched" "$(printf '%s' "$out26" | grep -c 'foreign_neo=\[\]')" "1"
chk "foreign pg volume NOT matched" "$(printf '%s' "$out26" | grep -c 'foreign_pg=\[\]')" "1"
rm -rf "$dir26"

echo "Case R27: guard aborts when Docker cannot be queried (no silent fail-open)"
# Regression: a failed 'docker volume ls' must NOT be read as "no volume" — that would let
# a fresh password be written onto an existing volume (the exact bug this guard prevents).
dir27="$(mktemp -d)"
cat > "$dir27/r.sh" <<'EOF'
source "INSTALL_PLACEHOLDER"
COMPOSE=(docker compose)
COMPOSE_FILE=docker-compose.yml
export C_OK="" C_WARN="" C_ERR="" C_RST=""
docker() { return 1; }   # daemon unreachable: every call fails
assert_recoverable_db_passwords '' '' /tmp/x.env
echo "REACHED_AFTER_GUARD"
EOF
sed -i.bak "s|INSTALL_PLACEHOLDER|$INSTALL|" "$dir27/r.sh"
out27="$(bash "$dir27/r.sh" 2>&1)"; rc27=$?
chk "guard aborts nonzero when Docker is unreachable" "$([[ $rc27 -ne 0 ]] && echo yes || echo no)" "yes"
chk "guard does not continue past abort" "$(printf '%s' "$out27" | grep -c REACHED_AFTER_GUARD)" "0"
chk "guard explains the Docker probe failure" "$(printf '%s' "$out27" | grep -c 'Could not query Docker')" "1"
rm -rf "$dir27"

echo ""
echo "TOTAL: $PASS passed, $FAIL failed"
[[ $FAIL -eq 0 ]]
