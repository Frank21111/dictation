#!/usr/bin/env bash
# Instala dictado desde este repo: entorno Python, configuración, comando y atajos.
#   ./install.sh               instalación interactiva
#   ./install.sh --sin-atajos  no toca los atajos de teclado
#   ./install.sh --corrector   activa el corrector y descarga su modelo sin preguntar
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/dictado"
ATAJOS=1; CORRECTOR=""
for a in "$@"; do case "$a" in --sin-atajos) ATAJOS=0;; --corrector) CORRECTOR=si;; esac; done

ok()   { printf '  \e[32m✓\e[0m %s\n' "$1"; }
warn() { printf '  \e[33m!\e[0m %s\n' "$1"; }
die()  { printf '  \e[31m✗\e[0m %s\n' "$1"; exit 1; }

echo "== Requisitos"
[[ "${XDG_SESSION_TYPE:-x11}" == wayland ]] && die "Wayland no está soportado todavía (xdotool necesita X11)."
falta=()
for c in xdotool parec pactl; do command -v "$c" >/dev/null || falta+=("$c"); done
/usr/bin/python3 -c 'import gi; gi.require_version("Gtk","3.0")' 2>/dev/null || falta+=("python3-gi (GTK 3)")
if ((${#falta[@]})); then
  die "Falta: ${falta[*]}. En Debian/Ubuntu/Mint: sudo apt install xdotool pulseaudio-utils python3-gi gir1.2-gtk-3.0"
fi
ok "xdotool, parec, pactl y GTK"
command -v uv >/dev/null || die "Falta uv: https://docs.astral.sh/uv/ (curl -LsSf https://astral.sh/uv/install.sh | sh)"

echo "== Entorno Python"
extra=""
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then extra="[cuda]"; ok "GPU NVIDIA detectada"; else warn "sin GPU NVIDIA: se usará CPU (más lento)"; fi
uv venv -q --allow-existing -p 3.12 "$ROOT/.venv"
uv pip install -q -p "$ROOT/.venv" -e "$ROOT$extra"
ok "dependencias instaladas en .venv"

echo "== Configuración"
mkdir -p "$CFG_DIR"
if [[ -f "$CFG_DIR/config.toml" ]]; then ok "se conserva $CFG_DIR/config.toml"
else
  cp "$ROOT/config.example.toml" "$CFG_DIR/config.toml"
  [[ -z "$extra" ]] && sed -i 's/^dispositivo = "cuda"/dispositivo = "cpu"/; s/^precision = "float16"/precision = "int8"/; s/^nombre = "large-v3-turbo"/nombre = "small"/' "$CFG_DIR/config.toml"
  ok "creada $CFG_DIR/config.toml"
fi

echo "== Comando"
mkdir -p "$HOME/.local/bin"
ln -sf "$ROOT/bin/dictado" "$HOME/.local/bin/dictado"
ok "~/.local/bin/dictado"

echo "== Corrector (opcional)"
if [[ -z "$CORRECTOR" && -t 0 ]]; then
  read -rp "  ¿Activar el corrector con un LLM local (Ollama, ~5 GB)? [s/N] " r; [[ "$r" =~ ^[sSyY] ]] && CORRECTOR=si
fi
if [[ "$CORRECTOR" == si ]]; then
  command -v ollama >/dev/null || die "Falta Ollama: https://ollama.com/download"
  modelo="$(sed -n 's/^modelo = "\(.*\)"/\1/p' "$CFG_DIR/config.toml" | tail -1)"; modelo="${modelo:-qwen2.5:7b}"
  ollama pull "$modelo"
  sed -i '/^\[corrector\]/,/^\[/ s/^activo = false/activo = true/' "$CFG_DIR/config.toml"
  ok "corrector activo con $modelo"
else ok "corrector desactivado (se activa en config.toml, sección [corrector])"; fi

echo "== Atajos"
if ((ATAJOS)) && [[ "${XDG_CURRENT_DESKTOP:-}" == *Cinnamon* ]]; then
  S=org.cinnamon.desktop.keybindings
  base=/org/cinnamon/desktop/keybindings/custom-keybindings
  def() {  # id nombre comando tecla
    local P="$S.custom-keybinding:$base/$1/"
    gsettings set "$P" name "$2"; gsettings set "$P" command "$3"; gsettings set "$P" binding "['$4']"
  }
  def dictado-es  "Dictado: español"           "$HOME/.local/bin/dictado es"  "Pause"
  def dictado-en  "Dictado: inglés"            "$HOME/.local/bin/dictado en"  "Scroll_Lock"
  def dictado-mic "Dictado: cambiar micrófono" "$HOME/.local/bin/dictado mic" "<Shift>Pause"
  lista="$(gsettings get $S custom-list)"
  nueva="$(/usr/bin/python3 -c '
import ast, sys
l = ast.literal_eval(sys.argv[1].replace("@as ", ""))
l += [x for x in ("dictado-es", "dictado-en", "dictado-mic") if x not in l]
print(l)' "$lista")"
  gsettings set $S custom-list "$nueva"
  ok "Pause = español · Scroll Lock = inglés · Shift+Pause = micrófono"
else
  warn "atajos no configurados. Asigná en tu escritorio: 'dictado es', 'dictado en' y 'dictado mic' (ver README)"
fi

echo; echo "Listo. Apretá Pause y hablá. 'dictado status' muestra el estado; 'dictado log' el registro."
