#!/usr/bin/env bash
# One-time, explicit grant to the selected PHP pool user. Does not restart the hub.
set -euo pipefail
[[ $(id -u) == 0 && $# == 1 && $1 =~ ^[a-z_][a-z0-9_.-]*\$?$ ]] || { echo 'Usage (root): bash install-gui.sh PHP_POOL_USER' >&2; exit 2; }
pool_uid=$(id -u "$1")
command -v python3 >/dev/null
command -v visudo >/dev/null
[[ -f /etc/centrifugo/config.json ]] || { echo 'Install the shared hub first' >&2; exit 1; }
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
install -d -o root -g root -m 755 /usr/local/libexec
install -o root -g root -m 755 "$script_dir/hub-admin.py" /usr/local/libexec/fluxo-relay-hub
rule_file=$(mktemp)
trap 'rm -f "$rule_file"' EXIT
printf '%s ALL=(root) NOPASSWD: /usr/local/libexec/fluxo-relay-hub status, /usr/local/libexec/fluxo-relay-hub repair\n' "$1" > "$rule_file"
visudo -cf "$rule_file"
install -o root -g root -m 440 "$rule_file" "/etc/sudoers.d/fluxo-relay-hub-$pool_uid"
echo 'Hub GUI enabled for the selected PHP pool user; no service restarted.'
