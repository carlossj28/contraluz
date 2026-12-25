"""Fototeca inventada para las pruebas: números al azar y nombres de mentira, en una carpeta temporal que se borra al acabar."""
import asyncio
import atexit
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.umask(0o077)
DATOS=Path(tempfile.mkdtemp(prefix="contraluz-pruebas-")).resolve()
atexit.register(shutil.rmtree,DATOS,True)
os.environ["CONTRALUZ_DATOS"]=str(DATOS)   # Antes de importar la app: así nunca toca tus datos.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))

import numpy as np

import basura
import biblioteca
import cola
import compania
import criterio
import huella
import motor
import personas
import profesor
import servidor

assert biblioteca.WORK==DATOS
NOMBRES={"p1":"@nora","p2":"@iris","p3":"@yo","p4":"@leo","p5":"@nora","p6":"@olmo vega"}
RASTROS=(huella._read,basura._score,compania._measured,profesor._observed,criterio._train,motor.classify)
PESO=basura.WEIGHTS/np.linalg.norm(basura.WEIGHTS)


def clave(n):
    return format(n,"064x")


A,B,C=map(clave,(10,11,12))


def regla(include,action="descartar",**extra):
    nombre="".join(include[:1])
    return {**dict(id="r-"+nombre,topic=nombre.lstrip("@").capitalize(),reason="Porque sí.",action=action,include=include,
                   exclude=[],active=True,compare=False,sources=[],travel=None),**extra}


def voto(action="descartar",reason="",scope="auto",**extra):
    return {**dict(action=action,reason=reason,commentScope=scope,tags=[],context=[],date="2026-01-01T10:00:00Z",ignorePeople=[],
                   ignoreTravel=[],ignoreSources=[],compare=False),**extra}


def perfil(*rules,decisions=None,**extra):
    return dict(version=2,revision=1,dismissed=[],identities=dict(NOMBRES),rules=copy.deepcopy(list(rules)),decisions=decisions or {},**extra)


def cara(person,size,x=.5,y=.8):
    """Una cara como la da Fotos: centro de 0 a 1, desde abajo. Tamaño 0 si la reconoce sin vérsela."""
    return dict(person=person,name="",x=x if size else 0,y=y if size else 0,size=size)


def huella_de(n,basurilla=False):
    """Huella inventada: al azar para fotos corrientes; en la dirección del filtro si tiene que parecer basura."""
    if basurilla:
        return PESO.astype("float32")
    azar=np.zeros(768)
    azar[:24]=np.random.default_rng(n).normal(size=24)
    azar-=azar@PESO*PESO
    azar=azar/np.linalg.norm(azar)-.5*PESO
    return (azar/np.linalg.norm(azar)).astype("float32")


def pedir(ruta,datos=None,cuerpo=None,metodo="POST",cabeceras=None):
    """Llama al servidor de verdad, con sus permisos, sin abrir ningún puerto. Devuelve el código y el contenido."""
    ruta,_,consulta=ruta.partition("?")
    contenido=cuerpo if cuerpo is not None else json.dumps(datos or {}).encode()
    lineas={"host":servidor.HOST,"x-contraluz":"local","content-type":"application/json","content-length":str(len(contenido)),**(cabeceras or {})}
    async def llama():
        partes=[]
        pendiente=[dict(type="http.request",body=contenido,more_body=False)]
        final=asyncio.Event()
        async def recibe():
            if pendiente:
                return pendiente.pop()
            await final.wait()
            return dict(type="http.disconnect")
        async def envia(mensaje):
            partes.append(mensaje)
            if mensaje["type"]=="http.response.body" and not mensaje.get("more_body"):
                final.set()
        await servidor.app(dict(type="http",asgi=dict(version="3.0"),http_version="1.1",method=metodo,scheme="http",path="/"+ruta,
            raw_path=("/"+ruta).encode(),query_string=consulta.encode(),root_path="",server=("127.0.0.1",servidor.PORT),client=("127.0.0.1",1),
            headers=[(k.encode(),v.encode()) for k,v in lineas.items() if v is not None]),recibe,envia)
        return partes
    partes=asyncio.run(llama())
    texto=b"".join(p.get("body",b"") for p in partes)
    try:
        texto=json.loads(texto)
    except ValueError:
        texto=texto.decode(errors="replace")
    return partes[0]["status"],texto


class Prueba(unittest.TestCase):
    """Cada prueba empieza con la carpeta vacía, sin modelos opcionales y sin aprender por detrás."""
    def setUp(self):
        for resto in DATOS.iterdir():
            shutil.rmtree(resto) if resto.is_dir() else resto.unlink()
        biblioteca.forget()
        for cached in RASTROS:
            cached.cache_clear()
        criterio.latest=None
        criterio.waiting.clear()
        cola.skipped.clear()
        for memoria in (servidor.unavailable,servidor.failed_notes,servidor.searched):
            memoria.clear()
        servidor.connection.update(state="",message="")
        self.filas=[]
        self.caras={}
        self.cambia(criterio,"learn_soon",lambda p:None)
        self.cambia(criterio,"REST",0)

    def cambia(self,objeto,nombre,valor):
        parche=mock.patch.object(objeto,nombre,valor)
        parche.start()
        self.addCleanup(parche.stop)

    def foto(self,date=0,n=None,miniatura=True,huella_=True,basurilla=False,caras=None,burst="",**extra):
        """Añade una foto a la fototeca. Devuelve su identificador."""
        n=len(self.filas) if n is None else n
        key=clave(n)
        self.filas.append(dict(id=f"foto-{n}",key=key,date=date,burst=burst,**extra))
        biblioteca.write_json(biblioteca.MANIFEST,self.filas)
        if miniatura:
            biblioteca.write(biblioteca.path(self.filas[-1]),b"jpg")
        if huella_:
            self.mide(key,basurilla=basurilla)
        if caras is not None:
            self.reconoce(key,*caras)
        biblioteca.forget()
        return key

    def mide(self,key,basurilla=False):
        huella.PRINTS.mkdir(parents=True,exist_ok=True)
        np.save(huella.file(key),huella_de(int(key,16),basurilla))

    def reconoce(self,key,*caras):
        """Lo que Fotos sabe de quién sale."""
        self.caras[key]=list(caras)
        biblioteca.write_json(personas.APPLE,self.caras)
        biblioteca.forget()

    def cuenta(self,key,caras=1,cuerpos=1,medios=1,yunet=None):
        """Lo que ven los detectores."""
        biblioteca.write_json(compania.file(key),dict(cuerpos=cuerpos,medios=medios,caras=caras,yunet=yunet))
        compania._measured.cache_clear()

    def describe(self,key,why,tags=("personas",),action="guardar"):
        """Lo que dice Gemma de la foto."""
        biblioteca.write_json(profesor.cache_file(key),dict(hash=key,scene=why,tags=list(tags),teacher=dict(action=action,why=why)))

    def guarda(self,datos):
        biblioteca.write_json(servidor.STATE,datos)

    def lee(self):
        return servidor.profile()
