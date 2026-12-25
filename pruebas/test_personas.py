"""Quién sale, si va a solas y si tú no estás. Con lo que darían Fotos, los detectores y los modelos de caras."""
import io
import json
import unittest

import numpy as np
from PIL import Image

from base import A, B, C, NOMBRES, Prueba, cara, pedir, perfil, regla, voto
import biblioteca
import compania
import contexto
import criterio
import personas
import rostros

NORA=["c",.35,.1,.3,.8]          # Tipo, x, y, ancho y alto, de 0 a 1 y desde abajo, como los da Apple.
OTRO=["c",.02,.1,.3,.8]          # Alguien de su tamaño a su lado: su cabeza cae en (.17,.8).
SU_CARA,OTRA_CARA=(.5,.8),(.17,.8)
SOLA=regla(["@nora a solas"])
SIN=regla(["@nora sin mí"],exclude=["@yo"])


class Quien(Prueba):
    """La única persona que importa según Fotos."""
    def es(self,*caras):
        self.reconoce(A,*caras)
        return personas.subject(A,NOMBRES)

    def test_lo_que_no_cuenta_como_otra_persona(self):
        self.assertEqual(self.es(cara("x",0),cara("p1",.155)),"@nora","un cuerpo sin cara al fondo")
        self.assertEqual(self.es(cara("p1",.2),cara("x",.04)),"@nora","una cara pequeña al fondo")
        self.assertEqual(self.es(cara("p1",.2),cara("p5",.2)),"@nora","dos grupos con el mismo nombre")

    def test_lo_que_si_cuenta(self):
        for otra in (.072,.2,.4):
            self.assertIsNone(self.es(cara("p1",.2),cara("x",otra)),otra)
        self.assertIsNone(self.es(cara("p1",.2),cara("p3",0)))
        self.assertIsNone(self.es(cara("p1",0),cara("x",.05)))
        self.assertIsNone(self.es(cara("x",.1)))
        self.assertIsNone(self.es())


class Cuerpos(Prueba):
    def rival(self,*cajas,punto=SU_CARA):
        biblioteca.write_json(compania.boxes(A),list(cajas))
        return compania.rival(A,punto)

    def test_tamano_del_mayor_de_los_demas(self):
        self.assertIsNone(compania.rival(A,SU_CARA),"sin medir no se sabe")
        self.assertEqual((self.rival(),self.rival(NORA)),(0,0))
        self.assertAlmostEqual(self.rival(NORA,["c",.8,.5,.06,.16]),.2)
        self.assertGreater(self.rival(NORA,["c",.02,.1,.3,.85]),1)
        self.assertGreater(self.rival(["c",.45,.6,.1,.3],["c",0,0,.4,1]),3,"se mide respecto a ella, no al mayor")
        self.assertEqual(self.rival(NORA,["c",.36,.1,.28,.7]),0,"el mismo cuerpo visto dos veces")
        self.assertEqual(self.rival(NORA,["m",.35,.5,.3,.4]),0)
        self.assertAlmostEqual(self.rival(["m",.35,.4,.3,.5],["m",.7,.4,.3,.5]),1)
        self.assertAlmostEqual(self.rival(NORA,["c",.8,.5,.06,.16],punto=None),.2)

    def ocultos(self,cajas,caras):
        biblioteca.write_json(compania.boxes(A),cajas)
        return compania.faceless(A,SU_CARA,caras)

    def test_quien_no_ensena_la_cara(self):
        self.assertEqual(self.ocultos([NORA,OTRO],[SU_CARA,OTRA_CARA]),0)
        self.assertEqual(self.ocultos([],[SU_CARA]),0)
        self.assertEqual(self.ocultos([NORA,OTRO],[SU_CARA]),1,"de espaldas a su lado")
        self.assertEqual(self.ocultos([NORA,["c",.4,0,.35,.95]],[SU_CARA]),1,"una cara no vale para dos cuerpos")
        self.assertEqual(self.ocultos([NORA,OTRO],[SU_CARA,(.17,.2)]),1,"una cara a los pies no es la suya")
        self.assertEqual(self.ocultos([NORA,["c",.8,.5,.06,.16]],[SU_CARA]),0,"la gente pequeña del fondo no cuenta")
        self.assertEqual(self.ocultos([NORA,["m",.35,.5,.3,.4],["m",.7,.45,.3,.4]],[SU_CARA]),1)

    def test_la_utilidad_de_apple_se_consulta_una_vez(self):
        a,b=self.foto(),self.foto()
        ruta=lambda k:str(biblioteca.PHOTOS/(k+".jpg"))
        veces=[]
        def corre(orden,**_):
            veces.append(orden[1:])
            return unittest.mock.Mock(stdout=f"{ruta(a)}\tc 0.700 0.100 0.200 0.300 0.400\tm 0.900 0.1 0.2 0.3 0.4\tc 0.300 0 0 1 1\n/otra\tc 0.9 0 0 1 1\n")
        self.cambia(compania,"TOOL",biblioteca.WORK)
        with unittest.mock.patch.object(compania.subprocess,"run",corre):
            compania.measure(self.filas)
            compania.measure(self.filas[:1])
        self.assertEqual(json.loads(compania.boxes(a).read_text()),[["c",.1,.2,.3,.4],["m",.1,.2,.3,.4]])
        self.assertFalse(compania.boxes(b).exists())
        self.assertEqual(veces,[["--cajas",ruta(a),ruta(b)]])


class Recuento(Prueba):
    """Si se ve a una sola persona: sí, no, o falta que Gemma lo confirme."""
    def sola(self,**conteo):
        self.reconoce(A,cara("p1",.2))
        self.cuenta(A,**conteo)
        return personas.single_face(A)

    def test_sin_gemma_no_se_da_por_seguro(self):
        self.reconoce(A,cara("p1",.2))
        self.assertIs(personas.single_face(A),False,"sin contar")
        self.assertIsNone(self.sola())
        self.assertIsNone(self.sola(yunet=1))
        self.assertIs(self.sola(caras=2),False)
        self.assertIs(self.sola(yunet=2),False)
        self.assertIs(self.sola(caras=0,cuerpos=0,medios=0),False)

    def test_gemma_lo_confirma_o_lo_niega(self):
        self.describe(A,"Retrato de una mujer sonriendo en la calle")
        self.assertIs(self.sola(),True)
        self.assertIsNone(self.sola(caras=1,yunet=0),"YuNet no le ve la cara")
        self.describe(B,"Una pareja posa junto al mar")
        self.reconoce(B,cara("p1",.2))
        self.cuenta(B)
        self.assertIs(personas.single_face(B),False)

    def test_dos_reconocidas_no_es_una(self):
        self.reconoce(A,cara("p1",.2),cara("p2",.2))
        self.cuenta(A)
        self.assertIs(personas.single_face(A),False)

    def test_yunet_completa_lo_que_ya_estaba_contado(self):
        key=self.foto(caras=[cara("p1",.2)])
        self.cambia(compania,"TOOL",biblioteca.WORK)
        def corre(orden,**_):
            return unittest.mock.Mock(stdout="".join(f"{f}\t1\t1\t1\n" for f in orden[1:]))
        with unittest.mock.patch.object(compania.subprocess,"run",corre):
            self.assertEqual((compania.ensure(self.filas),compania.ensure(self.filas)),(1,0))
            self.assertIsNone(compania.seen(key)["yunet"])
            with unittest.mock.patch.multiple(rostros,available=lambda:True,count=lambda f:2):
                self.assertEqual((compania.ensure(self.filas),compania.ensure(self.filas)),(1,0))
        self.assertEqual(compania.seen(key)["yunet"],2)


class ASolas(Prueba):
    def tags(self,labels,key=A,*rules):
        return personas.portrait_context(labels,perfil(*rules),key)

    def prepara(self,*caras,gemma="no",cajas=(NORA,)):
        self.reconoce(A,*caras)
        biblioteca.write_json(compania.boxes(A),list(cajas))
        if gemma:
            biblioteca.write(compania.company(A),gemma)

    def test_una_sola_persona_y_nadie_mas(self):
        for persona,nombre in (("p1","@nora"),("p3","@yo")):
            self.prepara(cara(persona,.2))
            self.assertIn(nombre+" a solas",self.tags([nombre,"personas"]))
            self.assertNotIn(contexto.UNCONFIRMED,self.tags([nombre,"personas"]))

    def test_con_alguien_mas_no(self):
        self.prepara(cara("p1",.2))
        for otro in ("@yo","@iris","@acompañada","@mi pareja"):
            with self.subTest(otro):
                self.assertNotIn("@nora a solas",self.tags(["@nora",otro]))
                self.assertNotIn("@nora a solas",self.tags(["@nora","@nora a solas",otro]))
        self.prepara(cara("p1",.2),gemma="sí")
        self.assertNotIn("@nora a solas",self.tags(["@nora"]))
        self.prepara(cara("p1",.2),cajas=(NORA,OTRO))
        self.assertNotIn("@nora a solas",self.tags(["@nora"]),"alguien de su tamaño, aunque Gemma diga que no")

    def test_si_quitas_a_la_persona_no_vuelve(self):
        self.prepara(cara("p1",.2))
        self.assertFalse(any(contexto.alone_person(t) for t in self.tags(["personas"])))

    def test_sin_gemma_queda_por_confirmar(self):
        self.prepara(cara("p1",.2),gemma=None)
        self.assertNotIn("@nora a solas",self.tags(["@nora"]),"mientras no se haya contado a la gente")
        self.cuenta(A)
        self.assertLessEqual({"@nora a solas",contexto.UNCONFIRMED},self.tags(["@nora"]))
        self.prepara(cara("p1",.2),gemma=None,cajas=(NORA,OTRO))
        self.assertNotIn("@nora a solas",self.tags(["@nora"]),"si ya se ve a otra persona, no hay nada que confirmar")

    def test_que_fotos_tiene_que_mirar_gemma(self):
        self.foto(n=10,date=3,caras=[cara("p1",.2),cara("x",0)])
        self.foto(n=11,date=2,caras=[cara("p2",.2)])
        self.foto(n=12,date=1,caras=[cara("p1",.2)])
        self.foto(n=13,date=0,caras=[cara("p1",.2),cara("p3",.2)])
        faltan=lambda *r,**x:[f["key"] for f in personas.to_count(perfil(*r,**x))]
        self.assertEqual(faltan(SOLA),[C,A])
        self.assertEqual(faltan(SOLA,decisions={C:voto()}),[A,C],"las ya votadas, al final")
        self.assertEqual((faltan(),faltan({**SOLA,"active":False}),faltan(SIN)),([],[],[]))
        biblioteca.write_json(compania.boxes(C),[NORA,OTRO])
        self.assertEqual(faltan(SOLA),[A],"si ya se ve a alguien de su tamaño no hace falta preguntar")
        self.describe(A,"Retrato de una mujer")
        self.cuenta(A)
        self.assertEqual(faltan(SOLA),[A],"hay dos en Fotos: no basta con el recuento")
        biblioteca.write(compania.company(A),"no")
        biblioteca.write_json(compania.boxes(A),[NORA])
        self.assertEqual(faltan(SOLA),[])


class SinTi(Prueba):
    """«Sin mí» solo se dice donde se te ha buscado y no estás."""
    def setUp(self):
        super().setUp()
        self.vistas=[]
        base=np.eye(128,dtype="float32")
        self.base=base
        nombres=np.array(["@yo"]*20+["@iris"]*20,dtype=object)
        self.cambia(personas,"gallery",lambda aliases:(np.repeat(base[:2],20,axis=0),nombres,np.array([""]*40,dtype=object)))
        self.cambia(rostros,"available",lambda:True)
        self.cambia(rostros,"extract",lambda row:None)
        self.cambia(rostros,"read",lambda row:(np.array([[x-.05,1-y-.05,.1,.1,.9] for (x,y),_ in self.vistas]).reshape(-1,5),
            np.array([s*base[0]+(1-s*s)**.5*base[5] for _,s in self.vistas],dtype="float32").reshape(-1,128)))
        self.foto(n=10)

    def busca(self,*otros,vistas=(),cajas=(NORA,)):
        self.reconoce(A,cara("p1",.2),*otros)
        self.vistas=[(SU_CARA,.1),*vistas]
        biblioteca.write_json(compania.boxes(A),list(cajas))
        compania.search(A).unlink(missing_ok=True)
        personas.look(self.filas,NOMBRES)
        r=json.loads(compania.search(A).read_text())
        return r["yo"],r["ocultos"],personas.without_me(A,NOMBRES)

    def test_un_desconocido_que_no_se_te_parece(self):
        self.assertEqual(self.busca(cara("x",.2,.17),vistas=[(OTRA_CARA,.2)],cajas=(NORA,OTRO)),(.2,0,True))

    def test_una_cara_como_la_tuya_aunque_fotos_no_la_vea(self):
        self.assertEqual(self.busca(cara("x",.2,.17),vistas=[(OTRA_CARA,.55)]),(.55,0,False))
        self.assertEqual(self.busca(vistas=[(OTRA_CARA,.55)]),(.55,0,False))
        self.assertEqual(self.busca(vistas=[(OTRA_CARA,personas.ALIKE)])[2],False)

    def test_la_cara_que_no_se_puede_comparar_queda_en_duda(self):
        self.assertEqual(self.busca(cara("x",.2,.17))[1:],(1,False))
        self.assertEqual(self.busca(cara("x",.02,.17))[1:],(0,True),"las del fondo no")

    def test_alguien_de_espaldas(self):
        self.assertEqual(self.busca(cajas=(NORA,OTRO)),(0,1,False))
        self.assertEqual(self.busca(cara("x",0),cajas=(NORA,OTRO))[1],1,"sin nombre no se sabe quién es")

    def test_solo_cuando_es_la_unica_con_nombre(self):
        self.reconoce(A,cara("p1",.2),cara("p2",.2))
        biblioteca.write_json(compania.boxes(A),[NORA])
        self.assertEqual(personas.look(self.filas,NOMBRES),0)
        self.reconoce(A,cara("p1",.2),cara("p3",.2))
        self.assertEqual(personas.look(self.filas,NOMBRES),0)

    def test_sin_datos_no_concluye_nada(self):
        self.reconoce(A,cara("p1",.2))
        self.assertEqual(personas.look(self.filas,NOMBRES),0,"sin medir los cuerpos")
        biblioteca.write_json(compania.boxes(A),[NORA])
        pocas=(self.base[:1],np.array(["@yo"],dtype=object),np.array([""],dtype=object))
        with unittest.mock.patch.object(personas,"gallery",lambda aliases:pocas):
            self.assertEqual(personas.look(self.filas,NOMBRES),0,"sin caras tuyas suficientes")
        self.assertFalse(personas.without_me(A,NOMBRES))

    def test_si_cambian_los_nombres_hay_que_volver_a_mirar(self):
        self.assertTrue(self.busca()[2])
        otros={**NOMBRES,"p9":"@yo"}
        self.assertFalse(personas.without_me(A,otros),"otro grupo tuyo")
        self.assertFalse(personas.without_me(A,{**NOMBRES,"p1":"@greta"}),"otro nombre para quien sale")
        self.assertTrue(personas.without_me(A,{**NOMBRES,"p4":"@bruno"}),"alguien que no está en la foto")
        self.assertEqual([r["key"] for r in personas.to_look({**perfil(SIN),"identities":otros})],[A])
        self.assertEqual(personas.look(self.filas,otros),1)
        self.assertTrue(personas.without_me(A,otros))

    def test_que_fotos_hay_que_mirar(self):
        faltan=lambda *r,**x:[f["key"][-1] for f in personas.to_look(perfil(*r,**x))]
        self.foto(n=11,caras=[cara("p2",.2)])
        self.foto(n=12,caras=[cara("p1",.2),cara("p3",.2)])
        self.foto(n=13,caras=[cara("p1",.2),cara("x",.2)])
        self.reconoce(A,cara("p1",.2))
        self.assertEqual(faltan(SIN),["a","d"])
        self.assertEqual(faltan(SIN,decisions={A:voto()}),["d"],"las votadas no hacen falta")
        self.assertEqual((faltan(),faltan({**SIN,"active":False}),faltan(SOLA)),([],[],[]))
        with unittest.mock.patch.object(rostros,"available",lambda:False):
            self.assertEqual(faltan(SIN),[])

    def test_la_regla_solo_se_aplica_si_no_estas(self):
        claro,medio,alto=(criterio.Score(p,.17,.75) for p in (.04,.5,.95))
        decide=lambda nota,*mas,reglas=(SIN,):criterio.decide(["@nora","personas",*mas],perfil(*reglas),nota,A)["action"]
        self.reconoce(A,cara("p1",.2))
        self.assertEqual((decide(medio),decide(alto)),("revisar","guardar"),"mientras falte mirarlo")
        self.assertTrue(self.busca()[2])
        self.assertEqual([decide(n) for n in (claro,medio,alto)],["descartar"]*3,"pediste proponerlas todas")
        for otro in ("@yo","@iris"):
            self.assertNotEqual(decide(medio,otro),"descartar",otro)
        self.assertNotEqual(decide(medio,reglas=({**SIN,"active":False},)),"descartar")
        viaje=regla(["@viaje islandia"],"guardar",travel=dict(destination="Islandia",start="2019-08-01",end="2019-08-02",zone="UTC",probable=True))
        with unittest.mock.patch("viajes.travel_tags",lambda *a:[]):
            self.assertEqual(decide(claro,"@viaje islandia",reglas=(SIN,viaje)),"revisar","choca con un viaje que guardas")
        self.assertEqual(decide(claro,"@olmo vega",reglas=(SIN,regla(["@olmo vega"],"guardar"))),"guardar")


class Galeria(Prueba):
    """Las caras de referencia salen de tus propias fotos con nombre."""
    def setUp(self):
        super().setUp()
        self.leidas=[]
        self.cambia(rostros,"available",lambda:True)
        def extrae(row):
            n=int(row["key"],16)
            vector=np.eye(128,dtype="float32")[[n%3]]
            rostros.VECTORS.mkdir(parents=True,exist_ok=True)
            with rostros.file(row).open("wb") as f:
                np.savez(f,boxes=np.array([[.45,.15,.1,.1,.9]],dtype="float32"),vectors=vector)
            self.leidas.append(n)
        self.cambia(rostros,"extract",lambda row:None if rostros.file(row).exists() else extrae(row))

    def test_se_miden_poco_a_poco_y_solo_las_de_cara_mas_grande(self):
        self.cambia(personas,"MOST",6)
        for n in range(30):
            self.foto(n=n,caras=[cara("p3" if n%3==0 else "p1" if n%3==1 else "sin nombre",.01*(n+1))])
        self.assertEqual(personas.study(NOMBRES,limit=5),5)
        self.assertEqual([personas.study(NOMBRES,limit=5) for _ in range(3)],[5,2,0])
        self.assertEqual(sorted(self.leidas),[n for n in range(30) if n%3!=2 and n>=12])
        vectores,nombres,_=personas.gallery(NOMBRES)
        self.assertEqual((len(vectores),sorted(set(nombres))),(12,["@nora","@yo"]))
        self.assertEqual(len(personas.gallery({"p3":"@yo"})[0]),6)

    def test_sugiere_solo_si_se_distingue(self):
        for n in range(12):
            self.foto(n=n,caras=[cara("p3" if n%3==0 else "p1" if n%3==1 else "x",.2)])
        nueva=self.foto(n=30)
        fila=self.filas[-1]
        self.assertEqual(personas.suggestions(fila,NOMBRES),[],"sin caras medidas no hay con qué comparar")
        personas.study(NOMBRES)
        self.assertEqual(personas.suggestions(fila,NOMBRES),["@yo"])
        self.reconoce(nueva,cara("p3",.2))
        self.assertEqual(personas.suggestions(fila,NOMBRES),[],"ya está puesta")

    def test_empareja_cada_cara_con_la_mas_cercana(self):
        caras=[cara("a",.1,.2,.8),cara("b",.1,.25,.8),cara("c",0)]
        cajas=np.array([[.21,.15,.1,.1,.9],[.15,.15,.1,.1,.9],[.8,.8,.1,.1,.9]])
        self.assertEqual(personas.pair(caras,cajas),{0:1,1:0})


class Grupos(Prueba):
    def test_panel_de_personas(self):
        def pinta(n):
            imagen=io.BytesIO()
            Image.new("RGB",(400,300),(n*8%255,90,140)).save(imagen,"JPEG")
            return imagen.getvalue()
        for n in range(6):
            self.foto(n=n,miniatura=n!=5,caras=[cara("p1",.1+n/100)]+([cara("p2",.2,.2)] if n<2 else [])+([cara("z",0)] if n==3 else []))
            if n!=5:
                biblioteca.write(biblioteca.path(self.filas[n]),pinta(n))
        fichas=personas.cards(perfil())
        self.assertEqual([(g["id"],g["total"],g["positions"]) for g in fichas],[("p1",6,[4,3,2,1,0]),("p2",2,[1,0])])
        self.assertEqual(personas.cards({**perfil(),"identities":{"p2":"@iris"}})[0]["id"],"p2","los que tienen nombre, primero")
        with Image.open(io.BytesIO(personas.crop("p1",4))) as recorte:
            self.assertEqual(recorte.size,(176,176))
        for persona,posicion in (("p1",5000),("nadie",0),("z",3)):
            with self.assertRaises(KeyError):
                personas.crop(persona,posicion)
        self.assertEqual([pedir(f"cara/p1/{n}")[0] for n in (4,5)],[200,404])

    def test_tus_correcciones_se_respetan(self):
        self.reconoce(A,cara("p1",.2),cara("p2",.1))
        self.assertEqual(personas.person_tags(A,NOMBRES),["@iris","@nora"])
        self.assertEqual(personas.person_tags(A,NOMBRES,["p2"]),["@nora"])
        self.assertEqual(criterio.recognised(A,perfil(),voto(ignorePeople=["p1"],context=["@bruno"])),{"@iris","@bruno"})


if __name__=="__main__":
    unittest.main()
