"""Gemma, si la instalas, trabaja por turnos: solo donde hace falta y sin estorbar a quien vota."""
import os
import time
import unittest

from base import Prueba, cara, clave, perfil, regla, voto
import biblioteca
import cola
import compania
import profesor


class Turnos(Prueba):
    def setUp(self):
        super().setUp()
        self.preguntas,self.descritas,self.falla=[],[],set()
        self.cambia(cola,"FIRST",0)
        self.cambia(profesor,"available",lambda:True)
        self.cambia(cola,"prepare",lambda filas:None)
        self.cambia(compania,"measure",lambda filas:None)
        self.cambia(profesor,"accompanied",self.pregunta)
        self.cambia(profesor,"review",self.mira)

    def pregunta(self,archivo):
        n=int(archivo.stem,16)
        self.preguntas.append(n)
        if n in self.falla:
            raise ValueError("dudosa")
        return False

    def mira(self,blob,rules=(),key=None):
        n=int(key,16)
        self.descritas.append(n)
        if n in self.falla:
            raise ValueError("incompleta")
        self.describe(key,"Un paisaje")

    def ponte(self,*reglas,votadas=(),reciente=False):
        self.guarda(perfil(*reglas,decisions={clave(n):voto() for n in votadas}))
        if not reciente:
            os.utime(cola.STATE,(time.time()-600,)*2)

    def test_por_donde_empieza(self):
        for fecha in (30,10,20,40):
            self.foto(date=fecha)
        self.ponte(votadas=[1])
        orden=lambda:[int(f["key"],16) for f in cola.turn(biblioteca.photos())]
        self.assertEqual(orden(),[2,0,3,1],"por fecha, y las ya votadas al final")
        self.cambia(cola,"AHEAD",1)
        self.assertEqual(orden(),[2,0,3,1])
        self.ponte(votadas=[1],reciente=True)
        self.assertEqual(orden(),[0,3,2,1],"mientras se vota, va por delante")

    def test_solo_pregunta_donde_una_regla_a_solas_puede_decidir(self):
        self.foto(caras=[cara("p1",.2)])
        self.foto(caras=[cara("p2",.2)])
        self.foto(caras=[cara("p1",.2)],miniatura=False)
        self.ponte()
        cola.attend()
        self.assertEqual(self.preguntas,[],"sin criterio «a solas» no hace falta")
        self.ponte(regla(["@nora a solas"]))
        cola.attend()
        cola.attend()
        self.assertEqual(self.preguntas,[0])
        self.assertEqual(compania.company(clave(0)).read_text(),"no")

    def test_una_respuesta_dudosa_no_se_repite_en_bucle(self):
        self.falla={0}
        for _ in range(3):
            self.foto(caras=[cara("p1",.2)])
        self.ponte(regla(["@nora a solas"]))
        with unittest.mock.patch("builtins.print"):
            cola.attend()
            cola.attend()
        self.assertEqual(sorted(self.preguntas),[0,1,2])
        self.assertFalse(compania.company(clave(0)).exists())

    def test_en_pausa_no_hace_nada(self):
        self.foto(caras=[cara("p1",.2)])
        self.ponte(regla(["@nora a solas"]))
        biblioteca.write(cola.PAUSE,b"")
        cola.attend()
        cola.run()
        self.assertEqual((self.preguntas,self.descritas),([],[]))

    def test_describe_todas_y_reintenta_una_vez_las_que_fallan(self):
        for n in range(13):
            self.foto(date=n)
        self.falla={4}
        self.ponte()
        with unittest.mock.patch("builtins.print"):
            cola.run()
        self.assertEqual(self.descritas,[*range(13),4])
        self.assertEqual(biblioteca.read_json(cola.REPORT),dict(total=13,done=12,errors=1,active=False))

    def test_sin_gemma_o_sin_fotos_no_arranca(self):
        cola.run()
        self.foto()
        self.ponte()
        with unittest.mock.patch.object(profesor,"available",lambda:False):
            cola.run()
        self.assertEqual(self.descritas,[])
        self.assertFalse(cola.REPORT.exists())


if __name__=="__main__":
    unittest.main()
