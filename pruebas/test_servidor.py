"""El servidor entero, con sus permisos y sin abrir puertos: arrancar vacío, conectar con Fotos, votar, filtrar y medir."""
import asyncio
import io
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from base import Prueba, cara, clave, huella_de, pedir, perfil, regla, voto
import base
import biblioteca
import cola
import compania
import criterio
import huella
import motor
import personas
import profesor
import rostros
import servidor

cuando=lambda *a:int(datetime(*a).timestamp())
CENTRO=np.eye(768)[0]-base.PESO[0]*base.PESO   # Una dirección que no depende del filtro de basura.


class Servidor(Prueba):
    def lote(self,focus=""):
        codigo,datos=pedir("lote",dict(focus=focus))
        self.assertEqual(codigo,200,datos)
        return datos

    def posiciones(self,focus=""):
        return [e["position"] for e in self.lote(focus)["entries"]]

    def votar(self,key,action="guardar",reason="",codigo=200,focus=None,chosen=False,**extra):
        decision={k:v for k,v in voto(action,reason,**extra).items() if k!="commentScope" or "scope" in extra}
        datos=dict(revision=self.lee()["revision"],key=key,decision=decision,chosen=chosen)
        if focus is not None:
            datos["focus"]=focus
        visto,respuesta=pedir("votar",datos)
        self.assertEqual(visto,codigo,respuesta)
        return respuesta


class Vacio(Servidor):
    """La primera vez, en una carpeta sin nada y sin modelos opcionales."""
    def test_todo_responde_y_no_escribe_nada(self):
        codigo,r=pedir("inicio")
        self.assertEqual((codigo,r["photos"],r["profile"]["decisions"],r["profile"]["identities"]),(200,0,{},{}))
        self.assertEqual(r["can"],dict(gemma=False,qwen=False,caras=False))
        self.assertEqual({k:v for k,v in self.lote().items() if k in ("entries","total","order","first")},dict(entries=[],total=0,order="azar",first=dict(done=0,need=200)))
        for focus in ("votadas","pendientes","descartes"):
            self.assertEqual(self.lote(focus)["entries"],[])
        for ruta in ("aciertos","personas","propuestas","eventos","conexion"):
            self.assertEqual(pedir(ruta)[0],200,ruta)
        self.assertEqual(pedir("",metodo="GET")[0],200)
        self.assertEqual(list(base.DATOS.iterdir()),[])

    def test_el_trabajo_de_fondo_aguanta_sin_fotos(self):
        async def un_rato():
            tareas=[asyncio.create_task(t()) for t in (servidor.study,servidor.prepare_ahead,servidor.process_comments)]
            await asyncio.sleep(.3)
            vivas=[not t.done() for t in tareas]
            for t in tareas:
                t.cancel()
            return vivas
        with mock.patch("builtins.print") as dicho:
            self.assertEqual(asyncio.run(un_rato()),[True]*3)
        self.assertFalse(dicho.called)
        self.assertEqual(list(base.DATOS.iterdir()),[])


class Permisos(Servidor):
    """Solo la propia página puede hablar con el servidor."""
    def test_quien_puede_preguntar(self):
        self.assertEqual(pedir("inicio",cabeceras={"x-contraluz":None})[0],403)
        self.assertEqual(pedir("inicio",cabeceras={"origin":"http://otra.example"})[0],403)
        self.assertEqual(pedir("inicio",cabeceras={"host":"otra.example"})[0],403)
        self.assertEqual(pedir("inicio",cabeceras={"origin":"http://"+servidor.HOST})[0],200)
        self.assertEqual(pedir("inicio",cabeceras={"content-length":"70000000"})[0],413)

    def test_no_sirve_archivos_del_disco(self):
        self.assertEqual([pedir(r,metodo="GET")[0] for r in ("app.js","estilo.css","servidor.py","basura.json","..%2fREADME.md")],[200,200,404,404,404])
        self.assertEqual([pedir(r)[0] for r in ("vista/0","parecidos/0","cara/x/0","foto/tags","foto/otra","cola/otra")],[404]*6)


class Conexion(Servidor):
    """El permiso y la lectura de Fotos, con una fototeca de mentira en vez de la app de Swift."""
    def setUp(self):
        super().setUp()
        self.permiso,self.hay,self.pedido=3,[1,2,3],[]
        def ayudante(*orden,front=False,timeout=0):
            self.pedido.append((orden,front))
            if orden[0]=="inventario":
                biblioteca.write_json(biblioteca.PHOTOS/"inventory.json",dict(status=self.permiso,
                    assets=[dict(id=str(n),key=clave(n),date=n,burst="") for n in self.hay] if self.permiso in (3,4) else []))
            if orden[0]=="personas":
                biblioteca.write_json(personas.APPLE.with_name("importacion.json"),dict(status="ok"))
        self.cambia(servidor,"helper",ayudante)

    def estado(self):
        return pedir("conexion")[1]

    def test_apunta_las_fotos_y_lee_lugares_y_personas(self):
        servidor.connect()
        r=self.estado()
        self.assertEqual((r["state"],r["photos"],r["message"]),("ok",3,"3 fotos nuevas."))
        self.assertEqual(self.pedido,[(("inventario",),True),(("destinos",),False),(("personas",),False)])
        self.assertFalse((biblioteca.PHOTOS/"inventory.json").exists())
        self.assertEqual(sorted(f["key"] for f in biblioteca.photos()),[clave(n) for n in (1,2,3)])

    def test_sin_permiso_lo_explica_y_no_sigue(self):
        for permiso in (0,1,2):
            self.permiso=permiso
            servidor.connect()
            self.assertEqual((self.estado()["state"],self.estado()["photos"]),("error",0))
            self.assertIn("Ajustes del Sistema",self.estado()["message"])
        self.assertEqual({o[0][0] for o in self.pedido},{"inventario"})

    def test_buscar_fotos_nuevas_no_mueve_las_que_ya_estaban(self):
        servidor.connect()
        antes=[f["key"] for f in biblioteca.photos()]
        self.hay=[2,3,4,5]
        servidor.connect()
        ahora=biblioteca.photos()
        self.assertEqual([f["key"] for f in ahora[:3]],antes)
        self.assertEqual({f["key"] for f in ahora[3:]},{clave(4),clave(5)})
        self.assertEqual([f["key"] for f in ahora if f.get("gone")],[clave(1)])
        self.assertEqual(self.lote()["remaining"],4,"la que ya no está deja de proponerse")
        self.hay=[1,2,3,4,5]
        servidor.connect()
        self.assertEqual((self.estado()["message"],[f for f in biblioteca.photos() if f.get("gone")]),("No hay fotos nuevas.",[]))

    def test_se_lanza_desde_la_pagina_y_solo_una_a_la_vez(self):
        sigue,ayudante=threading.Event(),servidor.helper
        self.cambia(servidor,"helper",lambda *orden,**k:(sigue.wait(5),ayudante(*orden,**k)))   # Fotos tarda en contestar.
        self.assertEqual(pedir("conectar",dict(choose=True))[1]["state"],"working")
        self.assertEqual(self.estado()["state"],"working")
        sigue.set()
        limite=time.time()+5
        while self.estado()["state"]=="working" and time.time()<limite:
            time.sleep(.01)
        self.assertEqual(self.estado()["state"],"ok")
        self.assertIn((("personas","elegir"),True),self.pedido)
        self.pedido.clear()
        with servidor.connecting:
            servidor.connect()
        self.assertEqual(self.pedido,[])

    def test_los_fallos_se_cuentan_sin_atascarse(self):
        for fallo,dice in ((FileNotFoundError("Falta compilar los ayudantes."),"Falta compilar"),(subprocess.TimeoutExpired("open",1),"Vuelve a intentarlo")):
            with mock.patch.object(servidor,"helper",mock.Mock(side_effect=fallo)),mock.patch("builtins.print"):
                servidor.connect()
            self.assertEqual(self.estado()["state"],"error")
            self.assertIn(dice,self.estado()["message"])
        servidor.connect()
        self.assertEqual(self.estado()["state"],"ok")

    def test_la_app_de_fotos_no_quita_el_foco(self):
        self.cambia(biblioteca,"APP",base.DATOS)
        with mock.patch.object(biblioteca.subprocess,"run") as run:
            biblioteca.prepare([dict(id="a/L0/001",key=clave(99))])
            biblioteca.helper("inventario",front=True)
        fondo,delante=(c[0][0] for c in run.call_args_list)
        self.assertEqual((fondo[1],fondo[-2:]),("-g",["miniaturas","a/L0/001"]))
        self.assertNotIn("-g",delante)


class Orden(Servidor):
    """Los primeros votos, al azar; después, en el orden que elijas."""
    def setUp(self):
        super().setUp()
        self.cambia(servidor,"FIRST",3)
        self.cambia(cola,"FIRST",3)

    def test_primero_al_azar_y_luego_por_fecha(self):
        for fecha in (50,10,40,20,30,60):
            self.foto(date=fecha)
        r=self.lote()
        self.assertEqual((r["order"],[e["position"] for e in r["entries"]]),("azar",[0,1,2]),"no se cargan más de las que faltan")
        self.assertEqual([self.votar(clave(n))["decision"]["porFecha"] for n in range(3)],[False]*3)
        r=self.lote()
        self.assertEqual((r["order"],r["first"],[e["position"] for e in r["entries"]]),("fecha",dict(done=3,need=3),[0,1,2,3,4,5]))
        self.assertTrue(self.votar(clave(3))["decision"]["porFecha"])
        self.assertEqual(pedir("orden/reciente"),(200,dict(order="reciente")))
        self.assertEqual(self.posiciones()[-2:],[5,4])
        pedir("orden/azar")
        self.assertFalse(self.votar(clave(5))["decision"]["porFecha"])
        self.assertEqual((pedir("orden/otro")[0],cola.order()),(404,"azar"))

    def test_los_votos_de_un_filtro_no_son_de_los_primeros(self):
        for n in range(5):
            self.foto(date=n)
        self.votar(clave(0),focus="descartes")
        self.assertEqual(self.lote()["first"]["done"],0)

    def test_un_orden_estropeado_vuelve_al_de_serie(self):
        for malo in (b"patata",b"\xff\xfe"):
            biblioteca.write(cola.ORDER,malo)
            biblioteca.write(cola.FILTER_ORDER,malo)
            self.assertEqual((cola.order(),cola.filter_order()),("fecha","fecha"))

    def test_solo_las_que_estan_listas(self):
        self.cambia(cola,"FIRST",0)
        a=self.foto(date=3)
        self.foto(date=1,miniatura=False)
        self.foto(date=2,huella_=False)
        self.foto(date=0,gone=True)
        r=self.lote()
        self.assertEqual(([e["hash"] for e in r["entries"]],r["remaining"]),([a],3))
        e=r["entries"][0]
        self.assertEqual((e["tags"],e["teacher"],e["people"],e["fixed"],e["consulted"]),([],None,[],None,False))

    def test_fecha_y_puesto_en_el_dia(self):
        self.cambia(cola,"FIRST",0)
        tarde=self.foto(date=cuando(2023,7,14,18,32))
        self.foto(date=cuando(2023,7,14,9),miniatura=False)
        self.foto(date=cuando(2023,7,15,0,5))
        e=self.lote()["entries"][0]
        self.assertEqual((e["hash"],e["date"],e["day"]),(tarde,cuando(2023,7,14,18,32),dict(n=2,total=2)))

    def test_vuelven_las_ultimas_votadas_en_orden_de_voto(self):
        for n in range(4):
            self.foto(date=n)
        self.guarda(perfil(decisions={clave(2):voto(date="2026-01-01"),clave(0):voto(date="2026-01-02")}))
        self.assertEqual(self.posiciones()[:2],[2,0])


class Preparar(Servidor):
    """Miniaturas y huellas por delante de quien vota. Lo que solo está en iCloud no tapa a lo demás."""
    def setUp(self):
        super().setUp()
        self.cambia(servidor,"FIRST",0)
        self.cambia(cola,"FIRST",0)
        self.tandas,self.medidas,self.nube=[],[],set()
        def exporta(filas):
            self.tandas.append([int(f["key"],16) for f in filas])
            for f in filas:
                if f["key"] not in self.nube:
                    biblioteca.write(biblioteca.path(f),b"x")
        def mide(filas,limit=200):
            self.medidas+=[int(f["key"],16) for f in filas]
            for f in filas:
                self.mide(f["key"])
            return len(filas)
        self.cambia(servidor,"prepare",exporta)
        self.cambia(huella,"ensure",mide)

    def muchas(self,total,listas=0):
        self.filas=[dict(id=str(n),key=clave(n),date=n,burst="") for n in range(total)]
        biblioteca.write_json(biblioteca.MANIFEST,self.filas)
        for f in self.filas[:listas]:
            biblioteca.write(biblioteca.path(f),b"x")
            self.mide(f["key"])
        biblioteca.forget()

    def test_primero_las_200_siguientes_y_luego_toda_la_fototeca(self):
        self.muchas(430)
        for _ in range(14):
            servidor.prepare_step()
        self.assertEqual([len(t) for t in self.tandas],[25]*8+[100,100,30])
        self.assertEqual([n for t in self.tandas for n in t],list(range(430)))
        self.assertEqual(self.medidas,list(range(200)))

    def test_lo_que_fotos_no_tiene_deja_paso(self):
        self.muchas(230)
        self.nube={clave(n) for n in range(200)}
        for _ in range(12):
            servidor.prepare_step()
        pedidas=[n for t in self.tandas for n in t]
        self.assertEqual(len(pedidas),len(set(pedidas)),"no se piden sin parar")
        self.assertEqual(self.posiciones(),list(range(200,230)))
        self.tandas.clear()
        with mock.patch.object(servidor.time,"monotonic",lambda t=time.monotonic()+601:t):
            servidor.prepare_step()
        self.assertEqual(self.tandas,[list(range(25))],"a los diez minutos se vuelve a probar")

    def test_las_que_aun_no_tocan_se_reintentan_al_dia_siguiente(self):
        self.muchas(300,listas=200)
        self.nube={clave(n) for n in range(200,300)}
        for _ in range(4):
            servidor.prepare_step()
        self.assertEqual(len(self.tandas),1)
        for horas,veces in ((2,1),(25,2)):
            with mock.patch.object(servidor.time,"monotonic",lambda t=time.monotonic()+horas*3600:t):
                servidor.prepare_step()
            self.assertEqual(len(self.tandas),veces)

    def test_un_fallo_no_para_la_preparacion(self):
        self.muchas(3)
        fallos=[]
        def falla(filas):
            fallos.append(1)
            raise OSError("x")
        async def un_rato():
            tarea=asyncio.create_task(servidor.prepare_ahead())
            await asyncio.sleep(.2)
            viva=not tarea.done()
            tarea.cancel()
            return viva
        with mock.patch.object(servidor,"prepare",falla),mock.patch("builtins.print"):
            self.assertTrue(asyncio.run(un_rato()))
        self.assertEqual((fallos,servidor.unavailable),([1],{}))


class Votar(Servidor):
    TEXTO="Es Nora sola. Borrar."
    def setUp(self):
        super().setUp()
        for n in range(4):
            key=self.foto(date=n*1000,caras=[cara("p1",.2)])
            biblioteca.write(compania.company(key),"no")
            biblioteca.write_json(compania.boxes(key),[["c",.35,.1,.3,.8]])
        self.a,self.b=clave(0),clave(1)
        self.guarda(perfil())

    def test_una_orden_clara_se_aplica_a_las_demas(self):
        r=self.votar(self.a,"descartar",self.TEXTO)
        p=self.lee()
        self.assertEqual([x["include"] for x in p["rules"]],[["@nora a solas"]])
        self.assertEqual((r["decision"]["commentScope"],r["applied"]),("regla",dict(state="nueva",topic="Nora a solas",action="descartar",waiting="",photos=4)))
        self.assertEqual(r["rules"],p["rules"])
        self.assertEqual(pedir("modelos",dict(key=self.b,revision=p["revision"]))[1]["rating"]["action"],"descartar")

    def test_solo_esta_foto_se_respeta(self):
        r=self.votar(self.a,"descartar",self.TEXTO,scope="foto",chosen=True)
        self.assertEqual((r["decision"]["commentScope"],self.lee()["rules"]),("foto",[]))
        r=self.votar(self.a,"descartar",self.TEXTO)
        self.assertEqual((r["decision"]["commentScope"],self.lee()["rules"]),("foto",[]),"volver a votar no cambia lo que elegiste")

    def test_un_comentario_normal_es_de_esa_foto(self):
        r=self.votar(self.a,"descartar","La borro porque está movida.",scope="foto")
        self.assertEqual((r["decision"]["commentScope"],r.get("applied"),self.lee()["rules"]),("foto",None,[]))

    def comenta(self,texto,scope="foto",chosen=False):
        codigo,r=pedir("comentario",dict(key=self.a,revision=self.lee()["revision"],reason=texto,commentScope=scope,context=[],
                                         ignorePeople=[],ignoreTravel=[],ignoreSources=[],chosen=chosen))
        self.assertEqual(codigo,200,r)
        return r

    def test_comentar_despues_de_votar(self):
        self.votar(self.a,"descartar")
        self.assertEqual(self.comenta(self.TEXTO)["applied"]["state"],"nueva")
        self.assertEqual((self.comenta(self.TEXTO,chosen=True)["applied"]["state"],self.lee()["rules"]),("retirada",[]))

    def test_avisa_si_tus_votos_dicen_lo_contrario(self):
        self.votar(self.a)
        self.votar(self.b)
        self.assertEqual((self.comenta(self.TEXTO)["applied"]["state"],self.lee()["rules"]),("contraria",[]))

    def test_se_puede_consultar_antes(self):
        ver=lambda texto,action="":pedir("alcance",dict(reason=texto,action=action))[1]
        self.assertEqual(ver(self.TEXTO),dict(topic="Nora a solas",action="descartar"))
        self.assertEqual((ver("Es Nora sola."),ver("Es Nora.","guardar")),({},{}))

    def test_dos_pestanas_no_se_pisan(self):
        self.votar(self.a)
        codigo,texto=pedir("votar",dict(revision=1,key=self.b,decision=voto()))
        self.assertEqual(codigo,409)
        self.assertEqual(list(self.lee()["decisions"]),[self.a])
        self.assertEqual(pedir("guardar",perfil())[0],409)

    def test_marcas_que_solo_pone_el_servidor(self):
        c,d=clave(2),clave(3)
        self.assertEqual(self.votar(self.a,focus="pendientes",filtro="descartes")["decision"]["filtro"],"pendientes")
        self.assertEqual(self.votar(self.a,"descartar",focus="descartes")["decision"]["filtro"],"pendientes","se conserva la del primer voto")
        self.assertEqual(self.votar(self.b,filtro="descartes",porFecha=True)["decision"],{**self.lee()["decisions"][self.b],"filtro":"","porFecha":False})
        self.assertEqual(self.votar(c,focus="votadas")["decision"]["filtro"],"")
        r=self.votar(self.a,"guardar")["decision"]
        self.assertEqual((r["firstVote"],r["action"]),("guardar","guardar"))
        self.assertEqual(self.votar(d,"descartar")["decision"]["firstVote"],"descartar")
        self.assertEqual(self.votar(d,"guardar")["decision"]["firstVote"],"descartar")

    def test_una_foto_elegida_a_mano_tambien_cuenta(self):
        r=self.votar("e"*64,"guardar")
        self.assertEqual((r["rating"],r["decision"]["porFecha"]),(None,False))
        self.assertEqual(pedir("votar",dict(revision=1,key="no",decision=voto()))[0],400)


class Aprender(Servidor):
    """De una fototeca vacía a un modelo, votando por el servidor."""
    def test_con_60_votos_empieza_a_opinar(self):
        gusta={}
        for n in range(90):
            key=self.foto(date=n*10000)
            gusta[key]=bool(huella_de(n)@CENTRO>0)
        antes=pedir("modelos",dict(key=clave(0),revision=0))[1]
        self.assertEqual((antes["rating"]["action"],antes["consulted"]),("revisar",False))
        self.assertIn("bastantes votos",antes["rating"]["why"])
        self.assertFalse(criterio.RECORDS.exists(),"sin modelo no hay predicción que anotar")
        for n in range(70):
            respuesta=self.votar(clave(n),"guardar" if gusta[clave(n)] else "descartar")
        medida=pedir("aciertos")[1]
        self.assertEqual(medida["model"],60,"el primero sale con 60 votos; los siguientes se aprenden por detrás")
        self.assertGreater(medida["random"]["judged"],3)
        self.assertEqual(medida["duelo"]["gaussiano"]["judged"],medida["random"]["judged"])
        self.assertIsNotNone(respuesta["rating"])
        vista=pedir("modelos",dict(key=clave(80),revision=self.lee()["revision"]))[1]
        self.assertTrue(vista["consulted"])
        self.assertIn("regresion",vista["rating"])
        self.assertTrue(self.lote()["entries"][-1]["hash"])
        self.assertTrue(next(e for e in self.lote()["entries"] if e["hash"]==clave(80))["consulted"])
        voto_=self.votar(clave(80),"guardar")
        self.assertEqual((voto_["decision"]["consulted"],voto_["decision"]["suggestion"],voto_["rating"]),(True,vista["rating"]["action"],vista["rating"]))
        pendientes,descartes=self.lote("pendientes"),self.lote("descartes")
        self.assertTrue(pendientes["matching"]+descartes["matching"]<=19)
        self.assertTrue(all(e["fixed"]["action"]=="revisar" for e in pendientes["entries"]))

    def test_no_se_pide_una_prediccion_antes_de_tiempo(self):
        self.foto(huella_=False)
        self.assertEqual(pedir("modelos",dict(key=clave(0),revision=0))[0],409)
        self.assertEqual(pedir("modelos",dict(key=clave(5),revision=0))[0],404)
        self.mide(clave(0))
        self.assertEqual(pedir("modelos",dict(key=clave(0),revision=4))[0],409)
        self.assertEqual(pedir("modelos",dict(key=clave(0),revision=0))[0],200)

    def test_el_filtro_de_basura_vale_desde_el_primer_dia(self):
        papel,otra=self.foto(basurilla=True),self.foto()
        for key in (papel,otra):
            self.cuenta(key,caras=0,cuerpos=0,medios=0)
        self.assertEqual(pedir("modelos",dict(key=papel,revision=0))[1]["rating"]["action"],"descartar")
        self.assertEqual([e["hash"] for e in self.lote("descartes")["entries"]],[papel])
        self.assertEqual(self.lote("pendientes")["entries"],[],"sin modelo todo son dudas: no hay nada que filtrar")


class Falso:
    """Modelo de mentira: la nota y la decisión las fija cada prueba."""
    votes=100
    def scores(self,pares):
        return [k for k,_ in pares]


class Filtros(Servidor):
    def setUp(self):
        super().setUp()
        self.notas={}
        self.cambia(criterio,"recent",lambda *a:Falso())
        self.cambia(criterio,"decide",lambda etiquetas,p,nota,key=None,junk=None:dict(action=self.notas[key][0],visual=self.notas[key][1],why="x"))

    def nueva(self,date,action="revisar",visual=.5,**extra):
        key=self.foto(date=date,**extra)
        self.notas[key]=(action,visual)
        return int(key,16)

    def votadas(self,*lista,**extra):
        self.guarda(perfil(decisions={clave(n):voto(reason=r,**extra) for n,r in lista}))

    def comprueba(self,focus,esperado):
        for orden,posiciones in esperado.items():
            self.assertEqual(pedir("orden-filtro/"+orden)[0],200)
            r=self.lote(focus)
            self.assertEqual((r["order"],[e["position"] for e in r["entries"]],r["matching"]),(orden,posiciones,len(posiciones)))

    def test_orden_de_cada_lista(self):
        a,b,c,d=self.nueva(300,visual=.5),self.nueva(100,visual=.7),self.nueva(200,visual=.55),self.nueva(100,visual=.4)
        self.comprueba("pendientes",dict(fecha=[b,d,c,a],reciente=[a,c,b,d],nota=[a,c,d,b]))
        self.votadas((a,"ya"),(b,""),(c,""))
        self.comprueba("votadas",dict(fecha=[b,c,a],reciente=[a,c,b],nota=[c,b,a]))
        for n,visual in ((a,.1),(b,.3),(c,.02)):
            self.notas[clave(n)]=("descartar",visual)
        self.votadas()
        self.comprueba("descartes",dict(fecha=[b,c,a],reciente=[a,c,b],nota=[c,a,b]))
        self.assertEqual((pedir("orden-filtro/azar")[0],pedir("lote",dict(focus="otra"))[0],cola.order()),(404,400,"fecha"))

    def test_que_entra_en_descartes(self):
        a=self.nueva(1,"descartar")
        self.nueva(2)
        self.nueva(3,"guardar")
        votada=self.nueva(4,"descartar")
        self.nueva(5,"descartar",miniatura=False)
        self.nueva(6,"descartar",huella_=False)
        self.nueva(7,"descartar",gone=True)
        self.votadas((votada,""))
        self.assertEqual(self.posiciones("descartes"),[a])

    def test_tope_de_200_despues_de_ordenar(self):
        filas=[dict(id=str(n),key=clave(n),date=1000-n,burst="") for n in range(230)]
        biblioteca.write_json(biblioteca.MANIFEST,filas)
        for f in filas:
            biblioteca.write(biblioteca.path(f),b"x")
            self.mide(f["key"])
            self.notas[f["key"]]=("descartar",.1)
        biblioteca.forget()
        r=self.lote("descartes")
        self.assertEqual((len(r["entries"]),r["matching"]),(200,230))
        self.assertEqual([e["position"] for e in r["entries"]],list(range(229,29,-1)))

    def test_el_disco_se_consulta_por_carpetas(self):
        for n in range(30):
            self.nueva(n,"descartar",huella_=n%5!=0)
        biblioteca.photos()
        with mock.patch.object(Path,"is_file",side_effect=AssertionError("foto a foto")),mock.patch.object(Path,"exists",side_effect=AssertionError("foto a foto")), \
             mock.patch.object(servidor.os,"listdir",wraps=servidor.os.listdir) as leidas,mock.patch.object(servidor.profesor,"observation",lambda k:None), \
             mock.patch.object(servidor.basura,"tally",lambda d:dict(flagged=0,kept=0)),mock.patch.object(servidor.basura,"junk",lambda k:False), \
             mock.patch.object(criterio,"recognised",lambda *a:set()),mock.patch.object(personas,"memberships",lambda k:[]):
            r=servidor.filtered_with(Falso(),perfil(),"descartes")
        self.assertEqual([x["position"] for x in r],[n for n in range(30) if n%5!=0])
        self.assertLessEqual(leidas.call_count,4)


class Sueltas(Servidor):
    """Fotos elegidas a mano, que no están en la fototeca."""
    def imagen(self,tipo="JPEG",**extra):
        salida=io.BytesIO()
        Image.new("RGB",(2000,1000),(200,60,40)).save(salida,tipo,**extra)
        return salida.getvalue()

    def test_se_ven_giradas_y_sin_datos_de_la_camara(self):
        girada=Image.Exif()
        girada[0x0112]=6
        girada[0x010F]="Cámara de prueba"
        blob=self.imagen(exif=girada)
        self.assertEqual(pedir("foto/preview",cuerpo=blob)[0],200)
        vista=Image.open(io.BytesIO(motor.preview(motor.open_image(io.BytesIO(blob)))))
        self.assertEqual((vista.size,dict(vista.getexif())),((800,1600),{}))

    @unittest.skipUnless(shutil.which("sips"),"solo en macOS")
    def test_heic(self):
        with tempfile.TemporaryDirectory() as carpeta:
            origen,heic=Path(carpeta,"a.jpg"),Path(carpeta,"a.heic")
            origen.write_bytes(self.imagen())
            subprocess.run(["sips","-s","format","heic",str(origen),"--out",str(heic)],capture_output=True)
            if not heic.exists():
                self.skipTest("este Mac no ha podido crear un HEIC")
            vista=motor.open_image(io.BytesIO(heic.read_bytes()))
        self.assertEqual(vista.size,(1600,800))
        self.assertLess(max(abs(a-b) for a,b in zip(vista.getpixel((800,400)),(200,60,40))),12)

    def test_lo_que_no_es_una_imagen_se_dice(self):
        codigo,texto=pedir("foto/preview",cuerpo=b"no soy una foto")
        self.assertEqual(codigo,422)
        self.assertIn("No puedo leer",str(texto))
        self.assertEqual(pedir("foto/tags",cuerpo=self.imagen())[0],404,"sin Gemma no hay etiquetas")


class Memoria(Servidor):
    def test_guarda_criterios_y_nombres(self):
        nuevo={**perfil(regla(["Mascota "," #Perro"],"guardar")),"revision":0}
        codigo,r=pedir("guardar",nuevo)
        self.assertEqual((codigo,r["profile"]["revision"],r["profile"]["rules"][0]["include"]),(200,1,["mascota","perro"]))
        self.assertEqual(self.lee(),r["profile"])
        self.assertEqual(r["reindex"],False)
        self.assertTrue(pedir("guardar",{**r["profile"],"rules":[regla(["acuario"])]})[1]["reindex"],"una etiqueta nueva para Gemma")

    def test_no_acepta_cualquier_cosa(self):
        for malo in (dict(rules=[regla([],topic="Vacía")]),dict(identities={"p1":"nora"}),dict(decisions={"x":voto()}),dict(version=1),
                     dict(rules=[regla(["@viaje"],travel=dict(destination="Ningunsitio",start="2020-01-01",end="2020-01-02",zone="UTC",probable=True))]),
                     dict(rules=[regla(["viaje"],travel=dict(destination="Perú",start="2020-01-01",end="2020-01-02",zone="UTC",probable=True))])):
            self.assertEqual(pedir("guardar",{**perfil(),"revision":0,**malo})[0],422,malo)
        self.assertFalse(servidor.STATE.exists())

    def test_dice_que_le_falta_a_cada_criterio(self):
        falta=lambda *include,**datos:servidor.missing(regla(list(include)),{**perfil(),**datos})
        self.assertIn("Gemma",falta("mascota"))
        self.assertEqual((falta("parece basura"),falta("@nora a solas"),falta("@viaje perú")),("","",""))
        self.assertIn("«Greta»",falta("@greta a solas"))
        self.assertIn("modelos de caras",falta("@nora sin mí"))
        with mock.patch.object(rostros,"available",lambda:True):
            self.assertIn("«Yo»",falta("@nora sin mí",identities={"p1":"@nora"}))
            self.assertIn("midiendo",falta("@nora sin mí"))
            with mock.patch.object(personas,"gallery",lambda a:([0]*personas.ENOUGH,[],[])):
                self.assertEqual(falta("@nora sin mí"),"")
        with mock.patch.object(profesor,"available",lambda:True):
            self.assertEqual(falta("mascota"),"")
        self.guarda({**motor.initial(),"rules":[regla(["mascota"]),regla(["comida"],active=False)]})
        self.assertEqual(list(pedir("propuestas")[1]["waiting"]),["r-mascota"])

    def test_interpretar(self):
        self.guarda(perfil())
        ver=lambda texto,**extra:pedir("interpretar",dict(text=texto,**extra))
        self.assertEqual(ver("Borrar siempre que salga Nora sola")[1]["include"],["@nora a solas"])
        self.assertEqual(ver("Guarda las fotos de perros")[1]["include"],[],"sin Qwen, un borrador para completar")
        self.assertEqual(ver("Viaje a Perú en 2018",detectTrip=True)[1]["visits"],[])
        self.assertEqual(ver("Mi viaje de verano",detectTrip=True),(422,"Indica un destino concreto, por ejemplo «Viaje a Islandia en 2019»."))


class Medir(Servidor):
    """Lo votado al azar, lo votado por fecha y lo que elige el modelo se cuentan por separado."""
    def anota(self,n,gaussiano,regresion,cerca=False):
        biblioteca.write_json(criterio.record_file(clave(n)),dict(rating=dict(action=gaussiano,regresion=dict(action=regresion)),near=cerca,votes=60))

    def test_cada_voto_en_su_cuenta(self):
        for n in range(9):
            self.foto(date=n*100)
        votos={}
        def pon(n,gaussiano,regresion,humano,cerca=False,**extra):
            votos[clave(n)]=voto(humano,**extra)
            self.anota(n,gaussiano,regresion,cerca)
        pon(0,"descartar","revisar","descartar",teacher=dict(action="guardar",why="x"))
        pon(1,"guardar","guardar","descartar",firstVote="guardar")
        pon(2,"guardar","guardar","revisar")
        pon(3,"guardar","guardar","guardar",cerca=True)
        pon(4,"descartar","guardar","guardar",porFecha=True,cerca=True)
        pon(5,"descartar","descartar","guardar",filtro="descartes")
        pon(6,"revisar","revisar","descartar",filtro="pendientes")
        votos[clave(7)]=voto("guardar")
        r=servidor.results(self.filas,votos)
        cuenta=lambda **c:{**dict(judged=0,hits=0,doubts=0,discard=0,bad=0),**c}
        self.assertEqual(r["random"],cuenta(judged=2,hits=2,discard=1),"cuenta lo primero que votaste")
        self.assertEqual(r["porFecha"],cuenta(judged=1,discard=1,bad=1))
        self.assertEqual(r["teacher"],cuenta(judged=1))
        self.assertEqual(r["porFiltro"],dict(pendientes=dict(judged=1,kept=0),descartes=dict(judged=1,kept=1)))
        self.assertEqual(r["duelo"],dict(gaussiano=cuenta(judged=3,hits=2,discard=2,bad=1),regresion=cuenta(judged=3,hits=2,doubts=1)))
        self.assertEqual(r["skipped"],2,"la duda y la toma casi igual")


if __name__=="__main__":
    unittest.main()
