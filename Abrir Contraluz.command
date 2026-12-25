#!/bin/zsh
# Arranca Contraluz en este Mac y abre la página. Para pararlo, cierra esta ventana.
cd "${0:A:h}"
puerto="${CONTRALUZ_PUERTO:-52600}"
pagina="http://127.0.0.1:$puerto/"
en_marcha() { [[ "$(curl -s --max-time 1 "${pagina}salud")" == "Contraluz local" ]] }

if en_marcha; then
  open "$pagina"; exit 0
fi
if [[ ! -x .venv/bin/python || ! -x ayudantes/listos/huella ]]; then
  echo "Primero hay que instalar: abre «instalar.command»."; exit 1
fi
( for _ in {1..60}; do sleep 0.5; en_marcha && { open "$pagina"; break }; done ) &
exec .venv/bin/python app/servidor.py
