#!/usr/bin/env bash
# Exercise existing-entry paths without real agent configs, CLI binaries or Docker.
set -euo pipefail
INSTALL="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/install.sh"
sandbox="$(mktemp -d)"
trap 'rm -rf "$sandbox"' EXIT
export HOME="$sandbox/home"
mkdir -p "$HOME/.hermes" "$HOME/.codex"
printf 'custom hermes config\n' > "$HOME/.hermes/config.yaml"
printf 'custom codex config\n' > "$HOME/.codex/config.toml"
printf '{"mcpServers":{}}\n' > "$HOME/.claude.json"
cd "$sandbox"
# shellcheck disable=SC1090
source "$INSTALL"
ASSUME_YES=true
CONNECT_HERMES=true
NO_CONNECT=false
AGENT_CONN_RESOLVED=1
H_KEY=mtk_current
H_URL=http://localhost:8000/mcp
H_WS=MTRNIX
H_AGENT=existing-agent

yq_available() { return 0; }
yq_needs_docker() { return 1; }
yq_read() { printf '%s\n' "$HEADER"; }
toml_read() { printf '%s\n' "$HEADER"; }
merge_hermes_config() { return 1; }
merge_codex_config() { return 1; }
claude_code_present() { return 0; }
claude_mcp_exists() { return 0; }
claude_cli_available() { [[ "${CLI_PRESENT:-false}" == true ]]; }
jq_available() { return 0; }
jq_read() { printf '%s\n' "$HEADER"; }
codex_present() { return 0; }
codex_cli_available() { return 1; }
write_hermes_prompt_dir() { echo "GUIDE"; }
write_claude_prompt_dir() { echo "GUIDE"; }
write_codex_prompt_dir() { echo "GUIDE"; }

check_warning() {
  local client="$1" output="$2"
  grep -q "$client: existing Metronix MCP credential differs or could not be verified" <<< "$output"
  grep -q 'METRONIX_AGENT_KEY' <<< "$output"
  grep -q 'scripts/provision_agent.sh' <<< "$output"
  grep -q 'GUIDE' <<< "$output"
  if grep -qE 'Wired Metronix|Bearer legacy-secret|Bearer mtk_current' <<< "$output"; then
    echo "FAIL: $client claimed success or printed credentials" >&2
    return 1
  fi
}

HEADER='Bearer legacy-secret'
check_warning Hermes "$(connect_hermes 2>&1)"
check_warning 'Claude Code' "$(connect_claude_code 2>&1)"
check_warning Codex "$(connect_codex 2>&1)"
[[ "$(cat "$HOME/.hermes/config.yaml")" == 'custom hermes config' ]]
[[ "$(cat "$HOME/.codex/config.toml")" == 'custom codex config' ]]
[[ "$(cat "$HOME/.claude.json")" == '{"mcpServers":{}}' ]]

# The CLI can hide credentials or select a project/local entry.
CLI_PRESENT=true
HEADER='Bearer mtk_current'
check_warning 'Claude Code' "$(connect_claude_code 2>&1)"

# Current entries do not trigger a stale-credential warning on readable paths.
CLI_PRESENT=false
for connect in connect_hermes connect_claude_code connect_codex; do
  output="$($connect 2>&1)"
  grep -q 'current key' <<< "$output"
  if grep -q 'credential differs' <<< "$output"; then
    echo "FAIL: unexpected warning for $connect" >&2
    exit 1
  fi
done

# The warning points to Prompt 1, so that prompt has to replace a stale key in an
# existing entry instead of stopping at "the URL is correct", and must not send
# the agent to the shared key that the authenticated deployment rejects.
REPO="$(dirname "$INSTALL")"
for template in docs/integrations/hermes/prompt-1-install.md \
                docs/integrations/claude-code/prompt-1-install.md \
                docs/integrations/codex/prompt-1-install.md prompts.md; do
  fill_template "$REPO/$template" "$sandbox/prompt.md"
  # Compare on one line: the Markdown source is hard-wrapped.
  prompt="$(tr -s '[:space:]' ' ' < "$sandbox/prompt.md")"
  for expected in 'Bearer mtk_current' 'can still hold the rejected shared key' \
                  'METRONIX_AGENT_KEY' 'Do NOT take the legacy METRONIX_MCP_API_KEY value from .env'; do
    if ! grep -qF "$expected" <<< "$prompt"; then
      echo "FAIL: $template lacks: $expected" >&2
      exit 1
    fi
  done
  if grep -qF 'with the correct URL, just verify it' <<< "$prompt"; then
    echo "FAIL: $template keeps an existing entry without checking its key" >&2
    exit 1
  fi
done
echo "PASS: legacy agent credential warnings, current credentials, config preservation and Prompt 1 repair"
