#!/usr/bin/env bash
# Quita atajos, comando y entorno. Conserva la configuración salvo con --todo.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$ROOT/bin/dictado" salir 2>/dev/null
if [[ "${XDG_CURRENT_DESKTOP:-}" == *Cinnamon* ]]; then
  S=org.cinnamon.desktop.keybindings
  for id in dictado-es dictado-en dictado-mic; do
    gsettings reset-recursively "$S.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/$id/" 2>/dev/null
  done
  nueva="$(/usr/bin/python3 -c '
import ast, sys
l = ast.literal_eval(sys.argv[1].replace("@as ", ""))
print([x for x in l if not x.startswith("dictado-")])' "$(gsettings get $S custom-list)")"
  gsettings set $S custom-list "$nueva"
fi
[[ "$(readlink -f "$HOME/.local/bin/dictado")" == "$ROOT/bin/dictado" ]] && rm -f "$HOME/.local/bin/dictado"
rm -rf "$ROOT/.venv"
[[ "${1:-}" == --todo ]] && rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/dictado" "${XDG_STATE_HOME:-$HOME/.local/state}/dictado"
echo "dictado desinstalado."
