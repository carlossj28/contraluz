"""Comentarios, propuestas y viajes: qué se convierte en criterio, cómo se retira y qué enseña cada voto."""
import copy
import datetime
import unittest

from base import A, B, C, Prueba, cara, perfil, regla, voto
import aprendizaje
import biblioteca
import compania
import viajes

TEXTO="Es Nora sola. Borrar."


class Aplicar(Prueba):
    def setUp(self):
        super().setUp()
        for key in (A,B,C):
            self.reconoce(key,cara("p1",.2))
            biblioteca.write(compania.company(key),"no")
            biblioteca.write_json(compania.boxes(key),[["c",.35,.1,.3,.8]])

    def test_crea_el_criterio_y_guarda_de_donde_sale(self):
        p=perfil(decisions={A:voto("descartar",TEXTO,"regla")})
        r,estado=aprendizaje.adopt(p,A)
        self.assertEqual((estado,len(p["rules"]),r["include"],r["active"]),("nueva",1,["@nora a solas"],True))
        self.assertEqual(r["sources"],[aprendizaje.identity(A,p["decisions"][A])])

    def test_solo_esta_foto_no_crea_nada(self):
        for scope in ("foto","auto"):
            p=perfil(decisions={A:voto("descartar",TEXTO,scope)})
            self.assertEqual((aprendizaje.adopt(p,A),p["rules"]),((None,None),[]))

    def test_repetirlo_no_duplica(self):
        p=perfil(decisions={A:voto("descartar",TEXTO,"regla"),B:voto("descartar","Solo Nora. Borrar","regla")})
        aprendizaje.adopt(p,A)
        _,estado=aprendizaje.adopt(p,B)
        self.assertEqual((estado,len(p["rules"]),len(p["rules"][0]["sources"])),("incluida",1,2))

    def test_si_tus_votos_dicen_lo_contrario_no_se_aplica_solo(self):
        p=perfil(decisions={A:voto("descartar",TEXTO,"regla"),B:voto("guardar"),C:voto("guardar")})
        self.assertEqual((aprendizaje.adopt(p,A)[1],p["rules"]),("contraria",[]))
        p=perfil(decisions={A:voto("descartar","Nora sin mí. Borrar.","regla"),B:voto("guardar"),C:voto("guardar")})
        self.assertEqual((aprendizaje.adopt(p,A)[1],p["rules"]),("contraria",[]))
        self.reconoce(B,cara("p1",.2),cara("p3",.2))
        self.reconoce(C,cara("p1",.2),cara("p3",.2))
        self.assertEqual(aprendizaje.adopt(p,A)[1],"nueva","en esas sales tú: no la contradicen")

    def test_un_criterio_en_pausa_u_opuesto_no_se_toca(self):
        for cambio in (dict(active=False),dict(action="guardar")):
            vieja={**regla(["@nora a solas"]),**cambio}
            p=perfil(vieja,decisions={A:voto("descartar",TEXTO,"regla")})
            self.assertEqual((aprendizaje.adopt(p,A)[1],p["rules"]),("pendiente",[vieja]))

    def test_volver_a_solo_esta_foto_lo_retira(self):
        p=perfil(decisions={A:voto("descartar",TEXTO,"regla")})
        aprendizaje.adopt(p,A)
        antes=copy.deepcopy(p["decisions"][A])
        p["decisions"][A]["commentScope"]="foto"
        self.assertEqual((aprendizaje.adopt(p,A,antes)[1],p["rules"]),("retirada",[]))

    def test_retirar_no_toca_lo_que_has_editado(self):
        p=perfil(decisions={A:voto("descartar",TEXTO,"regla")})
        aprendizaje.adopt(p,A)
        p["rules"][0]["reason"]="Editado a mano"
        antes=copy.deepcopy(p["decisions"][A])
        p["decisions"][A]["reason"]=""
        aprendizaje.adopt(p,A,antes)
        self.assertEqual([r["reason"] for r in p["rules"]],["Editado a mano"])

    def test_corregir_la_frase_no_lo_duplica(self):
        p=perfil(decisions={A:voto("descartar",TEXTO,"regla")})
        aprendizaje.adopt(p,A)
        antes=copy.deepcopy(p["decisions"][A])
        p["decisions"][A]["reason"]="Solo Nora. Borrar siempre."
        aprendizaje.adopt(p,A,antes)
        self.assertEqual([r["sources"] for r in p["rules"]],[[aprendizaje.identity(A,p["decisions"][A])]])


class Propuestas(Prueba):
    def propone(self,texto,scope="regla",gemma=None,**extra):
        """Sin `gemma`, como si no estuviera instalada; con `gemma`, lo que habría contestado."""
        p=perfil(decisions={A:voto("descartar",texto,scope,**extra)})
        if gemma:
            biblioteca.write_json(aprendizaje.CACHE/(aprendizaje.identity(A,p["decisions"][A])+".json"),dict(output=gemma))
        return aprendizaje.proposals(p,[dict(key=A)])

    def lo_de_gemma(self,**cambios):
        return {**dict(motivo="Es Nora.",criterio="Borrar si sale Nora.",accion="descartar",tipo="personal",incluye=["@nora"],excluye=[]),**cambios}

    def test_sin_gemma(self):
        r=self.propone(TEXTO)
        self.assertEqual(([x["rule"]["include"] for x in r["proposals"]],r["pending"]),([["@nora a solas"]],0))
        r=self.propone("Las fotos borrosas del coche, fuera")
        self.assertEqual([(x["rule"]["topic"],x["rule"]["include"],x["rule"]["action"]) for x in r["proposals"]],[("Regla por concretar",[],"revisar")])
        r=self.propone("Me gusta la luz","foto")
        self.assertEqual((r["proposals"],[n["state"] for n in r["notes"]]),([],["Solo esta foto"]))

    def test_nunca_propone_borrar_a_alguien_siempre_si_dijiste_sola(self):
        for texto in ("Es Nora sola en la playa. Borrar.",TEXTO):
            r=self.propone(texto,gemma=self.lo_de_gemma(),context=["@nora"])
            self.assertEqual([x["rule"]["include"] for x in r["proposals"]],[["@nora a solas"]],texto)
        r=self.propone("Es Nora. Borrar.",gemma=self.lo_de_gemma(),context=["@nora"])
        self.assertEqual([x["rule"]["include"] for x in r["proposals"]],[["@nora"]])

    def test_no_inventa_condiciones(self):
        inventada=self.lo_de_gemma(tipo="visual",incluye=["coche"])
        self.assertEqual(self.propone("Está movida",gemma=inventada,scope="auto")["proposals"],[])
        self.assertEqual(self.propone("No me gusta",gemma=self.lo_de_gemma(tipo="insuficiente",incluye=[]),scope="auto")["proposals"],[])
        r=self.propone("El coche está movido",gemma=inventada,scope="auto")
        self.assertEqual([x["rule"]["include"] for x in r["proposals"]],[["coche"]])

    def test_con_gemma_instalada_lo_pendiente_se_espera(self):
        self.cambia(aprendizaje.profesor,"available",lambda:True)
        r=self.propone("Las fotos borrosas del coche, fuera")
        self.assertEqual((r["pending"],r["proposals"]),(1,[]))

    def test_aceptar_una_propuesta_vincula_su_foto(self):
        p=perfil(decisions={A:voto("guardar","Es mi primera bici","regla")})
        fid=aprendizaje.identity(A,p["decisions"][A])
        aceptada=regla(["@mi primera bici"],"guardar",sources=[fid])
        etiquetas=lambda *reglas:aprendizaje.contextualize({**p,"rules":list(reglas)})["decisions"][A]["context"]
        self.assertEqual((etiquetas(aceptada),etiquetas(),etiquetas({**aceptada,"active":False})),(["@mi primera bici"],[],[]))
        self.assertEqual(p["decisions"][A]["context"],[],"el voto guardado no cambia")
        self.assertEqual(aprendizaje.proposals({**p,"rules":[aceptada]},[dict(key=A)])["proposals"],[])
        self.assertEqual(aprendizaje.proposals({**p,"dismissed":[fid]},[dict(key=A)])["proposals"],[])


class Viaje(Prueba):
    """Dos estancias en Islandia y una en Perú, con ubicaciones inventadas."""
    def setUp(self):
        super().setUp()
        self.lugares={}
        dia=lambda *f:int(datetime.datetime(*f,12,tzinfo=datetime.timezone.utc).timestamp())
        self.dia=dia
        for fecha,codigo,lat,lon in [((2018,5,1),"PER",-12.05,-77.04),((2019,8,1),"ISL",64.15,-21.94),((2019,8,2),None,None,None),((2019,8,3),"screen",None,None),
                ((2019,8,5),"ISL",65.68,-18.10),((2019,8,5),"water",64.9,-24),((2019,8,9),"FRA",48.9,2.4),((2021,2,3),"ISL",64.15,-21.94)]:
            key=self.foto(date=dia(*fecha))
            if codigo:
                self.lugares[key]=dict(code=codigo,lat=lat,lon=lon)
        biblioteca.write_json(biblioteca.PHOTOS/"destinos.json",self.lugares)
        biblioteca.forget()

    def test_encuentra_las_estancias(self):
        r=viajes.interpret("Quiero guardar mi viaje a Islandia")
        self.assertEqual([(v["travel"]["start"],v["travel"]["end"],v["action"]) for v in r["visits"]],
                         [("2019-08-01","2019-08-05","guardar"),("2021-02-03","2021-02-03","guardar")])
        viaje=viajes.interpret("Quiero guardar mi viaje a Islandia en 2019")["visits"]
        self.assertEqual(len(viaje),1)
        self.assertEqual({k:viaje[0]["travel"][k] for k in ("gps","probables","screens","other","city")},dict(gps=2,probables=2,screens=1,other=0,city=False))
        self.assertEqual((viaje[0]["include"],viaje[0]["topic"]),(["@viaje islandia 2019-08-01"],"Islandia · 2019-08-01"))
        self.assertEqual(viajes.interpret("Viaje a Lima en 2018")["visits"][0]["travel"]["city"],True)

    def test_sin_fotos_de_ese_viaje(self):
        r=viajes.interpret("Viaje a Noruega en 2019")
        self.assertEqual((r["visits"],r["destination"]),([],"Noruega"))
        self.assertEqual(viajes.interpret("Viaje a Islandia en 2020")["visits"],[])

    def test_dos_ciudades_con_el_mismo_nombre(self):
        zona=lambda *mas:viajes.destination("Florencia",*mas)["zone"]
        self.assertEqual(zona(),"America/Bogota","sin fotos en ninguna, la que se llama así de verdad")
        key=self.foto(date=self.dia(2020,1,1))
        biblioteca.write_json(biblioteca.PHOTOS/"destinos.json",{**self.lugares,key:dict(code="ITA",lat=43.77,lon=11.25)})
        biblioteca.forget()
        self.assertEqual(zona(),"Europe/Rome","la que has fotografiado")
        self.assertEqual(zona("America/Bogota"),"America/Bogota","la del viaje guardado")
        viaje=viajes.interpret("Viaje a Florencia en enero de 2020")["visits"][0]
        self.assertEqual((viaje["travel"]["zone"],viaje["travel"]["gps"],viajes.travel_tags(key,[viaje])),("Europe/Rome",1,viaje["include"]))

    def test_que_fotos_son_del_viaje(self):
        criterio=viajes.interpret("Guardar viaje a Islandia, del 1 al 4 de agosto de 2019")["visits"][0]
        etiqueta=criterio["include"][0]
        con=lambda **t:[n for n,f in enumerate(self.filas) if etiqueta in viajes.travel_tags(f["key"],[{**criterio,"travel":{**criterio["travel"],**t}}])]
        self.assertEqual((con(),con(probable=False)),([1,2],[1]),"las capturas y las de otro sitio quedan fuera")
        self.assertEqual(viajes.travel_tags(self.filas[1]["key"],[{**criterio,"active":False}]),[])
        self.assertEqual(viajes.source(self.filas[1],[criterio])["evidence"],"Ubicación en Islandia")
        self.assertEqual(viajes.source(self.filas[2],[criterio])["evidence"],"Coincide por fecha · viaje probable")
        self.assertEqual(viajes.source(self.filas[6],[criterio]),{})

    def test_avisa_de_los_no_en_un_viaje_que_guardas(self):
        criterio=viajes.interpret("Guardar mi viaje a Islandia en 2019")["visits"][0]
        p=perfil({**criterio,"id":"v","sources":[]},decisions={self.filas[1]["key"]:voto("descartar"),self.filas[6]["key"]:voto("descartar")})
        self.assertEqual([a["numbers"] for a in aprendizaje.proposals(p,self.filas)["alerts"]],[[2]])
        quitada=copy.deepcopy(p)
        quitada["decisions"][self.filas[1]["key"]]["ignoreTravel"]=criterio["include"]
        self.assertEqual(aprendizaje.proposals(quitada,self.filas)["alerts"],[],"si le quitas la etiqueta, no es del viaje")
        borrar={**p["rules"][0],"action":"descartar"}
        self.assertEqual(aprendizaje.proposals({**p,"rules":[borrar]},self.filas)["alerts"],[])


if __name__=="__main__":
    unittest.main()
