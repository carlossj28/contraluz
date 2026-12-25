"""Cómo aprende y decide: el proceso gaussiano manda, la regresión se compara y tus reglas tienen la última palabra."""
import json
import threading
import time
import unittest
from unittest import mock

import numpy as np

from base import A, Prueba, cara, clave, perfil, regla
import basura
import criterio
import gaussiano
import huella

N=160
azar=np.random.default_rng(3)
FOTOS=azar.normal(size=(400,24))
FOTOS/=np.linalg.norm(FOTOS,axis=1)[:,None]
GUSTA=(FOTOS[:,0]*FOTOS[:,1]>0)|(FOTOS[:,2]>.25)   # Un gusto que una suma de pesos no puede aprender entera.
Score=criterio.Score
BAJA,MEDIA,ALTA=Score(.05,.2,.7),Score(.5,.2,.7),Score(.9,.2,.7)


def votos(ns):
    return dict(rules=[],identities={},decisions={clave(n):dict(action="guardar" if GUSTA[n] else "descartar",date=f"2026-{n:04d}") for n in ns})


class Aprende(Prueba):
    """400 fotos inventadas, con un viaje en una de cada nueve."""
    def setUp(self):
        super().setUp()
        huella.PRINTS.mkdir(parents=True)
        for n in range(400):
            huella.file(clave(n)).touch()
        self.nombrada=False
        for objeto,nombre,valor in [
                (huella,"read",lambda k:FOTOS[int(k,16)].astype("f4") if int(k,16)<400 else None),
                (huella,"sessions",lambda ks:np.array([int(k,16)//4 for k in ks])),
                (criterio,"library",lambda:{clave(n):dict(key=clave(n),date=n*100,burst="") for n in range(400)}),
                (criterio,"recognised",lambda k,p,v=None:({"@viaje"} if int(k,16)%9==0 else set())|({"@nora"} if self.nombrada and int(k,16)%5==0 else set())),
                (criterio.aprendizaje,"contextualize",lambda p:p),(basura,"looks",lambda k:False)]:
            self.cambia(objeto,nombre,valor)


class Gaussiano(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x=np.hstack([FOTOS*3,np.random.default_rng(9).random((400,3))<.2]).astype(float)
        cls.y=GUSTA[:300]
        cls.m=gaussiano.Gaussian().fit(cls.x[:300],cls.y)
        cls.p=cls.m.predict_proba(cls.x[300:])

    def test_cumple_las_ecuaciones(self):
        K,k=gaussiano.kernel(self.x[:300],self.x[:300]),gaussiano.kernel(self.x[:300],self.x[300:])
        d=((self.x[:300,None]-self.x[None,300:])**2).sum(2)
        np.testing.assert_allclose(k,4*np.exp(-d/2),atol=1e-12)
        p=self.y-self.m.pull
        np.testing.assert_allclose(np.log(p/(1-p)),K@self.m.pull,atol=1e-4)
        varianza=4-(k*np.linalg.solve(K+np.diag(1/(p*(1-p))),k)).sum(0)
        media=k.T@self.m.pull
        t=np.linspace(-9,9,4001)[:,None]
        exacta=(np.exp(-t*t/2)/(1+np.exp(-(media+t*np.sqrt(varianza))))).sum(0)/np.exp(-t*t/2).sum()
        np.testing.assert_allclose(self.p[:,1],exacta,atol=1e-3)
        np.testing.assert_allclose(self.p.sum(1),1)

    def test_igual_que_scikit(self):
        from sklearn.gaussian_process import GaussianProcessClassifier
        from sklearn.gaussian_process.kernels import RBF, ConstantKernel
        otro=GaussianProcessClassifier(ConstantKernel(4)*RBF(1.),optimizer=None).fit(self.x[:300],self.y)
        otro.base_estimator_.L_=np.tril(otro.base_estimator_.L_)
        np.testing.assert_allclose(self.p[:,1],otro.predict_proba(self.x[300:])[:,1],atol=1e-5)


class LosDos(Aprende):
    def test_decide_el_gaussiano_y_la_regresion_acompana(self):
        m=criterio.train(votos(range(N)))
        notas=[m.score(clave(n),set()) for n in range(N,400)]
        acierto=lambda ps:np.mean([(p>.5)==GUSTA[n] for p,n in zip(ps,range(N,400))])
        self.assertGreater(acierto([x.p for x in notas]),acierto([x.rival.p for x in notas]))
        self.assertGreater(acierto([x.p for x in notas]),.55)
        self.assertIsNone(notas[0].rival.rival)

    def test_en_bloque_da_lo_mismo_que_una_a_una(self):
        m=criterio.train(votos(range(N)))
        pares=[(clave(n),{"@viaje"} if n%9==0 else set()) for n in [5,399,250,17,300]]+[(clave(999),set())]
        bloque=m.scores(pares)
        self.assertIsNone(bloque[-1])
        for (k,t),x in zip(pares[:-1],bloque):
            y=m.score(k,t)
            np.testing.assert_allclose([x.p,x.low,x.high,x.rival.p],[y.p,y.low,y.high,y.rival.p],atol=1e-5)
        self.assertEqual((bloque[0].p,m.scores([])),(m.unseen[clave(5)],[]))

    def test_una_foto_votada_se_puntua_sin_haberla_visto(self):
        m=criterio.train(votos(range(N)))
        vistas=m.main.predict(np.stack([huella.read(clave(n)) for n in range(N)]),[()]*N)
        limpias=[m.score(clave(n),set()).p for n in range(N)]
        self.assertGreater(np.abs(vistas-limpias).mean(),.05)

    def test_cada_uno_con_su_margen(self):
        q=np.linspace(0,1,400)
        v=np.random.default_rng(1).random(400)<q
        bajos=[criterio.limits(q,v,m)[0] for m in (.02,.04,.05,.2)]
        self.assertEqual(bajos,sorted(bajos))
        self.assertLess(bajos[0],bajos[-1])
        m=criterio.train(votos(range(N)))
        y=np.array([GUSTA[int(k,16)] for k in m.unseen])
        self.assertEqual((m.low,m.high),criterio.limits(m.main.unseen,y,.04))
        self.assertEqual((m.rival.low,m.rival.high),criterio.limits(m.rival.unseen,y,.05))

    def test_cuando_hay_votos_bastantes(self):
        si,no=[n for n in range(400) if GUSTA[n]],[n for n in range(400) if not GUSTA[n]]
        self.assertIsNone(criterio.train(votos([])))
        self.assertIsNone(criterio.train(votos(si[:40]+no[:19])),"faltan noes")
        self.assertIsNone(criterio.train(votos(si[:29]+no[:30])),"faltan votos")
        self.assertEqual(criterio.train(votos(si[:40]+no[:20])).votes,60)
        with mock.patch.object(huella,"sessions",lambda ks:np.zeros(len(ks),int)):
            criterio._train.cache_clear()
            self.assertIsNone(criterio.train(votos(si[:40]+no[:20])),"todas del mismo rato")

    def test_las_dudas_no_ensenan(self):
        p=votos(range(N))
        p["decisions"][clave(3)]["action"]="revisar"
        self.assertNotIn(clave(3),criterio.train(p).unseen)


class SinEsperar(Aprende):
    def solo_lo_ya_aprendido(self):
        return mock.patch.object(criterio,"_train",side_effect=AssertionError("no debería esperar"))

    def test_se_predice_con_el_ultimo_terminado(self):
        a=criterio.train(votos(range(N)))
        with self.solo_lo_ya_aprendido():
            self.assertIs(criterio.recent(votos(range(N+criterio.LAG))),a)
            nota=criterio.record(votos(range(N+3)),clave(N+50),[])
            self.assertEqual(nota["votes"],N)
            self.assertIn("regresion",nota["rating"])
            self.assertEqual(criterio.score(votos(range(N+3)),clave(N+1)).p,a.score(clave(N+1),set()).p)
        self.assertEqual(json.loads(criterio.record_file(clave(N+50)).read_text()),nota)
        criterio.train(votos(range(N+60)))
        self.assertEqual(criterio.record(votos(range(N+60)),clave(N+50),[]),nota,"una anotación no se reescribe")

    def test_aprende_si_se_ha_quedado_muy_atras(self):
        criterio.train(votos(range(N)))
        self.assertEqual(criterio.recent(votos(range(N+criterio.LAG+1))).votes,N+criterio.LAG+1)

    def test_la_prediccion_previa_nunca_conoce_su_voto(self):
        criterio.train(votos(range(N)))
        self.assertEqual(criterio.record(votos(range(N)),clave(7),[])["votes"],N-1)

    def test_un_nombre_nuevo_se_aprende_por_detras(self):
        a=criterio.train(votos(range(N)))
        self.nombrada=True
        with mock.patch.object(criterio,"learn_soon") as pide:
            self.assertIs(criterio.recent(votos(range(N))),a)
            self.assertEqual(pide.call_count,1)
            criterio.train(votos(range(N)))
            self.assertIsNot(criterio.recent(votos(range(N))),a)
            self.assertEqual(pide.call_count,1,"ya está al día")

    def test_un_solo_aprendizaje_a_la_vez_y_nunca_se_pierde_el_ultimo_voto(self):
        hechos,dentro=[],[0,0]
        def lento(p):
            dentro[0]+=1
            dentro[1]=max(dentro)
            time.sleep(.03)
            hechos.append(p["n"])
            dentro[0]-=1
        with mock.patch.object(criterio,"train",lento):
            for _ in range(4):
                hechos.clear()
                hilos=[threading.Thread(target=criterio.learn,args=(dict(n=n),)) for n in range(12)]
                for h in hilos:
                    h.start()
                    time.sleep(.003)
                criterio.learn(dict(n=99))
                for h in hilos:
                    h.join()
                limite=time.time()+2
                while hechos[-1]!=99 and time.time()<limite:
                    time.sleep(.01)
                self.assertEqual(hechos[-1],99)
                self.assertLess(len(hechos),9)
        self.assertEqual(dentro[1],1)

    def test_quien_llega_con_otro_en_marcha_no_espera(self):
        suelta,empezado=threading.Event(),threading.Event()
        def bloqueado(p):
            empezado.set()
            suelta.wait(5)
        with mock.patch.object(criterio,"train",bloqueado):
            h=threading.Thread(target=criterio.learn,args=({},))
            h.start()
            empezado.wait(5)
            t=time.time()
            criterio.learn({})
            self.assertLess(time.time()-t,.5)
            suelta.set()
            h.join()

    def test_aprender_cede_el_paso_a_las_listas(self):
        empiezan,real=[],criterio.fit
        def lento(*x):
            empiezan.append(time.time())
            time.sleep(.03)
            return real(*x)
        with mock.patch.object(criterio,"fit",lento):
            h=threading.Thread(target=criterio.train,args=(votos(range(N)),))
            h.start()
            while not empiezan:
                time.sleep(.001)
            with criterio.quiet:
                time.sleep(.1)
                a=len(empiezan)
                time.sleep(.2)
                self.assertEqual(len(empiezan),a,"acaba lo que tenía entre manos y espera")
            h.join(30)
        self.assertGreater(len(empiezan),a)


class Decide(Prueba):
    def va(self,tags,nota,*reglas,key=None,**extra):
        return criterio.decide(tags,perfil(*reglas),nota,key,**extra)

    def test_sin_reglas_manda_la_nota(self):
        self.assertEqual([self.va(["paisaje"],n)["action"] for n in (BAJA,MEDIA,ALTA)],["descartar","revisar","guardar"])
        self.assertEqual(self.va([],None)["action"],"revisar")
        self.assertIn("bastantes votos",self.va([],None)["why"])

    def test_sin_modelo_opinan_las_etiquetas_de_gemma(self):
        for tags,action in ((["personas","retrato"],"guardar"),(["captura","chat"],"descartar"),(["documento"],"revisar")):
            with self.subTest(tags):
                r=self.va(tags,None)
                self.assertEqual((r["action"],r["visual"]),(action,.5))
                self.assertIn("Gemma",r["why"])
        self.assertNotEqual(self.va(["captura","personas"],None)["action"],"descartar","si sale alguien, no")

    def test_tus_reglas_mandan(self):
        comida=regla(["comida"])
        nora=regla(["@nora"],"guardar")
        self.assertEqual(self.va(["comida"],MEDIA,comida)["action"],"descartar")
        self.assertEqual(self.va(["comida"],ALTA,comida)["action"],"revisar","si el modelo la guardaría, pregunta")
        self.assertEqual(self.va(["@nora","comida"],BAJA,comida,nora)["action"],"guardar","las que nombran a alguien pesan más")
        self.assertEqual(self.va(["@nora"],BAJA,{**nora,"active":False})["action"],"descartar")
        self.assertEqual(self.va(["mar","sol"],MEDIA,regla(["mar"]),regla(["sol"],"guardar"))["action"],"revisar","en conflicto")
        self.assertEqual(self.va(["comida","personas"],BAJA,regla(["comida"],exclude=["personas"]))["action"],"revisar","una excepción frena el descarte")

    def test_a_solas_manda_sobre_lo_aprendido(self):
        sola=regla(["@nora a solas"])
        self.reconoce(A,cara("p1",.2))
        self.cuenta(A)
        self.describe(A,"Retrato de una mujer")
        for nota in (BAJA,MEDIA,ALTA):
            self.assertEqual(self.va(["@nora","personas"],nota,sola,key=A)["action"],"descartar")
        self.assertEqual(self.va(["@nora","@yo","personas"],MEDIA,sola,key=A)["action"],"revisar")
        self.assertEqual(self.va(["@nora"],MEDIA,sola,regla(["@nora"],"guardar"),key=A)["action"],"descartar","lo concreto gana a lo general")
        viaje=regla(["@viaje perú"],"guardar",travel=dict(destination="Perú"))
        with mock.patch("viajes.travel_tags",lambda *a:[]):
            self.assertEqual(self.va(["@nora","@viaje perú"],MEDIA,sola,viaje,key=A)["action"],"revisar","choca con un viaje que guardas")

    def test_sin_gemma_a_solas_se_propone_pero_no_se_descarta(self):
        self.reconoce(A,cara("p1",.2))
        self.cuenta(A)
        r=self.va(["@nora"],BAJA,regla(["@nora a solas"]),key=A)
        self.assertEqual(r["action"],"revisar")
        self.assertIn("no he podido comprobar",r["why"])
        self.assertEqual(self.va(["@nora"],BAJA,regla(["@nora a solas"],"guardar"),key=A)["action"],"guardar")

    def test_una_persona_con_reglas_propias_no_se_descarta_por_la_nota(self):
        self.assertEqual(self.va(["@nora","personas"],BAJA,regla(["@nora sin mí"],exclude=["@yo"]))["action"],"revisar")
        self.assertEqual(self.va(["@iris","personas"],BAJA,regla(["@nora sin mí"]))["action"],"descartar")

    def test_la_valoracion_lleva_las_dos_opiniones(self):
        r=self.va(["paisaje"],Score(.9,.2,.7,Score(.1,.2,.6)))
        self.assertEqual((r["action"],r["regresion"]),("guardar",dict(action="descartar",visual=.1)))
        r=self.va(["@nora"],Score(.5,.2,.7,Score(.4,.2,.6)),regla(["@nora"]))
        self.assertEqual((r["action"],r["regresion"]["action"]),("descartar","descartar"))
        self.assertNotIn("regresion",self.va(["paisaje"],ALTA))

    def test_tomas_casi_iguales(self):
        a,b,c,d=self.foto(date=100),self.foto(date=114),self.foto(date=500,burst="r"),self.foto(date=900,burst="r")
        self.assertTrue(criterio.near(a,[b]))
        self.assertTrue(criterio.near(c,[d]))
        self.assertFalse(criterio.near(a,[c,d]))
        self.assertFalse(criterio.near(a,[]))


if __name__=="__main__":
    unittest.main()
