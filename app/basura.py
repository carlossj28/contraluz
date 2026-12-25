"""Filtro de basura incluido: papeles, capturas y pantallas. Se entrenó sin fotos de personas y no sabe nada de tus gustos.

Son 768 pesos sobre la huella de Apple Vision. Llevan ruido para que no se pueda averiguar qué fotos se usaron: lo explica
herramientas/entrena_basura.py."""
import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

import compania
import huella
import personas

DATA=json.loads((Path(__file__).parent/"basura.json").read_text())
WEIGHTS=np.array(DATA["pesos"])
WRONG=.04   # Error tolerado. Si en tu fototeca se equivoca más, se calla.


@lru_cache(maxsize=50000)
def _score(key):
    return float(huella.read(key)@WEIGHTS)+DATA["sesgo"]


def looks(key):
    """Si la huella parece basura, sin mirar todavía si hay alguien."""
    return huella.file(key).exists() and _score(key)>0


def junk(key):
    """Parece basura y no se ve a nadie: ni Fotos reconoce a una persona ni Apple Vision encuentra una cara o un cuerpo."""
    return looks(key) and not personas.memberships(key) and compania.nobody(key)


def suspects(rows):
    """Fotos que parecen basura y en las que falta comprobar que no sale nadie."""
    ready=set(os.listdir(huella.PRINTS)) if huella.PRINTS.is_dir() else set()
    return [r for r in rows if r["key"]+".npy" in ready and _score(r["key"])>0 and not personas.memberships(r["key"])]


def tally(decisions):
    """De las fotos que ya has votado, cuántas habría marcado y cuántas de esas guardaste."""
    votes=[d.get("firstVote") or d["action"] for key,d in decisions.items() if junk(key)]
    return dict(flagged=sum(v!="revisar" for v in votes),kept=votes.count("guardar"))


def trusted(decisions):
    """Empieza con el crédito de 33 fotos y un error. A partir de ahí mandan tus votos."""
    votes=tally(decisions)
    return (votes["kept"]+1)/(votes["flagged"]+33)<=WRONG
