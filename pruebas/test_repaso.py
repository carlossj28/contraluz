"""El repaso de privacidad: qué se publicaría y de qué avisa."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AQUI=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(AQUI/"herramientas"))
import repaso


class Repaso(unittest.TestCase):
    def setUp(self):
        carpeta=tempfile.TemporaryDirectory(prefix="contraluz-pruebas-")
        self.addCleanup(carpeta.cleanup)
        self.raiz=Path(carpeta.name).resolve()
        shutil.copy(AQUI/".gitignore",self.raiz)
        cambio=mock.patch.object(repaso,"ROOT",self.raiz)
        cambio.start()
        self.addCleanup(cambio.stop)

    def pon(self,nombre,texto="x"):
        archivo=self.raiz/nombre
        archivo.parent.mkdir(parents=True,exist_ok=True)
        archivo.write_bytes(texto if isinstance(texto,bytes) else texto.encode())
        return nombre

    def avisos(self,nombre,palabras=()):
        return [que for _,que,_ in repaso.problems(nombre,palabras)]

    def test_solo_se_publica_lo_que_esta_en_la_lista(self):
        for nombre in ("README.md","app/motor.py","datos/fototeca/a.jpg","datos/memoria/perfil.json","contraluz-memoria-2026-01-01.json","foto.HEIC",
                       "app/foto.jpg","app/votos.json","pruebas/caras.npz","otros/foto.png",".env",".venv/bin/python","app/__pycache__/motor.pyc"):
            self.pon(nombre)
        self.assertEqual(repaso.published(),[".gitignore","README.md","app/motor.py"])

    def test_ve_lo_que_se_anade_a_la_fuerza(self):
        self.pon("app/foto.jpg",b"\xff\xd8\xff")
        repaso.git("init","-q")
        self.assertNotIn("app/foto.jpg",repaso.published())
        repaso.git("add","-f","app/foto.jpg")
        self.assertIn("app/foto.jpg",repaso.published())
        self.assertEqual(self.avisos("app/foto.jpg"),["archivo que no es código ni documentación"])

    def test_solo_pasan_las_imagenes_revisadas(self):
        for nombre in repaso.IMAGES:
            self.pon(nombre,(AQUI/nombre).read_bytes())
            self.assertEqual(self.avisos(nombre),[])
        self.pon("docs/playa.jpg")
        self.assertEqual(repaso.published(),[".gitignore",*sorted(repaso.IMAGES)])
        self.assertEqual(self.avisos("docs/playa.jpg"),["archivo que no es código ni documentación"])
        for nombre in repaso.IMAGES:
            self.assertEqual(self.avisos(self.pon(nombre,b"\xff\xd8\xff otra foto")),["imagen distinta de la revisada"])

    def test_avisa_de_cada_dato_personal(self):
        # Partidos en dos para que el repaso no los encuentre aquí.
        for que,texto in {
            "ruta de una carpeta personal":"/Us"+"ers/alguien/Pictures",
            "correo":"alguien"+"@ejemplo.com",
            "clave o contraseña":"hf"+"_"+"a1B2"*6,
            "identificador de foto":"0f"*16+"0f"*16,
            "coordenadas exactas":"64.14"+"66, -21.94"+"26",
            "teléfono":"600 "+"123 456",
        }.items():
            self.assertEqual(self.avisos(self.pon("README.md",f"Bien.\nMira {texto} aquí.")),[que])
        self.assertEqual(self.avisos(self.pon("README.md","Abre `/Users/<tu usuario>` a las 10.30, con 24.131 fotos.")),[])
        self.assertEqual(self.avisos(self.pon("LICENSE","MIT License")),[])
        self.assertEqual(self.avisos(self.pon("app/motor.py",b"\xff\xd8\xff\xe0")),["archivo binario"])
        self.assertEqual(self.avisos(self.pon("app/basura.json","[0.0123, "+"0.0456]"+" "*9000)),["archivo de datos más grande de lo previsto"])

    def test_avisa_de_tu_gente(self):
        self.pon("datos/memoria/perfil.json",json.dumps(dict(identities={"p1":"@yo","p2":"@iris luna","p3":"@mi pareja"})))
        self.pon("mias.txt","Olmo Vega\n\n")
        palabras=repaso.private_words(self.raiz/"mias.txt")
        self.assertLessEqual({"iris luna","olmo vega"},palabras)
        self.assertFalse({"yo","mi pareja",""}&palabras)
        self.assertEqual([(n,texto) for n,_,texto in repaso.problems(self.pon("README.md","Hola\nÍris Luna y OLMO VEGA\nirisluna"),palabras)],
                         [(2,"iris luna"),(2,"olmo vega")])


if __name__=="__main__":
    unittest.main()
