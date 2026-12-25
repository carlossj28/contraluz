"""El filtro incluido: qué marca, cuándo se calla y qué no puede hacer."""
import unittest

import numpy as np

from base import Prueba, cara, clave, huella_de, voto
import basura
import criterio
import motor


class Pesos(unittest.TestCase):
    def test_el_archivo_solo_lleva_numeros(self):
        self.assertEqual(set(basura.DATA),{"huella","ejemplos","ruido","sesgo","pesos"})
        self.assertEqual((basura.WEIGHTS.shape,basura.DATA["ruido"]),((768,),{"epsilon":2,"delta":1e-05}))
        self.assertTrue(np.isfinite(basura.WEIGHTS).all())

    def test_las_huellas_de_prueba_valen(self):
        marca=lambda h:h @ basura.WEIGHTS+basura.DATA["sesgo"]>0
        self.assertTrue(marca(huella_de(1,True)))
        self.assertFalse(any(marca(huella_de(n)) for n in range(300)))


class Marca(Prueba):
    def test_solo_si_no_se_ve_a_nadie(self):
        papel,normal=self.foto(basurilla=True),self.foto()
        self.assertTrue(basura.looks(papel))
        self.assertFalse(basura.junk(papel),"mientras no se haya mirado si hay alguien")
        for conteo,vale in ((dict(caras=0,cuerpos=0,medios=0),True),(dict(caras=1,cuerpos=0,medios=0),False),(dict(caras=0,cuerpos=0,medios=1),False),
                            (dict(caras=0,cuerpos=1,medios=0),True)):
            with self.subTest(conteo):
                self.cuenta(papel,**conteo)
                self.assertEqual(basura.junk(papel),vale)
        self.reconoce(papel,cara("cualquiera",0))
        self.assertFalse(basura.junk(papel),"Fotos reconoce a alguien, aunque no tenga nombre")
        self.cuenta(normal,caras=0,cuerpos=0,medios=0)
        self.assertFalse(basura.junk(normal))
        self.assertFalse(basura.looks(clave(999)),"sin huella no se opina")

    def test_que_fotos_hay_que_comprobar(self):
        a=self.foto(basurilla=True)
        self.foto()
        self.foto(basurilla=True,caras=[cara("x",.1)])
        self.foto(huella_=False)
        self.assertEqual([r["key"] for r in basura.suspects(self.filas)],[a])

    def lista(self,**extra):
        key=self.foto(basurilla=True)
        self.cuenta(key,caras=0,cuerpos=0,medios=0)
        return key

    def test_propone_descartar_y_se_puede_pausar(self):
        key=self.lista()
        vacio=motor.initial()
        r=criterio.decide([],vacio,None,key)
        self.assertEqual(r["action"],"descartar")
        self.assertIn("Papeles, capturas y pantallas",r["why"])
        self.assertEqual(criterio.decide([],vacio,criterio.Score(.95,.2,.7),key)["action"],"revisar","si tu modelo la guardaría, pregunta")
        self.assertEqual(criterio.decide([],vacio,criterio.Score(.5,.2,.7),key)["action"],"descartar")
        for regla in vacio["rules"]:
            regla["active"]=False
        self.assertEqual(criterio.decide([],vacio,None,key)["action"],"revisar")

    def test_no_cuenta_como_etiqueta_de_gemma(self):
        self.assertIn("bastantes votos",criterio.learned({motor.JUNK},None)[1])
        self.assertEqual(motor.extras(motor.initial()["rules"]),[])

    def test_se_calla_si_falla_con_tus_fotos(self):
        claves=[self.lista() for _ in range(9)]
        votos=lambda guardadas:{k:voto("guardar" if n<guardadas else "descartar") for n,k in enumerate(claves[:8])}
        self.assertEqual(basura.tally(votos(3)),dict(flagged=8,kept=3))
        self.assertTrue(basura.trusted({}))
        self.assertTrue(basura.trusted(votos(0)))
        self.assertFalse(basura.trusted(votos(1)),"un error de ocho ya es más de lo prometido")
        base=motor.initial()
        self.assertEqual(criterio.decide([],{**base,"decisions":votos(0)},None,claves[8])["action"],"descartar")
        self.assertEqual(criterio.decide([],{**base,"decisions":votos(1)},None,claves[8])["action"],"revisar")
        dudas={claves[0]:voto("revisar"),claves[1]:voto("descartar",firstVote="guardar")}
        self.assertEqual(basura.tally(dudas),dict(flagged=1,kept=1),"cuenta lo primero que votaste, y las dudas no")


if __name__=="__main__":
    unittest.main()
