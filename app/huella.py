"""Huella visual local (Apple Vision): 768 números que resumen una foto. No descarga ni envía nada."""
import base64
import os
import subprocess
from functools import lru_cache
from threading import Lock

import numpy as np

from biblioteca import TOOLS, WORK, derived, path, photos

REVISION=2  # Fija: huellas de revisiones distintas no son comparables.
TOOL=TOOLS/"huella"
PRINTS=WORK/"huellas"/f"vision-{REVISION}"
lock=Lock()


def file(key):
    return PRINTS/(key+".npy")


def measure(sources):
    """Huella de cada imagen que se pueda leer, con norma 1."""
    result=subprocess.run([str(TOOL),str(REVISION),*map(str,sources)],capture_output=True,text=True,timeout=300)
    found={}
    for line in result.stdout.splitlines():
        name,_,data=line.partition("\t")
        vector=np.frombuffer(base64.b64decode(data),dtype="<f4")
        size=np.linalg.norm(vector)
        if np.isfinite(size) and size>0:
            found[name]=vector/size
    return found


def ensure(rows,limit=200):
    """Calcula las huellas que falten de las fotos que ya tienen miniatura. Devuelve cuántas ha creado."""
    if not TOOL.exists():
        return 0
    with lock:
        ready={p.stem for p in PRINTS.glob("*.npy")} if PRINTS.is_dir() else set()
        sources={}
        for row in rows:
            if row["key"] not in ready and path(row).exists():
                sources[str(path(row))]=row["key"]
                if len(sources)==limit:
                    break
        if not sources:
            return 0
        found=measure(sources)
        PRINTS.mkdir(mode=0o700,parents=True,exist_ok=True)
        for name,vector in found.items():
            temp=PRINTS/(sources[name]+f".{os.getpid()}.tmp")
            with temp.open("wb") as out:
                np.save(out,vector)
            temp.replace(file(sources[name]))
        return len(found)


@lru_cache(maxsize=30000)
def _read(key):
    return np.load(file(key),allow_pickle=False)


def read(key):
    # Solo se memorizan huellas existentes: las que faltan pueden llegar después.
    return _read(key) if file(key).exists() else None


@derived()
def dates():
    return {r["key"]:r["date"] for r in photos()}


def sessions(keys):
    """Agrupa fotos con menos de una hora entre ellas, para no evaluar una toma con su gemela."""
    when=np.array([dates().get(k,0) for k in keys])
    order=np.argsort(when,kind="stable")
    groups=np.zeros(len(keys),int)
    groups[order]=np.concatenate([[0],np.cumsum(np.diff(when[order])>3600)])
    return groups
