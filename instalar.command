#!/bin/zsh
# Prepara Contraluz: entorno de Python propio y los tres ayudantes de Swift. No toca nada fuera de esta carpeta.
set -e
cd "${0:A:h}"

if [[ "$(uname -m)" != arm64 ]]; then
  echo "Contraluz necesita un Mac con Apple Silicon (M1 o posterior)."; exit 1
fi
if ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "Faltan las herramientas de línea de comandos de Xcode. Instálalas con:  xcode-select --install"; exit 1
fi

python=""
for candidate in "${CONTRALUZ_PYTHON:-}" python3.12 python3.13 python3.14 python3; do
  if [[ -n "$candidate" ]] && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
    python="$candidate"; break
  fi
done
if [[ -z "$python" ]]; then
  echo "Contraluz necesita Python 3.12 o posterior: https://www.python.org/downloads/macos/"; exit 1
fi

echo "1/2 · Instalando las bibliotecas de Python en .venv…"
[[ -x .venv/bin/python ]] || "$python" -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
for extra in "$@"; do   # ./instalar.command caras gemma
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r "requirements-$extra.txt"
done

echo "2/2 · Compilando los ayudantes…"
zsh ayudantes/compilar.sh
echo
echo "Listo. Abre «Abrir Contraluz.command»."
