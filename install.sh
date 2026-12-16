#!/usr/bin/env bash
# Install dictado from this checkout: Python env, config, command and keyboard shortcuts.
#   ./install.sh                 interactive install
#   ./install.sh --no-shortcuts  leave keyboard shortcuts alone
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/dictado"
SHORTCUTS=1
for a in "$@"; do case "$a" in --no-shortcuts) SHORTCUTS=0 ;; esac; done

ok()   { printf '  \e[32m✓\e[0m %s\n' "$1"; }
warn() { printf '  \e[33m!\e[0m %s\n' "$1"; }
die()  { printf '  \e[31m✗\e[0m %s\n' "$1"; exit 1; }

echo "== Requirements"
[[ "${XDG_SESSION_TYPE:-x11}" == wayland ]] && die "Wayland is not supported yet (typing relies on xdotool/X11)."
missing=()
for c in xdotool parec pactl; do command -v "$c" >/dev/null || missing+=("$c"); done
/usr/bin/python3 -c 'import gi; gi.require_version("Gtk", "3.0")' 2>/dev/null || missing+=("python3-gi (GTK 3)")
((${#missing[@]})) && die "Missing: ${missing[*]}. On Debian/Ubuntu/Mint: sudo apt install xdotool pulseaudio-utils python3-gi gir1.2-gtk-3.0"
ok "xdotool, parec, pactl and GTK"
command -v uv >/dev/null || die "Missing uv: https://docs.astral.sh/uv/"

echo "== Python environment"
extra=""
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then extra="[cuda]"; ok "NVIDIA GPU found"
else warn "no NVIDIA GPU: running on CPU (slower)"; fi
uv venv -q --allow-existing -p 3.12 "$ROOT/.venv"
uv pip install -q -p "$ROOT/.venv" -e "$ROOT$extra"
ok "dependencies installed in .venv"

echo "== Configuration"
mkdir -p "$CFG_DIR"
if [[ -f "$CFG_DIR/config.toml" ]]; then
  ok "keeping $CFG_DIR/config.toml"
else
  cp "$ROOT/config.example.toml" "$CFG_DIR/config.toml"
  if [[ -z "$extra" ]]; then
    sed -i 's/^name = "large-v3-turbo"/name = "small"/; s/^device = "cuda"/device = "cpu"/; s/^compute_type = "float16"/compute_type = "int8"/' "$CFG_DIR/config.toml"
  fi
  ok "created $CFG_DIR/config.toml"
fi
"$ROOT/bin/dictado" status >/dev/null || die "config check failed (see message above)"

echo "== Command"
mkdir -p "$HOME/.local/bin"
ln -sf "$ROOT/bin/dictado" "$HOME/.local/bin/dictado"
ok "~/.local/bin/dictado"

echo "== Shortcuts"
if ((SHORTCUTS)) && [[ "${XDG_CURRENT_DESKTOP:-}" == *Cinnamon* ]]; then
  S=org.cinnamon.desktop.keybindings
  base=/org/cinnamon/desktop/keybindings/custom-keybindings
  bind() {  # id name command key
    local P="$S.custom-keybinding:$base/$1/"
    gsettings set "$P" name "$2"; gsettings set "$P" command "$3"; gsettings set "$P" binding "['$4']"
  }
  bind dictado-es  "dictado: Spanish"           "$HOME/.local/bin/dictado es"  "Pause"
  bind dictado-en  "dictado: English"           "$HOME/.local/bin/dictado en"  "Scroll_Lock"
  bind dictado-mic "dictado: switch microphone" "$HOME/.local/bin/dictado mic" "<Shift>Pause"
  list="$(gsettings get $S custom-list)"
  new="$(/usr/bin/python3 -c '
import ast, sys
ids = ast.literal_eval(sys.argv[1].replace("@as ", ""))
ids += [i for i in ("dictado-es", "dictado-en", "dictado-mic") if i not in ids]
print(ids)' "$list")"
  # Cinnamon only re-reads custom shortcuts when the list changes: drop ours and re-add
  # them, so updated commands take effect without logging out.
  gsettings set $S custom-list "$(/usr/bin/python3 -c '
import ast, sys
print([i for i in ast.literal_eval(sys.argv[1].replace("@as ", "")) if not i.startswith("dictado-")])' "$new")"
  sleep 0.5
  gsettings set $S custom-list "$new"
  ok "Pause = Spanish · Scroll Lock = English · Shift+Pause = microphone"
else
  warn "shortcuts not set. Bind these in your desktop settings: 'dictado es', 'dictado en', 'dictado mic'"
fi

echo; echo "Done. Press Pause and speak. 'dictado status' shows the state; 'dictado log' the log."
