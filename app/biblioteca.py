"""Carpetas de Contraluz y lista de fotos. De cada foto se guarda su identificador, la fecha y la ráfaga."""
import json
import os
import random
import subprocess
from functools import lru_cache
from pathlib import Path
from threading import Lock, get_ident

ROOT=Path(__file__).resolve().parents[1]
WORK=Path(os.environ.get("CONTRALUZ_DATOS") or ROOT/"datos").expanduser().resolve()
PHOTOS=WORK/"fototeca"             # Lista de fotos, miniaturas y estado.
STORE=WORK/"memoria"               # Tus votos y criterios.
MODELS=WORK/"modelos"              # Modelos opcionales que descargas tú.
TOOLS=ROOT/"ayudantes"/"listos"
APP=TOOLS/"Contraluz Fotos.app"    # La única parte con permiso para leer Fotos.
MANIFEST=PHOTOS/"lotes.json"
FIRST=200                          # Primeros votos, al azar: así el modelo aprende de toda la fototeca y se mide sin trampa.
lock=Lock()
remembered=[]


def derived(size=1):
    """Memoriza lo que depende de la lista de fotos o de lo que Fotos sabe de ellas. forget() lo olvida cuando cambia."""
    def wrap(fn):
        cached=lru_cache(maxsize=size)(fn)
        remembered.append(cached)
        return cached
    return wrap


def forget():
    for cached in remembered:
        cached.cache_clear()


def write(file,content):
    """Escribe de una vez: quien lea mientras tanto ve la versión anterior o la nueva, nunca media."""
    file.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    temp=file.with_name(f"{file.name}.{os.getpid()}-{get_ident()}.tmp")
    temp.write_bytes(content if isinstance(content,bytes) else content.encode())
    temp.replace(file)


def write_json(file,data):
    write(file,json.dumps(data,ensure_ascii=False))


def read_json(file,default=None):
    return json.loads(file.read_text()) if file.exists() else default


@derived()
def photos():
    """Todas las fotos, en el orden al azar en el que se apuntaron. Vacía hasta que se conecta con Fotos."""
    return read_json(MANIFEST,[])


def path(row):
    return PHOTOS/(row["key"]+".jpg")


def helper(*order,front=False,timeout=240):
    """Pide algo a Contraluz Fotos y espera a que termine. Con `front` sale delante, por si tiene que preguntarte algo."""
    if not APP.is_dir():
        raise FileNotFoundError("Falta compilar los ayudantes: abre instalar.command.")
    PHOTOS.mkdir(mode=0o700,parents=True,exist_ok=True)
    subprocess.run(["open",*([] if front else ["-g"]),"-W","-n",str(APP),"--args",str(WORK),*order],check=True,timeout=timeout)


def prepare(rows):
    """Pide a Fotos las miniaturas que falten."""
    with lock:
        ids=[r["id"] for r in rows if not path(r).is_file()]
        if ids:
            helper("miniaturas",*ids)


def enlist():
    """Apunta las fotos nuevas del inventario detrás de las que ya estaban, para no mover ninguna de sitio."""
    found=read_json(PHOTOS/"inventory.json")["assets"]
    here={r["key"] for r in found}
    rows=[dict(r) for r in photos()]
    known={r["key"] for r in rows}
    for r in rows:
        if r["key"] in here:
            r.pop("gone",None)
        else:
            r["gone"]=True  # Borrada u oculta en Fotos: deja de proponerse, pero su voto se conserva.
    fresh=[r for r in found if r["key"] not in known]
    random.SystemRandom().shuffle(fresh)
    write_json(MANIFEST,rows+fresh)
    forget()
    return len(fresh)
