"""Qué foto toca y, en un proceso aparte, el trabajo de Gemma. Sin Gemma este proceso no arranca y la app funciona igual."""
import fcntl
import os
import time

import compania
import personas
import profesor
from biblioteca import FIRST, MANIFEST, PHOTOS, STORE, forget, path, photos, prepare, read_json, write_json

STATE=STORE/"perfil.json"
PAUSE=PHOTOS/"pausa"
REPORT=PHOTOS/"estado.json"
ORDER=PHOTOS/"orden"                        # Orden de las fotos sin votar.
FILTER_ORDER=PHOTOS/"orden-filtro"          # Orden dentro de un filtro: aparte del general.
ORDERS=("fecha","reciente","azar")
FILTER_ORDERS=("fecha","reciente","nota")
AHEAD=30                                    # Margen con quien está votando: Gemma prepara una foto mientras se votan dos o más.


def _choice(file,allowed):
    try:
        value=file.read_text().strip()
    except (OSError,UnicodeError):
        return allowed[0]
    return value if value in allowed else allowed[0]


def order():
    return _choice(ORDER,ORDERS)


def filter_order():
    return _choice(FILTER_ORDER,FILTER_ORDERS)


def first_votes(rows,decisions):
    """Primeros votos hechos, como mucho FIRST. Los de un filtro no cuentan: esas fotos las elige el modelo."""
    return min(FIRST,sum(r["key"] in decisions and not decisions[r["key"]].get("filtro") for r in rows))


def mode(rows,decisions):
    """Los primeros votos van al azar; después, en el orden que elijas."""
    return "azar" if first_votes(rows,decisions)<FIRST else order()


def upcoming(rows,decisions,mode):
    """Las fotos sin votar con su posición, en el orden en que toca verlas."""
    left=[(i,r) for i,r in enumerate(rows) if r["key"] not in decisions and not r.get("gone")]
    sign={"fecha":1,"reciente":-1,"azar":0}[mode]
    return sorted(left,key=lambda x:(sign*x[1]["date"],x[0]))


skipped=set()


def attend():
    """Antes de seguir, Gemma mira si va con alguien quien tenga un criterio «a solas». Son pocas fotos y evitan descartes equivocados."""
    while not PAUSE.exists():
        profile=read_json(STATE)
        batch=[r for r in personas.to_count(profile) if r["key"] not in skipped][:25] if profile else []
        if not batch:
            return
        try:
            if any(not path(r).is_file() for r in batch):
                prepare(batch)
            compania.measure(batch)
        except Exception as exc:
            print("Compañía:",type(exc).__name__,flush=True)
        left={r["key"] for r in personas.to_count(profile)}  # Si ya se ve a alguien de su tamaño, no hace falta preguntar.
        for row in batch:
            if PAUSE.exists():
                return
            skipped.add(row["key"])  # Una foto que falle no se repite en bucle.
            if row["key"] not in left or compania.company(row["key"]).exists() or not path(row).is_file():
                continue
            try:
                compania.answer(row["key"],profesor.accompanied(path(row)))
            except Exception as exc:
                print("Compañía:",type(exc).__name__,flush=True)


def turn(rows):
    """Sin votar, en el orden en que se van a ver. Mientras se vota, Gemma va por delante. Lo ya votado, al final."""
    votes=read_json(STATE,{"decisions":{}})["decisions"]
    left=[r for _,r in upcoming(rows,votes,mode(rows,votes))]
    if STATE.exists() and time.time()-STATE.stat().st_mtime<120:
        left=left[AHEAD:]+left[:AHEAD]
    return left+[r for r in rows if r["key"] in votes]


def described(row):
    return profesor.cache_file(row["key"]).exists()


def run(retry=True):
    os.umask(0o077)
    if not profesor.available() or not photos():
        return
    with (PHOTOS/"worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        listed=MANIFEST.stat().st_mtime_ns
        rows=photos()
        state=dict(total=len(rows),done=sum(map(described,rows)),errors=0,active=True)
        tried=set()
        attend()
        while not PAUSE.exists():
            # Tandas cortas: el orden puede cambiar y quien vota avanza.
            batch=[r for r in turn(rows) if r["key"] not in tried and not described(r)][:10]
            if not batch:
                break
            tried.update(r["key"] for r in batch)
            try:
                prepare(batch)
            except Exception as exc:
                print("Miniaturas:",type(exc).__name__,flush=True)
            for row in batch:
                if PAUSE.exists():
                    break
                attend()
                try:
                    profesor.review(path(row).read_bytes(),key=row["key"])
                    state["done"]+=1
                except Exception as exc:
                    state["errors"]+=1
                    print(state["errors"],type(exc).__name__,flush=True)
                write_json(REPORT,state)
        state["active"]=False
        write_json(REPORT,state)
    if PAUSE.exists():
        return
    if MANIFEST.stat().st_mtime_ns!=listed:  # Han llegado fotos nuevas mientras tanto.
        forget()
        run()
    elif state["errors"] and retry:
        run(False)


if __name__=="__main__":
    run()
