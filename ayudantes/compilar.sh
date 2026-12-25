#!/bin/zsh
# Compila y firma en este Mac la app que lee Fotos y las dos utilidades de Apple Vision. Deja el resultado en ayudantes/listos.
set -eu
setopt no_bg_nice
cd "${0:A:h}"
command -v swiftc >/dev/null || { echo 'Faltan las herramientas de Apple. Instálalas con: xcode-select --install'; exit 1 }
app="listos/Contraluz Fotos.app"
opciones=(-O -target arm64-apple-macos14.0)
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
swiftc $opciones fotos/*.swift -o "$app/Contents/MacOS/Contraluz Fotos" & tareas=($!)
swiftc $opciones vision/*.swift huella/*.swift -o listos/huella & tareas+=($!)
swiftc $opciones vision/*.swift cuerpos/*.swift -o listos/cuerpos & tareas+=($!)
for tarea in $tareas; do wait $tarea; done
cp fotos/Info.plist "$app/Contents/"
cp mapa.json "$app/Contents/Resources/"
codesign --force --sign - "$app"
echo 'Ayudantes compilados.'
