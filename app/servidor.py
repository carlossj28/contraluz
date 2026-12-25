"""Contraluz en 127.0.0.1: la página, tus votos y el trabajo de fondo. Nada sale de este Mac."""
import asyncio
import copy
import io
import os
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from threading import Lock, Thread
from typing import Literal
from zoneinfo import ZoneInfoNotFoundError

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError, field_validator

import aprendizaje
import basura
import cola
import compania
import criterio
import huella
import motor
import personas
import profesor
import rostros
import viajes
from biblioteca import FIRST, PHOTOS, WORK, derived, enlist, forget, helper, path, photos, prepare, read_json, write, write_json
from contexto import ME, alone_person, without_person

HERE=Path(__file__).parent
PORT=int(os.environ.get("CONTRALUZ_PUERTO") or 52600)
HOST=f"127.0.0.1:{PORT}"
STATE=cola.STATE
RETRY=600           # Segundos antes de volver a pedir a Fotos lo que no pudo dar: suele estar solo en iCloud.
LATER=86400         # Lo mismo para las que aún no tocan: así no se piden sin parar.
unavailable={}      # Foto -> momento a partir del cual se reintenta.
Action=Literal["guardar","descartar","revisar"]
worker=ThreadPoolExecutor(max_workers=1)   # Los modelos grandes, de uno en uno.
failed_notes=set()
searched=set()
prediction_lock=asyncio.Lock()


# --- Conexión con Fotos ---

connection=dict(state="",message="")
connecting=Lock()


def connect(choose=False):
    """Pide permiso, apunta las fotos y lee de Fotos los lugares y las personas. Vale también para buscar fotos nuevas."""
    def say(state,message):
        connection.update(state=state,message=message)
    if not connecting.acquire(blocking=False):
        return
    try:
        say("working","Leyendo la lista de fotos. Si el Mac te pregunta, permite el acceso completo a Fotos.")
        listing=PHOTOS/"inventory.json"
        listing.unlink(missing_ok=True)
        helper("inventario",front=True,timeout=900)
        if read_json(listing,{}).get("status") not in (3,4):  # Ni acceso completo ni limitado.
            return say("error","Contraluz no tiene permiso para leer Fotos. Dáselo en Ajustes del Sistema → Privacidad y seguridad → Fotos → Contraluz Fotos y vuelve a intentarlo.")
        fresh=enlist()
        listing.unlink(missing_ok=True)
        if not photos():
            return say("error","Fotos no ha dado ninguna imagen.")
        for order,message in ((["destinos"],"Leyendo de qué país es cada foto…"),
                              (["personas","elegir"] if choose else ["personas"],"Leyendo los grupos de personas de Fotos…")):
            say("working",message)
            helper(*order,front=choose,timeout=900)
            forget()
        launch()
        say("ok",f"{fresh:,} fotos nuevas.".replace(",",".") if fresh else "No hay fotos nuevas.")
    except FileNotFoundError as error:
        say("error",str(error))
    except Exception as error:
        print("Conexión con Fotos:",type(error).__name__,flush=True)
        say("error","No he podido leer Fotos. Vuelve a intentarlo.")
    finally:
        connecting.release()


# --- Trabajo de fondo ---

async def process_comments():
    # Una sola cola para Gemma. Nunca escribe el perfil que está usando quien vota.
    while True:
        candidates=aprendizaje.pending(profile()) if profesor.available() else []
        failed_notes.intersection_update(fid for _,_,fid in candidates)
        for key,d,fid in candidates:
            if fid in failed_notes:
                continue
            try:
                await asyncio.get_running_loop().run_in_executor(worker,aprendizaje.analyze,key,d,fid)
            except Exception as error:
                failed_notes.add(fid)
                print("Interpretación pendiente:",type(error).__name__,flush=True)
        await asyncio.sleep(3)


def search(data):
    """Te busca en las fotos que puede decidir un criterio «sin mí». Devuelve cuántas ha mirado."""
    aliases=data.get("identities",{})
    made=personas.study(aliases)
    rows=[r for r in personas.to_look(data) if r["key"] not in searched][:25]
    if made or not rows:
        return made  # Primero, las caras de referencia.
    prepare(rows)
    compania.measure(rows)
    searched.update(r["key"] for r in rows if path(r).is_file())  # Una foto que falle no se repite en bucle.
    return personas.look(rows,aliases)


async def study():
    # Procesos aparte y ligeros: no ocupan la cola de Gemma ni bloquean las votaciones.
    while True:
        made=0
        for job in (lambda:huella.ensure(photos()),
                    lambda:compania.ensure(basura.suspects(photos())+personas.single_rows()),
                    lambda:search(profile())):
            try:
                made+=await asyncio.to_thread(job)
            except Exception as error:
                print("Análisis pendiente:",type(error).__name__,flush=True)
        await asyncio.sleep(1 if made else 20)


def upcoming(rows,decisions):
    """Lo que toca votar. Lo que Fotos no puede dar deja sitio a las siguientes."""
    now=time.monotonic()
    return [(i,r) for i,r in cola.upcoming(rows,decisions,cola.mode(rows,decisions))
            if unavailable.get(r["key"],0)<=now or path(r).is_file()]


def ready(row):
    return path(row).is_file() and huella.file(row["key"]).exists()


def prepare_step():
    """Pide una tanda de miniaturas: las 200 que tocan, con sus huellas, y luego el resto. Devuelve los segundos a esperar."""
    queue=[r for _,r in upcoming(photos(),profile()["decisions"])]
    window=queue[:200]
    missing=[r for r in window if not path(r).is_file()][:25]
    retry=RETRY
    if not missing and queue:
        have=set(os.listdir(PHOTOS))  # De una vez: preguntar foto a foto por toda la fototeca es lento.
        missing=[r for r in queue if path(r).name not in have][:100]
        retry=LATER
    failed=False
    if missing:
        answered=True
        try:
            prepare(missing)
        except subprocess.TimeoutExpired:
            failed=True
        except Exception as error:
            # Un fallo general (la app no arranca) no dice nada de cada foto: no se apartan.
            failed,answered=True,False
            print("Miniaturas pendientes:",type(error).__name__,flush=True)
        if answered:
            for r in missing:
                if not path(r).is_file():
                    unavailable[r["key"]]=time.monotonic()+retry
    need=[r for r in window if path(r).is_file() and not huella.file(r["key"]).exists()]
    made=huella.ensure(need) if need else 0
    if made:
        compania.ensure(basura.suspects(need))
    if failed:
        return 5
    if made or any(path(r).is_file() for r in missing):
        return 0
    return 2 if missing else 1


async def prepare_ahead():
    # Va por delante de quien vota. No espera a Gemma ni bloquea las votaciones.
    done=None
    while True:
        pause=1
        try:
            now=(cola.order(),len(photos()),STATE.stat().st_mtime_ns if STATE.exists() else 0,int(time.monotonic()/30))
            if photos() and now!=done:
                pause=await asyncio.to_thread(prepare_step)
                done=now if pause==1 else None
        except Exception as error:
            pause=5
            print("Preparación pendiente:",type(error).__name__,flush=True)
        await asyncio.sleep(pause)


def launch():
    """Arranca el proceso de Gemma, si está instalada y no la has pausado. Si ya está en marcha, no hace nada."""
    if profesor.available() and photos() and not cola.PAUSE.exists():
        with (PHOTOS/"gemma.log").open("a") as log:
            subprocess.Popen([sys.executable,str(HERE/"cola.py")],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)


@asynccontextmanager
async def lifespan(app):
    # Que el primer voto tras arrancar no espere a que se aprenda de todos los anteriores.
    criterio.learn_soon(profile())
    launch()
    task=asyncio.gather(process_comments(),study(),prepare_ahead())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)


app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)


# --- Perfil: tus votos, criterios y nombres ---

class Travel(BaseModel):
    destination:str=Field(min_length=1,max_length=100)
    start:date
    end:date
    zone:str
    probable:bool=True


class Rule(BaseModel):
    id:str=Field(min_length=1,max_length=100)
    topic:str=Field(min_length=1,max_length=120)
    travel:Travel|None=None
    sources:list[str]=Field(default_factory=list)
    reason:str=Field(min_length=1,max_length=2000)
    action:Action
    include:list[str]=Field(min_length=1,max_length=24)
    exclude:list[str]
    active:bool
    compare:bool

    @field_validator("include","exclude",mode="before")
    @classmethod
    def normalize(cls,values):
        return motor.tags(values)


class Decision(BaseModel):
    action:Action
    reason:str=Field(max_length=4000)
    commentScope:Literal["auto","foto","regla"]="auto"
    consulted:bool=False
    tags:list[str]
    compare:bool
    date:str
    suggestion:str=""
    corrected:bool=False
    teacher:dict|None=None
    firstVote:Action|None=None
    context:list[str]=Field(default_factory=list)
    ignorePeople:list[str]=Field(default_factory=list)
    ignoreTravel:list[str]=Field(default_factory=list)
    ignoreSources:list[str]=Field(default_factory=list)
    porFecha:bool=False
    filtro:Literal["","pendientes","descartes"]=""


class Profile(BaseModel):
    version:Literal[2]
    revision:int
    dismissed:list[str]=Field(default_factory=list)
    identities:dict[str,str]=Field(default_factory=dict)
    rules:list[Rule]
    decisions:dict[str,Decision]

    @field_validator("identities")
    @classmethod
    def names(cls,data):
        if any(not v.startswith("@") or not 1<len(v)<=60 for v in data.values()):
            raise ValueError("Nombre de persona no válido")
        return data

    @field_validator("decisions")
    @classmethod
    def keys(cls,data):
        if any(len(k)!=64 or any(c not in "0123456789abcdef" for c in k) for k in data):
            raise ValueError("Identificador de imagen incorrecto")
        for d in data.values():
            d.tags=motor.tags(d.tags)
        return data


def profile():
    return read_json(STATE) or motor.initial()


# --- Página y permisos ---

@app.middleware("http")
async def local(request:Request,call_next):
    # Solo esta página puede hablar con el servidor: ni otras webs abiertas en el navegador ni otros equipos.
    if request.headers.get("host")!=HOST or request.headers.get("origin","http://"+HOST)!="http://"+HOST:
        return Response(status_code=403)
    if request.method!="GET" and request.headers.get("x-contraluz")!="local":
        return Response(status_code=403)
    if int(request.headers.get("content-length","0"))>65000000:
        return Response("El archivo supera 65 MB.",status_code=413)
    response=await call_next(request)
    response.headers.update({
        "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        "Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"
    })
    return response


@app.get("/")
async def home():
    return FileResponse(HERE/"index.html")


@app.get("/salud")
async def health():
    return Response(content="Contraluz local",media_type="text/plain")


@app.get("/{asset}")
async def assets(asset:str):
    if asset not in ("app.js","estilo.css"):
        raise HTTPException(404)
    return FileResponse(HERE/asset)


@app.post("/inicio")
async def start():
    return dict(profile=profile(),photos=len(photos()),connection=connection,
                need=dict(votes=criterio.VOTES,each=criterio.EACH,days=criterio.DAYS),
                can=dict(gemma=profesor.available(),qwen=motor.installed(motor.QWEN),caras=rostros.available()))


@app.post("/conectar")
async def link(request:Request):
    if connection["state"]!="working":
        connection.update(state="working",message="Abriendo Contraluz Fotos…")
        Thread(target=connect,args=(bool((await request.json()).get("choose")),),daemon=True).start()
    return connection


@app.post("/conexion")
async def link_state():
    return dict(**connection,photos=len(photos()))


# --- Memoria ---

def missing(rule,data):
    """Qué le falta a un criterio activo para poder aplicarse. Vacío si no le falta nada."""
    names=set(data.get("identities",{}).values())
    visual=[t for t in rule["include"] if not motor.personal(t) and t!=motor.JUNK]
    if visual and not profesor.available():
        return "Necesita Gemma para reconocer «"+visual[0]+"» en las fotos."
    if any(without_person(t) for t in rule["include"]):
        if not rostros.available():
            return "Necesita los modelos de caras para comprobar que no sales tú."
        if ME not in names:
            return "Ponte nombre en Personas, como «Yo», para comprobar que no sales tú."
        if len(personas.gallery(data["identities"])[0])<personas.ENOUGH:
            return "Está midiendo caras tuyas para poder compararlas."
    for t in rule["include"]:
        who=alone_person(t) or without_person(t)
        if who and who not in names:
            return "Pon el nombre «"+who[1:].capitalize()+"» a su grupo en Personas."
    return ""


@app.post("/guardar")
async def save(request:Request):
    try:
        data=Profile.model_validate(await request.json()).model_dump(mode="json")
        for r in data["rules"]:
            if r.get("travel"):
                if len(r["include"])!=1 or not r["include"][0].startswith("@"):
                    return Response("Usa una etiqueta personal para el viaje.",status_code=422)
                viajes.preview(r["travel"])
    except (ValidationError,ValueError,ZoneInfoNotFoundError):
        return Response("Revisa los campos del perfil. Algún criterio es inválido.",status_code=422)
    before=profile()
    if data["revision"]!=before["revision"]:
        return Response("El perfil ha cambiado en otra pestaña. Recarga antes de editar.",status_code=409)
    data["revision"]+=1
    write_json(STATE,data)
    launch()  # Un criterio «a solas» nuevo puede necesitar que Gemma mire unas cuantas fotos.
    criterio.learn_soon(data)
    return {"profile":data,"reindex":motor.extras(before["rules"])!=motor.extras(data["rules"])}


@app.post("/evaluar")
async def classify(request:Request):
    rows=await request.json()
    data=profile()
    key=request.query_params.get("key")
    if key and len(rows)==1 and key in criterio.library():
        scored=await asyncio.to_thread(criterio.score,data,key,rows[0])
        return [await asyncio.to_thread(criterio.decide,rows[0],data,scored,key)]
    return [criterio.decide(row,data) for row in rows]


async def run(fn,*args):
    try:
        return await asyncio.get_running_loop().run_in_executor(worker,fn,*args)
    except ValueError as exc:
        return Response(str(exc)[:200],status_code=422)
    except Exception as exc:
        print("Error en el motor:",type(exc).__name__,flush=True)
        return Response("No se pudo procesar la entrada. Vuelve a intentarlo con otra foto o instrucción.",status_code=422)


@app.post("/propuestas")
async def proposed(request:Request):
    if (await request.json()).get("retry"):
        failed_notes.clear()
    data=profile()
    result=aprendizaje.proposals(data,photos())
    result.update(failed=len(failed_notes),waiting={r["id"]:m for r in data["rules"] if r["active"] and (m:=missing(r,data))},
                  junk=dict(**basura.tally(data["decisions"]),trusted=basura.trusted(data["decisions"])))
    return result


@app.post("/eventos")
async def events():
    data=profile()
    annotated=aprendizaje.contextualize(data)["decisions"]
    result={}
    for r in data["rules"]:
        spec=r.get("travel")
        if not spec or not r["active"]:
            continue
        for key,evidence in viajes.members(spec).items():
            if evidence=="gps" or evidence=="probable" and spec["probable"]:
                result.setdefault(key,dict(context=[],travel=[]))["travel"].append(r["include"][0])
    for k,d in data["decisions"].items():
        assigned=result.get(k,{}).get("travel",[])
        extra=[t for t in annotated[k]["context"] if t not in d.get("context",[]) and t not in assigned]
        if extra:
            result.setdefault(k,dict(context=[],travel=[]))["context"]=extra
    return result


@app.post("/interpretar")
async def interpret(request:Request):
    obj=await request.json()
    text=obj["text"][:1500]
    if obj.get("detectTrip") and viajes.is_trip(text):
        return await run(viajes.interpret,text)
    clear=aprendizaje.direct(dict(reason=text,action=obj.get("action","")),profile().get("identities",{}))
    return clear or await run(motor.parse_instruction,text,obj.get("tags",[]),obj.get("action",""))


@app.post("/foto/{mode}")
async def photo(request:Request,mode:str):
    """Fotos elegidas a mano, fuera de la fototeca. Las etiqueta Gemma: sin ella no hay nada que mirar."""
    blob=await request.body()
    if mode=="preview":
        picture=await run(lambda:motor.preview(motor.open_image(io.BytesIO(blob))))
        return picture if isinstance(picture,Response) else Response(picture,media_type="image/jpeg")
    if mode!="tags" or not profesor.available():
        raise HTTPException(404)
    info=profile()
    result=await run(profesor.review,blob,info["rules"])
    if isinstance(result,dict):
        matches=await run(personas.manual_matches,blob,info["identities"])
        result["possiblePeople"]=matches if isinstance(matches,list) else []
    return result


# --- Predicciones y medida ---

def seen(key):
    """Lo que vio Gemma, o una observación vacía si no la ha mirado."""
    return profesor.observation(key) or dict(hash=key,scene="",tags=[],teacher=None)


def tally(pairs):
    return dict(judged=len(pairs),hits=sum(a==h for a,h in pairs),doubts=sum(a=="revisar" for a,_ in pairs),
                discard=sum(a=="descartar" for a,_ in pairs),bad=sum(a=="descartar" and h=="guardar" for a,h in pairs))


def results(rows,decisions):
    """Aciertos de lo que se predijo antes de cada voto. Lo votado por fecha o desde un filtro va aparte: no es una muestra al azar."""
    random,by_date,teacher,duel=[],[],[],[]
    by_filter={f:dict(judged=0,kept=0) for f in ("pendientes","descartes")}
    skipped=0
    for row in rows:
        d=decisions.get(row["key"])
        if not d:
            continue
        human=d.get("firstVote") or d["action"]
        if d.get("filtro"):  # Elegida por la propia nota del modelo.
            if human!="revisar":
                by_filter[d["filtro"]]["judged"]+=1
                by_filter[d["filtro"]]["kept"]+=human=="guardar"
            continue
        note=read_json(criterio.record_file(row["key"]))
        if human=="revisar" or not note or note["near"] and not d.get("porFecha"):
            skipped+=bool(note)
            continue
        rating=note["rating"]
        duel.append((rating["action"],rating["regresion"]["action"],human))
        if d.get("porFecha"):  # Vista en orden, el modelo acaba de aprender de una toma vecina: no se mezcla con lo demás.
            by_date.append((rating["action"],human))
            continue
        random.append((d.get("date",""),rating["action"],human))
        if d.get("teacher"):
            teacher.append((d["teacher"]["action"],human))
    return dict(random=tally([v[1:] for v in random]),recent=tally([v[1:] for v in sorted(random)[-100:]]),teacher=tally(teacher),
                porFecha=tally(by_date),porFiltro=by_filter,skipped=skipped,
                duelo=dict(gaussiano=tally([(a,h) for a,_,h in duel]),regresion=tally([(b,h) for _,b,h in duel])))


@app.post("/aciertos")
async def measured():
    rows,data=photos(),profile()
    decisions=data["decisions"]
    metrics=await asyncio.to_thread(results,rows,decisions)
    model=await asyncio.to_thread(criterio.recent,data)
    return dict(**metrics,basura=dict(**basura.tally(decisions),trusted=basura.trusted(decisions)),model=model and model.votes,
                votes={a:sum(d["action"]==a for d in decisions.values()) for a in ("guardar","descartar","revisar")})


def consultation(key):
    # Haber mirado la predicción sobrevive a una recarga, sin crear un voto ni tocar el perfil.
    return criterio.RECORDS/"consultas"/key


@app.post("/modelos")
async def reveal(request:Request):
    payload=await request.json()
    key=payload.get("key")
    if not isinstance(key,str) or key not in criterio.library():
        raise HTTPException(404)
    async with prediction_lock:
        data=profile()
        if payload.get("revision")!=data["revision"]:
            return Response("El perfil ha cambiado. Recarga para ver los votos.",status_code=409)
        if not ready({"key":key}):
            return Response("Esta predicción aún no está lista.",status_code=409)
        observation=seen(key)
        prior=data["decisions"].get(key)
        if prior is not None:
            note=read_json(criterio.record_file(key))
            return dict(rating=note and note["rating"],teacher=observation["teacher"],consulted=prior.get("consulted",False))
        note=await asyncio.to_thread(criterio.record,data,key,observation["tags"])
        if note:
            write(consultation(key),"")
            return dict(rating=note["rating"],teacher=observation["teacher"],consulted=True)
        # Sin modelo todavía hablan tus criterios y el filtro de basura. No se anota: no hay nada que medir.
        labels=sorted(criterio.recognised(key,data))+observation["tags"]
        rating=await asyncio.to_thread(criterio.decide,labels,data,None,key)
        return dict(rating=rating,teacher=observation["teacher"],consulted=False)


# --- Listas de fotos ---

@derived()
def calendar():
    """Por posición: fecha y puesto de la foto dentro de su día (hora local del Mac)."""
    rows=photos()
    days=defaultdict(list)
    for i in sorted(range(len(rows)),key=lambda i:(rows[i]["date"],i)):
        days[date.fromtimestamp(rows[i]["date"])].append(i)
    result=[None]*len(rows)
    for group in days.values():
        for n,i in enumerate(group,1):
            result[i]=dict(date=rows[i]["date"],day=dict(n=n,total=len(group)))
    return result


def entry(i,row,data,**more):
    key=row["key"]
    return dict(**seen(key),people=personas.memberships(key),trip=viajes.source(row,data["rules"]),position=i,**calendar()[i],**more)


def lister():
    """Dice si existe un archivo leyendo cada carpeta una sola vez: con toda la fototeca, foto a foto es lento."""
    folders={}
    def exists(file):
        folder=str(file.parent)
        if folder not in folders:
            folders[folder]=set(os.listdir(folder)) if os.path.isdir(folder) else set()
        return file.name in folders[folder]
    return exists


def filtered(data,focus):
    """Fotos dudosas, o descartes propuestos, según lo aprendido hasta ahora. No fija predicciones ni toca votos."""
    fitted=criterio.recent(data)
    if not fitted and focus!="descartes":
        return []  # Sin modelo, todo son dudas: no hay nada que filtrar.
    with criterio.quiet:  # Leer miles de predicciones a la vez que se aprende tardaba cuatro veces más.
        return filtered_with(fitted,data,focus)


def filtered_with(fitted,data,focus):
    voted=focus=="votadas"
    wanted="descartar" if focus=="descartes" else "revisar"
    decisions=aprendizaje.contextualize(data)["decisions"]
    trusted=basura.trusted(data["decisions"])
    rows=photos()
    exists=lister()
    candidates=[]
    for i,row in enumerate(rows):
        key=row["key"]
        decision=decisions.get(key)
        # Solo se consultan fotos que ya tienen aquí su miniatura y su huella.
        if voted==(decision is not None) and not row.get("gone") and exists(path(row)) and exists(huella.file(key)):
            candidates.append((i,row,decision,criterio.recognised(key,data,decision)))
    scores=fitted.scores([(row["key"],known) for _,row,_,known in candidates]) if fitted else [None]*len(candidates)
    result=[]
    for (i,row,decision,known),scored in zip(candidates,scores):
        key=row["key"]
        tags=decision["tags"] if decision and decision.get("corrected") else seen(key)["tags"] if exists(profesor.cache_file(key)) else []
        rating=criterio.decide(sorted(known)+tags,data,scored,key,junk=trusted and basura.junk(key))
        if rating["action"]==wanted:
            note=read_json(criterio.record_file(key)) if voted else None
            result.append(entry(i,row,data,personal=True,fixed=rating,pastRating=note and note["rating"]))
    mode=cola.filter_order()
    if mode!="nota":
        sign=-1 if mode=="reciente" else 1
        result.sort(key=lambda e:(sign*e["date"],e["position"]))
    elif focus=="descartes":
        result.sort(key=lambda e:(e["fixed"]["visual"],e["position"]))  # Las más claras primero.
    else:
        result.sort(key=lambda e:(bool(decisions.get(e["hash"],{}).get("reason","").strip()),abs(e["fixed"]["visual"]-.5),e["position"]))
    return result


@app.post("/orden/{valor}")
async def set_order(valor:str):
    if valor not in cola.ORDERS:
        raise HTTPException(404)
    write(cola.ORDER,valor)
    return {"order":valor}


@app.post("/orden-filtro/{valor}")
async def set_filter_order(valor:str):
    if valor not in cola.FILTER_ORDERS:
        raise HTTPException(404)
    write(cola.FILTER_ORDER,valor)
    return {"order":valor}


@app.post("/lote")
async def batch(request:Request):
    focus=(await request.json()).get("focus","")
    rows,data=photos(),profile()
    decisions=data["decisions"]
    first=cola.first_votes(rows,decisions)
    common=dict(total=len(rows),voted=sum(r["key"] in decisions for r in rows),first=dict(done=first,need=FIRST),
                remaining=sum(r["key"] not in decisions and not r.get("gone") for r in rows),paused=cola.PAUSE.exists(),
                status=read_json(cola.REPORT,{}),revision=data["revision"])
    if focus:
        if focus not in ("votadas","pendientes","descartes"):
            raise HTTPException(400)
        entries=await asyncio.to_thread(filtered,data,focus)
        # Las ya votadas no salen de su lista al actualizar: sin tope.
        return dict(**common,entries=entries if focus=="votadas" else entries[:200],matching=len(entries),order=cola.filter_order())
    # Las últimas votadas, en orden de voto, para poder volver a ellas tras recargar.
    recent=sorted(((i,r) for i,r in enumerate(rows) if r["key"] in decisions and path(r).is_file()),
                  key=lambda x:decisions[x[1]["key"]].get("date",""))[-30:]
    entries=[]
    for i,r in recent:
        note=read_json(criterio.record_file(r["key"]))
        entries.append(entry(i,r,data,personal=bool(note),fixed=note and note["rating"]))
    # Mientras duran los primeros votos no se carga ninguna de más: la siguiente ya irá en el orden elegido.
    limit=min(80,FIRST-first) if first<FIRST else 80
    for i,r in upcoming(rows,decisions):
        if limit==0:
            break
        if ready(r):
            entries.append(entry(i,r,data,fixed=None,consulted=consultation(r["key"]).is_file()))
            limit-=1
    return dict(**common,entries=entries,order=cola.mode(rows,decisions))


# --- Votos y comentarios ---

class Comment(BaseModel):
    key:str
    revision:int
    reason:str=Field(max_length=1500)
    commentScope:Literal["auto","foto","regla"]
    context:list[str]
    ignorePeople:list[str]
    ignoreTravel:list[str]
    ignoreSources:list[str]
    chosen:bool=False


@app.post("/alcance")
async def scope(request:Request):
    """Qué criterio saldría de este comentario tal como está escrito. No guarda nada ni usa Gemma."""
    obj=await request.json()
    r=aprendizaje.direct(dict(reason=obj["reason"][:1500],action=obj.get("action","")),profile().get("identities",{}))
    return dict(topic=r["topic"],action=r["action"]) if r else {}


def settle(data,key,previous,chosen):
    """Una orden clara («Es Nora sola. Borrar.») vale para las demás fotos, salvo que se elija «Solo esta foto»."""
    d=data["decisions"][key]
    names=data.get("identities",{})
    fresh=d["reason"] and d["reason"]!=(previous or {}).get("reason","")
    if fresh and not chosen and aprendizaje.direct(d,names):
        d["commentScope"]="regla"
    r,state=aprendizaje.adopt(data,key,previous)
    if not state:
        return {}
    applied=dict(state=state,topic=r["topic"] if r else "",action=r["action"] if r else "")
    if r and state=="nueva":
        launch()  # Gemma mira si va con alguien en las fotos de esa persona antes de seguir con las demás.
        applied["waiting"]=missing(r,data)
        who=alone_person(r["include"][0])
        if who:
            applied["photos"]=personas.alone_count(who,names)
    return dict(applied=applied,rules=data["rules"])


@app.post("/comentario")
async def annotate(change:Comment):
    data=profile()
    if data["revision"]!=change.revision:
        return Response("Otra pestaña ha actualizado el perfil. Recarga para continuar.",status_code=409)
    d=data["decisions"].get(change.key)
    if not d:
        return Response("Vota esta foto antes de añadir un comentario.",status_code=409)
    previous=copy.deepcopy(d)
    d.update(reason=change.reason.strip(),commentScope=change.commentScope,
             context=[t for t in motor.tags(change.context) if t.startswith("@")],
             ignorePeople=change.ignorePeople,ignoreTravel=change.ignoreTravel,ignoreSources=change.ignoreSources)
    extra=settle(data,change.key,previous,change.chosen)
    data["revision"]+=1
    write_json(STATE,data)
    return dict(revision=data["revision"],decision=d,**extra)


@app.post("/votar")
async def vote(request:Request):
    payload=await request.json()
    async with prediction_lock:
        return await register_vote(payload)


async def register_vote(payload):
    data=profile()
    key=payload["key"]
    if len(key)!=64 or any(c not in "0123456789abcdef" for c in key):
        raise HTTPException(400)
    noted=None
    if payload["revision"]==data["revision"] and key not in data["decisions"] and key in criterio.library():
        # Primero se predice con lo aprendido hasta ahora; después se aprende de este voto.
        try:
            noted=await asyncio.to_thread(criterio.record,data,key,seen(key)["tags"])
        except Exception as error:
            print("Predicción previa pendiente:",type(error).__name__,flush=True)
        data=profile()
    if payload["revision"]!=data["revision"]:
        return Response("Otra pestaña ha actualizado el perfil. Recarga para continuar.",status_code=409)
    d=Decision.model_validate({**payload["decision"],"filtro":""}).model_dump()  # La marca solo la pone el servidor.
    prior=data["decisions"].get(key,{})
    d["consulted"]=prior.get("consulted",False) if prior else consultation(key).is_file()
    if "commentScope" not in payload["decision"] and prior.get("reason")==d["reason"]:
        d["commentScope"]=prior.get("commentScope","auto")
    if noted:
        d["suggestion"]=noted["rating"]["action"]
    d["tags"]=motor.tags(d["tags"])
    d["context"]=[t for t in motor.tags(d["context"]) if t.startswith("@")]
    d["firstVote"]=prior.get("firstVote") or prior.get("action") or d["action"]
    focus=payload.get("focus")
    d["porFecha"]=prior.get("porFecha",False) if prior else \
        key in criterio.library() and not focus and cola.mode(photos(),data["decisions"])!="azar"
    d["filtro"]=prior.get("filtro","") if prior else focus if focus in ("pendientes","descartes") else ""
    if key in criterio.library():
        d["teacher"]=seen(key)["teacher"]
    data["decisions"][key]=d
    extra=settle(data,key,prior,payload.get("chosen",False))
    data["revision"]+=1
    write_json(STATE,data)
    criterio.learn_soon(data)
    return dict(revision=data["revision"],decision=d,rating=noted and noted["rating"],**extra)


# --- Personas y miniaturas ---

@app.post("/personas")
async def people():
    status=read_json(WORK/"rostros"/"importacion.json",{}).get("status","")
    return dict(status=status,groups=await asyncio.to_thread(personas.cards,profile()))


@app.post("/cara/{person}/{position}")
async def face(person:str,position:int):
    try:
        return Response(await asyncio.to_thread(personas.crop,person,position),media_type="image/jpeg")
    except (KeyError,IndexError,OSError):
        raise HTTPException(404)


@app.post("/parecidos/{position}")
async def similar(position:int):
    if not 0<=position<len(photos()):
        raise HTTPException(404)
    return await asyncio.to_thread(personas.suggestions,photos()[position],profile().get("identities",{}))


@app.post("/vista/{position}")
async def show(position:int):
    rows=photos()
    if not 0<=position<len(rows) or not path(rows[position]).exists():
        raise HTTPException(404)
    return FileResponse(path(rows[position]),media_type="image/jpeg")


@app.post("/cola/{action}")
async def control(action:str):
    if action=="pausa":
        write(cola.PAUSE,"")
    elif action=="continuar":
        cola.PAUSE.unlink(missing_ok=True)
        launch()
    else:
        raise HTTPException(404)
    return {"paused":cola.PAUSE.exists()}


if __name__=="__main__":
    os.umask(0o077)
    WORK.mkdir(mode=0o700,parents=True,exist_ok=True)
    print(f"Contraluz está en http://{HOST}/ · Cierra esta ventana para pararlo.",flush=True)
    uvicorn.run(app,host="127.0.0.1",port=PORT,access_log=False,log_level="warning")
