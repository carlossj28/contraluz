"""Las partes escritas en Swift: el lector de personas y el mapa, con una fototeca inventada, y las utilidades de Apple Vision."""
import json
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pycountry
from PIL import Image, ImageDraw

from base import Prueba
import biblioteca
import compania
import huella

AYUDANTES=biblioteca.ROOT/"ayudantes"
HAY=shutil.which("swiftc") is not None


@unittest.skipUnless(HAY,"hacen falta las herramientas de Apple: xcode-select --install")
class Fotos(Prueba):
    @classmethod
    def setUpClass(cls):
        cls.taller=Path(tempfile.mkdtemp(prefix="contraluz-swift-"))
        cls.addClassCleanup(shutil.rmtree,cls.taller,True)
        r=subprocess.run(["swiftc","-parse-as-library","-module-cache-path",str(cls.taller/"modulos"),str(AYUDANTES/"fotos"/"Personas.swift"),
            str(AYUDANTES/"fotos"/"Mapa.swift"),str(Path(__file__).with_name("fotos.swift")),"-o",str(cls.taller/"prueba")],capture_output=True,text=True)
        if r.returncode:
            raise AssertionError(r.stderr)

    def corre(self,*orden):
        r=subprocess.run([str(self.taller/"prueba"),str(biblioteca.WORK),*map(str,orden)],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
        return r.stdout.split()

    def fototeca(self,persona="ZPERSONFORFACE",foto="ZASSETFORFACE",nombre="ZFULLNAME",otras="",filas=()):
        """Una base de datos como la de Fotos, con cuatro fotos: normal, borrada, oculta y otra normal."""
        ruta=biblioteca.WORK/"Prueba.photoslibrary"/"database"
        shutil.rmtree(ruta,True)
        ruta.mkdir(parents=True)
        with sqlite3.connect(ruta/"Photos.sqlite") as db:
            db.executescript(f"""CREATE TABLE ZASSET(Z_PK INTEGER,ZUUID TEXT,ZTRASHEDSTATE INTEGER,ZHIDDEN INTEGER);
                CREATE TABLE ZPERSON(Z_PK INTEGER,{nombre} TEXT);
                CREATE TABLE ZDETECTEDFACE(Z_PK INTEGER,{persona} INTEGER,{foto} INTEGER,ZCENTERX REAL,ZCENTERY REAL,ZSIZE REAL,
                                           ZHIDDEN INTEGER,ZISINTRASH INTEGER,ZDETECTIONTYPE INTEGER{otras});
                INSERT INTO ZASSET VALUES (1,'{self.uuid(1)}',0,0),(2,'{self.uuid(2)}',1,0),(3,'{self.uuid(3)}',0,1),(4,'{self.uuid(4)}',0,0);
                INSERT INTO ZPERSON VALUES (7,' Nora '),(8,''),(9,'Leo');""")
            db.executemany(f"INSERT INTO ZDETECTEDFACE(Z_PK,{persona},{foto},ZCENTERX,ZCENTERY,ZSIZE,ZHIDDEN,ZISINTRASH,ZDETECTIONTYPE) VALUES (?,?,?,.5,.75,.25,?,?,?)",
                [(1,7,1,0,0,1),(2,8,1,0,0,None),(3,9,1,1,0,1),(4,9,1,0,1,1),(5,9,1,0,0,3),(6,7,2,0,0,1),(7,7,3,0,0,1),(8,None,4,0,0,1),*filas])
        db.close()
        (biblioteca.WORK/"fotos.txt").write_text("".join(f"{'-' if n==3 else '+'}{self.uuid(n)}/L0/001\n" for n in range(1,5)))
        biblioteca.write_json(biblioteca.MANIFEST,[dict(id=self.uuid(n)+"/L0/001",key=f"foto{n}") for n in range(1,5)])
        return ruta.parent

    @staticmethod
    def uuid(n):
        return f"{n:08d}-AAAA-BBBB-CCCC-DDDDDDDDDDDD"

    def leidas(self):
        return json.loads((biblioteca.WORK/"rostros"/"apple.json").read_text())

    def test_lee_los_grupos_de_personas(self):
        self.assertEqual(self.corre(self.fototeca()),["ok"])
        r=self.leidas()
        self.assertEqual(list(r),["foto1"],"ni borradas, ni ocultas, ni caras quitadas")
        self.assertEqual(sorted((c["person"],c["name"],c["x"],c["y"],c["size"]) for c in r["foto1"]),
                         [("grupo 7","Nora",.5,.75,.25),("grupo 8","",.5,.75,.25)])

    def test_otras_versiones_de_macos(self):
        self.assertEqual(self.corre(self.fototeca("ZPERSON","ZASSET","ZDISPLAYNAME")),["ok"])
        self.assertEqual(len(self.leidas()["foto1"]),2)
        self.assertEqual(self.corre(self.fototeca(otras=",ZPERSON INTEGER,ZASSET INTEGER")),["ok"],"si están las dos columnas, vale la que tiene datos")
        self.assertEqual(self.corre(self.fototeca(nombre="ZOTRONOMBRE")),["schema"])

    def test_no_modifica_la_fototeca(self):
        ruta=self.fototeca()
        antes={f.name:f.read_bytes() for f in (ruta/"database").iterdir()}
        self.corre(ruta)
        self.assertEqual({f.name:f.read_bytes() for f in (ruta/"database").iterdir()},antes)

    def test_dice_por_que_no_ha_podido(self):
        ruta=self.fototeca()
        with sqlite3.connect(ruta/"database"/"Photos.sqlite") as db:
            db.execute("DELETE FROM ZDETECTEDFACE")
        db.close()
        self.assertEqual(self.corre(ruta),["empty"])
        with sqlite3.connect(ruta/"database"/"Photos.sqlite") as db:
            db.execute("DROP TABLE ZPERSON")
        db.close()
        self.assertEqual(self.corre(ruta),["unavailable"])
        self.assertEqual(self.corre(biblioteca.WORK/"nada.photoslibrary"),["permission"])

    def test_paises(self):
        puntos={"64.14,-21.94":"ISL","-12.05,-77.04":"PER","35.68,139.69":"JPN","-36.85,174.76":"NZL","41.9,12.5":"ITA","-1.29,36.82":"KEN",
                "0,-30":"water","60.39,5.32":"NOR"}
        self.assertEqual(self.corre("mapa",AYUDANTES/"mapa.json",*puntos),list(puntos.values()))


class Mapa(unittest.TestCase):
    def test_los_codigos_son_los_de_la_app(self):
        codigos={a["code"] for a in json.loads((AYUDANTES/"mapa.json").read_text())}
        self.assertGreater(len(codigos),200)
        self.assertEqual({c for c in codigos if not pycountry.countries.get(alpha_3=c)},{"KOS","KAS","PGA","BJN","SCR","SER","SPI","BRT"},
                         "solo quedan zonas sin código de país")


@unittest.skipUnless(huella.TOOL.exists() and compania.TOOL.exists(),"hay que compilar los ayudantes: ./instalar.command")
class Vision(Prueba):
    """Con dibujos hechos aquí mismo."""
    def pinta(self,semilla):
        azar=np.random.default_rng(semilla)
        imagen=Image.new("RGB",(640,480),tuple(int(c) for c in azar.integers(80,255,3)))
        lapiz=ImageDraw.Draw(imagen)
        for _ in range(12):
            x,y,lado=azar.integers(0,480),azar.integers(0,360),azar.integers(20,160)
            lapiz.ellipse([int(x),int(y),int(x+lado),int(y+lado)],fill=tuple(int(c) for c in azar.integers(0,255,3)))
        self.foto(miniatura=False,huella_=False)
        ruta=biblioteca.path(self.filas[-1])
        ruta.parent.mkdir(parents=True,exist_ok=True)
        imagen.save(ruta,"JPEG")
        return self.filas[-1]["key"]

    def test_huella_de_768_numeros(self):
        claves=[self.pinta(n) for n in range(3)]
        rota=self.foto(huella_=False)
        self.assertEqual(huella.ensure(self.filas),3)
        self.assertFalse(huella.file(rota).exists(),"una imagen que no se puede leer no detiene a las demás")
        huellas=np.stack([huella.read(k) for k in claves])
        self.assertEqual(huellas.shape,(3,768))
        np.testing.assert_allclose(np.linalg.norm(huellas,axis=1),1,atol=1e-5)
        self.assertLess(abs(huellas[0]@huellas[1]),.999,"dibujos distintos, huellas distintas")
        self.assertEqual(huella.ensure(self.filas[:3]),0)

    def test_en_un_dibujo_no_hay_nadie(self):
        key=self.pinta(5)
        self.assertEqual(compania.ensure(self.filas),1)
        self.assertEqual(compania.seen(key),dict(cuerpos=0,medios=0,caras=0,yunet=None))
        self.assertTrue(compania.nobody(key))
        compania.measure(self.filas)
        self.assertEqual(json.loads(compania.boxes(key).read_text()),[])


if __name__=="__main__":
    unittest.main()
