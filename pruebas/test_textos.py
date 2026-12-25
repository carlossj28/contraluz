"""Lo que se entiende de lo que escribes, sin ningún modelo: órdenes claras, viajes, fechas y respuestas de Gemma."""
import unittest

from base import NOMBRES, Prueba, voto
import aprendizaje
import contexto
import motor
import profesor
import viajes


class Ordenes(unittest.TestCase):
    """Comentarios que se convierten solos en criterio. Solo si la frase entera se entiende."""
    def regla(self,texto,action="descartar"):
        return aprendizaje.direct(voto(action,texto,"regla"),NOMBRES)

    def test_a_solas(self):
        r=self.regla("Es Nora sola. Borrar.")
        self.assertEqual((r["topic"],r["action"],r["include"],r["exclude"]),("Nora a solas","descartar",["@nora a solas"],[]))
        self.assertIn("«Es Nora sola. Borrar.»",r["reason"])

    def test_otras_formas_de_decirlo(self):
        for texto,tag,action in [
                ("Solo Nora. Borrar","@nora a solas","descartar"),("Solo sale Leo, la borro","@leo a solas","descartar"),
                ("Nora a solas, descartar","@nora a solas","descartar"),("sale iris sola. Eliminar!","@iris a solas","descartar"),
                ("Fotos de Leo solo: borrar siempre","@leo a solas","descartar"),("es leo solo borrar","@leo a solas","descartar"),
                ("Es Olmo Vega solo. Borrar.","@olmo vega a solas","descartar"),("Iris sola. Guardar","@iris a solas","guardar"),
                ("Salgo yo solo. Guardar.","@yo a solas","guardar"),("Borrar siempre que salga Leo solo","@leo a solas","descartar"),
                ("Aparece Leo en solitario. Fuera.","@leo a solas","descartar"),("Solo aparece Leo y nadie más. Borrar","@leo a solas","descartar")]:
            with self.subTest(texto):
                r=self.regla(texto,action)
                self.assertIsNotNone(r)
                self.assertEqual((r["include"],r["action"]),([tag],action))

    def test_sin_mi(self):
        for texto,action in [("Nora sin mí. Borrar.","descartar"),("Nora, si no salgo yo, fuera.","descartar"),
                ("Borrar las fotos de Nora en las que no salgo","descartar"),("Nora sin mí. Guardar.","guardar")]:
            with self.subTest(texto):
                r=self.regla(texto)
                self.assertIsNotNone(r)
                self.assertEqual((r["topic"],r["include"],r["action"]),("Nora sin mí",["@nora sin mí"],action))
        self.assertIsNone(self.regla("Nora sin mí en la playa. Borrar."))
        self.assertIsNone(self.regla("Yo sin mí. Borrar."))

    def test_la_orden_escrita_manda_sobre_el_voto(self):
        self.assertEqual(self.regla("Es Nora sola. Borrar.","guardar")["action"],"descartar")
        self.assertEqual(self.regla("Es Nora sola.","guardar")["action"],"guardar")
        self.assertIsNone(self.regla("Es Nora sola.","revisar"))

    def test_lo_que_no_se_entiende_entero_no_se_aplica_solo(self):
        for texto in ["Es Nora.","La quito, que yo ni aparezco.","No aparezco y hay mucha gente.","Leo no sale solo. Borrar","Es Leo solo en la playa. Borrar.",
                "Borrar solo si sale Leo","Borrar solo las de Leo","Borrar solo Leo","Solo guardar si sale Leo","Nora y Leo solos. Borrar.",
                "Es Leo solo, borrosa","Es Leo solo. No borrar.","Es Leo solo. Borrar salvo si es graciosa","Es Bruno solo. Borrar.",
                "Es Leo solo. Guardar o borrar.","Solo Nora y Leo. Borrar.","Es Leo solo con su perro. Borrar.","Leonardo solo. Borrar.",
                "Yo solo guardo las buenas",""]:
            with self.subTest(texto):
                self.assertIsNone(self.regla(texto))

    def test_las_etiquetas_dicen_de_quien_hablan(self):
        self.assertEqual((contexto.alone_person("@nora a solas"),contexto.without_person("@nora sin mí")),("@nora","@nora"))
        self.assertEqual((contexto.alone_person("@nora"),contexto.without_person("nora sin mí")),(None,None))


class Viajes(unittest.TestCase):
    """El destino y las fechas salen de la frase. No hace falta Gemma."""
    def test_reconoce_un_viaje(self):
        for texto in ("guarda las fotos de Japón en 2025","Praga 2026","Mi viaje a Perú","Fuimos a Noruega"):
            self.assertTrue(viajes.is_trip(texto),texto)
        for texto in ("guarda las fotos de comida cuando salga Nora","fotos de 2019 con perro","borra las capturas"):
            self.assertFalse(viajes.is_trip(texto),texto)

    def test_destino(self):
        for texto,destino in [("Viaje a Islandia en 2019","Islandia"),("Quiero guardar mi viaje a Perú de 2018","Perú"),("vacaciones en Oslo","Oslo"),
                ("Escapada a Nueva York en mayo","Nueva York"),("Fotos en Lima, Perú","Lima"),("Viaje a Nueva Zelanda","Nueva Zelanda")]:
            with self.subTest(texto):
                self.assertEqual(viajes.wanted(texto)[0].casefold(),destino.casefold())
        for texto in ("mi viaje de verano con la familia","las vacaciones en la playa","un viaje a casa"):
            with self.subTest(texto):
                self.assertEqual(viajes.wanted(texto),[])
        with self.assertRaises(ValueError):
            viajes.interpret("mi viaje de verano")

    def test_un_pais_no_se_confunde_con_una_ciudad(self):
        self.assertEqual(viajes.destination("Islandia"),dict(code="ISL",label="Islandia"))
        self.assertEqual([viajes.destination(p)["code"] for p in ("República Checa","Palestina","EEUU")],["CZE","PSE","USA"])
        lima=viajes.destination("Lima")
        self.assertEqual((lima["label"],lima["zone"]),("Lima","America/Lima"))
        with self.assertRaises(ValueError):
            viajes.destination("Ningunsitio")

    def test_fechas(self):
        for texto,sale in [("Islandia en 2019",(2019,0,"","")),("Islandia en agosto de 2019",(2019,8,"","")),("Islandia",(0,0,"","")),
                ("Islandia, del 3 al 15 de agosto de 2019",(0,0,"2019-08-03","2019-08-15")),
                ("entre el 28 de julio y el 4 de agosto de 2019",(0,0,"2019-07-28","2019-08-04")),
                ("del 28 de diciembre de 2019 al 4 de enero de 2020",(0,0,"2019-12-28","2020-01-04")),
                ("del 28 de diciembre al 4 de enero de 2020",(0,0,"2019-12-28","2020-01-04"))]:
            with self.subTest(texto):
                self.assertEqual(viajes.period(texto),sale)
        with self.assertRaises(ValueError):
            viajes.period("del 3 al 31 de febrero de 2020")

    def test_que_se_pide(self):
        for texto,accion in [("Mi viaje a Perú","guardar"),("Guarda mi viaje a Perú","guardar"),("Borra las fotos de mi viaje a Perú","descartar"),
                ("No borres mi viaje a Perú","guardar"),("Guarda todas salvo las capturas","revisar"),("Revisa mi viaje a Perú","revisar"),
                ("No quiero guardar mi viaje","revisar")]:
            with self.subTest(texto):
                self.assertEqual(viajes.intention(texto),accion)


class Etiquetas(Prueba):
    def test_limpia_y_no_repite(self):
        self.assertEqual(motor.tags(" Mascota, #Perro,mascota ,"),["mascota","perro"])
        self.assertEqual(motor.tags(None),[])

    def test_memoria_sin_estrenar(self):
        reglas=motor.initial()["rules"]
        self.assertEqual([r["id"] for r in reglas if r["active"]],["basura"])
        self.assertTrue(all(r["topic"].startswith("Ejemplo") for r in reglas if not r["active"]))
        self.assertEqual((motor.initial()["decisions"],motor.initial()["identities"]),({},{}))

    def test_una_frase_libre_sin_qwen_o_que_no_entiende_deja_un_borrador(self):
        lee=lambda:[motor.parse_instruction("Guarda las fotos de perros",[],"")[k] for k in ("topic","include","action","reason")]
        borrador=["Guarda las fotos de perros",[],"revisar","Guarda las fotos de perros"]
        self.assertEqual(lee(),borrador)
        self.cambia(motor,"installed",lambda carpeta:True)
        for respuesta,sale in ((dict(topic="Perros",action="guardar",include=[],exclude=["perro"]),borrador),(dict(action="otra",include=["perro"]),borrador),
                (dict(topic="Perros",action="guardar",include=["#Perro"]),["Perros",["perro"],"guardar",borrador[3]])):
            with unittest.mock.patch.object(motor,"ask",lambda texto:respuesta):
                self.assertEqual(lee(),sale)

    def test_gemma_no_puede_poner_nombres(self):
        self.assertTrue(all(map(motor.personal,("@nora","mi primera bici"))))
        self.assertFalse(motor.personal("mascota"))
        reglas=[dict(active=True,include=["mascota","@nora","acuario"],exclude=[]),dict(active=False,include=["otra"],exclude=[])]
        self.assertEqual(motor.extras(reglas),["acuario"])

    def test_solo_vale_un_si_o_un_no_claro(self):
        for texto,vale in (("Sí",True),("si.",True),(" sí, hay",True),("No",False),("no.",False)):
            with self.subTest(texto):
                self.assertIs(profesor.yes_no(texto),vale)
        for texto in ("","No sé","Nosotros","Quizá","2"):
            with self.subTest(texto),self.assertRaises(ValueError):
                profesor.yes_no(texto)


if __name__=="__main__":
    unittest.main()
