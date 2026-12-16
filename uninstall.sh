#!/usr/bin/env bash
# Remove shortcuts, command and Python env. Keeps config and log unless --all.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$ROOT/bin/dictado" quit 2>/dev/null
if [[ "${XDG_CURRENT_DESKTOP:-}" == *Cinnamon* ]]; then
  S=org.cinnamon.desktop.keybindings
  for id in dictado-es dictado-en dictado-mic; do
    gsettings reset-recursively "$S.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/$id/" 2>/dev/null
  done
  new="$(/usr/bin/python3 -c '
import ast, sys
ids = ast.literal_eval(sys.argv[1].replace("@as ", ""))
print([i for i in ids if not i.startswith("dictado-")])' "$(gsettings get $S custom-list)")"
  gsettings set $S custom-list "$new"
fi
[[ "$(readlink -f "$HOME/.local/bin/dictado")" == "$ROOT/bin/dictado" ]] && rm -f "$HOME/.local/bin/dictado"
rm -rf "$ROOT/.venv"
if [[ "${1:-}" == --all ]]; then
  rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/dictado" "${XDG_STATE_HOME:-$HOME/.local/state}/dictado"
fi
echo "dictado uninstalled."
