"""Repasa lo que se publicaría de esta carpeta y avisa de datos personales. No sube ni cambia nada.

Uso: python3 herramientas/repaso.py [nombres.txt]

Mira solo lo que deja pasar .gitignore. Busca rutas y correos, claves de servicios, identificadores de fotos, coordenadas,
imágenes, modelos y archivos de datos. También tu usuario, tu nombre en este Mac y los nombres que hayas puesto en
Personas. En nombres.txt puedes añadir otras palabras, una por línea. Guárdalo fuera de esta carpeta."""
import getpass
import hashlib
import json
import os
import pwd
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CODE={".py",".js",".css",".html",".swift",".sh",".command",".plist",".md",".txt",".gitignore","LICENSE"}
DATA={"app/basura.json":8,"ayudantes/mapa.json":6100}   # Los únicos archivos de datos y su tamaño máximo en KB.
# Las imágenes del README, dibujadas para él. Si cambias una, mírala y apunta aquí el principio de su sha256.
IMAGES={"docs/portada-en.jpg":"7ea228a19b26dffe",
        "docs/portada.jpg":"c03ab5433916c0c6",
        "docs/votar.gif":"4838011a16442c51"}
PATTERNS={
    "ruta de una carpeta personal":r"(?:/Users|/home)/(?!\W|<)[\w.-]+|[A-Z]:\\Users\\\w+|/private/(?:tmp|var)/\w+",
    "correo":r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}",
    "clave o contraseña":r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|hf_\w{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[\w-]{10,})|-----BEGIN [A-Z ]*PRIVATE KEY",
    "identificador de foto":r"\b[0-9a-f]{64}\b(?!.*\.onnx)|\b[0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12}\b",
    "coordenadas exactas":r"(?<![\d.])-?[1-8]?\d\.\d{4,}\s*,\s*-?1?\d?\d\.\d{4,}",
    "teléfono":r"(?<![\w.])(?:\+\d{2}[ .-]?)?[6789]\d{2}[ .-]\d{3}[ .-]\d{3}(?![\w.])",
}


def git(*args):
    return subprocess.run(["git",*args],cwd=ROOT,check=True,capture_output=True).stdout


def published():
    """Lo que subiría git con el .gitignore de esta carpeta. Usa un repositorio vacío y temporal: aquí no crea ninguno."""
    with tempfile.TemporaryDirectory() as empty:
        git("init","-q","--bare",empty)
        out=git("--git-dir",empty,"--work-tree",str(ROOT),"ls-files","-z","--others","--exclude-per-directory=.gitignore")
    if (ROOT/".git").exists():
        out+=git("ls-files","-z")   # También lo que se añadió a la fuerza, saltándose .gitignore.
    return sorted({os.fsdecode(f) for f in out.split(b"\0") if f and (ROOT/os.fsdecode(f)).is_file()})


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFKD",text) if not unicodedata.combining(c)).casefold()


def private_words(extra=None):
    """Tu usuario, tu nombre y los de tu gente: se leen de este Mac y no se guardan en ningún sitio."""
    words={getpass.getuser(),*re.findall(r"\w+",pwd.getpwuid(os.getuid()).pw_gecos)}
    profile=ROOT/"datos"/"memoria"/"perfil.json"
    if profile.exists():
        words|={n.lstrip("@") for n in json.loads(profile.read_text()).get("identities",{}).values()}-{"yo","mi pareja"}
    if extra:
        words|=set(Path(extra).read_text().splitlines())
    return {plain(w.strip()) for w in words if len(w.strip())>2}


def problems(name,words):
    file=ROOT/name
    raw=file.read_bytes()
    if name in IMAGES:
        if hashlib.sha256(raw).hexdigest()[:16]!=IMAGES[name]:
            yield 0,"imagen distinta de la revisada",f"{len(raw)//1024} KB"
        return
    if name in DATA:
        if len(raw)>DATA[name]*1024:
            yield 0,"archivo de datos más grande de lo previsto",f"{len(raw)//1024} KB"
    elif (file.suffix or file.name) not in CODE:
        yield 0,"archivo que no es código ni documentación",file.suffix or "sin extensión"
        return
    try:
        text=raw.decode()
    except UnicodeDecodeError:
        yield 0,"archivo binario",f"{len(raw)//1024} KB"
        return
    wanted=re.compile(r"\b(?:"+"|".join(map(re.escape,sorted(words,key=len,reverse=True)))+r")\b") if words else None
    for n,line in enumerate(text.splitlines(),1):
        for what,pattern in PATTERNS.items():
            if name in DATA and what=="coordenadas exactas":
                continue   # Son pesos del filtro y fronteras de países.
            for found in re.finditer(pattern,line):
                yield n,what,found[0][:60]
        for found in wanted.finditer(plain(line)) if wanted else ():
            yield n,"palabra privada",found[0]


def main():
    words=private_words(*sys.argv[1:2])
    files=published()
    total=0
    print("Se publicaría:")
    for name in files:
        print(f"  {(ROOT/name).stat().st_size/1024:8.1f} KB  {name}")
        for line,what,found in problems(name,words):
            total+=1
            print(f"      ¡OJO! línea {line}: {what}: {found}")
    print(f"\n{len(files)} archivos, {sum((ROOT/f).stat().st_size for f in files)/1e6:.1f} MB. Buscadas {len(words)} palabras privadas.")
    print(f"Avisos: {total}. Míralos antes de publicar." if total else "Limpio: ni rutas, ni correos, ni claves, ni fotos, ni datos, ni nombres.")
    return bool(total)


if __name__=="__main__":
    sys.exit(main())
