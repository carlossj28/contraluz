<p align="center">
  <img src="docs/portada.jpg" width="100%" alt="Contraluz. Tienes miles de fotos. ¿Cuántas echarías de menos? En dos tiras de negativos, el atardecer, los globos y el gato están rodeados en amarillo; el ticket, el chat y el parking, tachados en rojo.">
</p>

<p align="center">
  <b>La app que aprende qué fotos te gustan y te señala las que sobran.</b><br>
  En tu Mac, gratis y sin subir ni una sola foto.
</p>

<p align="center">
  <a href="#instalación">Instalar</a> ·
  <a href="#cuánto-acierta">Cuánto acierta</a> ·
  <a href="#tus-fotos-no-salen-de-casa">Privacidad</a> ·
  <a href="#preguntas-rápidas">Preguntas</a> ·
  <a href="README.en.md">English</a>
</p>

Antes las buenas se elegían así: los negativos a contraluz y un lápiz de cera. Un círculo a las que se quedaban, un aspa a las demás.

**Contraluz es ese lápiz, pero aprende.**

## Tu carrete, ahora mismo

Un atardecer. Un ticket del súper. Tu gato. La plaza 131 del parking. La captura de un chat. El mismo ticket, esta vez enfocado.

Tus mejores fotos están ahí, enterradas entre cosas que fotografiaste para acordarte de algo que ya has olvidado. Ordenarlo a mano son semanas, y por eso no lo hace nadie.

Con Contraluz son dos teclas: **← fuera, → me la quedo**. Mientras votas, aprende. Y al rato empieza a adelantarse.

<p align="center">
  <img src="docs/votar.gif" width="100%" alt="La app enseña una foto, dice si la guardaría o la descartaría y por qué, y pasa a la siguiente con cada voto."><br>
  <sub>La app de verdad, con una fototeca inventada para la demo.</sub>
</p>

## Lo que hace por ti

**Huele la basura desde la primera foto.** Trae un filtro de tickets, papeles, capturas y pantallas que funciona sin un solo voto. Elige «Descartes propuestos» y ahí los tienes, uno detrás de otro.

**Aprende tu gusto, no el de internet.** Tu modelo empieza en blanco y solo te escucha a ti. Si adoras los atardeceres torcidos y te sobran las paellas, eso es lo que aprende.

**Sabe quién sale.** Aprovecha las caras que Fotos ya tiene agrupadas. Una foto regular de tu abuela no es lo mismo que una foto regular de un enchufe.

**Se lo dices y hace caso.** Escribe «Quiero guardar mi viaje a Islandia en 2019» y queda como regla, por encima de lo que opine el modelo.

**Duda antes que meter la pata.** Lo que no ve claro lo deja en «revisar». Y siempre te dice por qué propone lo que propone.

**No borra nada. Nunca.** No hay ni una línea de código que borre, mueva o edite tus fotos. Contraluz señala; borrar, borras tú, en Fotos.

## Cuánto acierta

Aquí no hay «IA revolucionaria». Hay notas. Cada predicción se apunta **antes** de tu voto, así que no puede hacer trampa, y en «Aciertos» ves la nota que saca con tus fotos.

Esta es la que sacó en la fototeca donde nació:

| 9 de cada 10 | 3 de cada 10 | 2 de 231 |
| :---: | :---: | :---: |
| veces acierta, cuando se atreve a opinar | veces prefiere decir «no lo sé» | fotos que apartó el filtro de basura eran de guardar |

La letra pequeña, en grande: es una sola fototeca, de 24.131 fotos, con los votos de una sola persona, sus reglas y todos los extras puestos. Con la tuya puede ir peor. Por eso te enseña su nota.

<details>
<summary><b>Todos los números, también los feos</b></summary>

<br>

**App completa**, con todos los extras y las reglas de esa persona: 63 % de aciertos, 31 % de dudas y 6 % de fallos. En 2.125 fotos propuso mal 24 descartes.

**Solo el modelo**, sin extras ni reglas, según los votos dados. Media de cuatro repartos al azar; con 500 votos, uno:

| Votos | Aciertos | Dudas | Fallos | Descartes propuestos | De esos, malos | Fotos de prueba |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 | 13 % | 83 % | 4 % | 0 | 0 | 1.016 |
| 100 | 27 % | 68 % | 5 % | 82 | 2,8 | 998 |
| 150 | 35 % | 60 % | 6 % | 134 | 2,8 | 981 |
| 200 | 48 % | 45 % | 7 % | 258 | 6,2 | 959 |
| 300 | 48 % | 44 % | 7 % | 256 | 4,2 | 905 |
| 500 | 60 % | 30 % | 9 % | 343 | 11 | 858 |

**Filtro de basura:** en 2.123 fotos votadas, que no había visto al entrenarse, marcó 231 y solo 2 eran de guardar. Reconoció el 87 % de los papeles, capturas y pantallas. No se ha medido con memes, dibujos ni fototecas ajenas.

**Otros límites:**

- Sin Gemma, las reglas de «a solas» no descartan: lo dejan en «revisar». En un 7 % de las fotos donde los detectores veían a una sola persona, Gemma vio a alguien más.
- Las reglas de «sin mí» necesitan al menos 20 fotos tuyas con nombre en Fotos. Con 20, no te reconoce en un 2 % de las que sales.

</details>

## Instalación

Necesitas un Mac con Apple Silicon (M1 o posterior), macOS 14 o posterior y [Python 3.12 o posterior](https://www.python.org/downloads/macos/). Ocupa 0,5 GB, más unos 3 GB por cada 10.000 fotos.

Abre Terminal y pega esto, de uno en uno. El primero instala las herramientas de Apple; si ya las tienes, te lo dice y sigues.

```bash
xcode-select --install
```

```bash
git clone https://github.com/carlossj28/contraluz.git && cd contraluz && zsh instalar.command
```

```bash
zsh "Abrir Contraluz.command"
```

Se abre en tu navegador. Pulsa **Conectar con Fotos**, acepta el permiso y a votar.

<details>
<summary><b>Volver a abrirla, cerrarla y otros apuros</b></summary>

<br>

- **Otro día:** abre «Abrir Contraluz.command» desde el Finder. Si macOS lo bloquea por venir de internet, repite el último comando desde la carpeta `contraluz`.
- **Para cerrarla:** cierra la ventana de Terminal.
- **Si el puerto está ocupado:** `CONTRALUZ_PUERTO=52700 zsh "Abrir Contraluz.command"`.
- **Para quitarla:** borra la carpeta `contraluz`. Todo está dentro.

Probada en un M4 con macOS 27. Si en el tuyo algo falla, [cuéntalo](https://github.com/carlossj28/contraluz/issues).

</details>

## Empieza así

1. **Primero, la basura.** En «Descartes propuestos» ya tienes la primera criba hecha.
2. **Vota 60 fotos.** ← o →, y ↓ si dudas. Las primeras salen al azar, para que conozca toda tu fototeca y no solo tu último viaje.
3. **Deja que se adelante.** Con 60 votos, y al menos 20 de cada, empieza a opinar. Con 200 ya se moja en más de la mitad de las fotos.
4. **Repasa lo que propone y borra en Fotos lo que te sobre.** Cada foto lleva su fecha y su hora para encontrarla.

## Tus fotos no salen de casa

En tu carrete está tu vida entera. No pinta nada en el servidor de otra empresa.

- **Todo se calcula en tu Mac.** Sin nube, sin cuentas y sin estadísticas de uso. Internet solo hace falta para instalarla y para bajar los extras, si los quieres.
- **La página solo existe en tu Mac.** Vive en `127.0.0.1` y rechaza las peticiones de otras webs.
- **Lee lo justo.** La lista de fotos, la fecha, el lugar, una miniatura y los grupos de personas. Las fotos ocultas quedan fuera y lo que solo está en iCloud no se descarga.
- **Olvidar es fácil.** Lo que sabe de ti está en la carpeta `datos/`. Bórrala y no queda nada.

> [!WARNING]
> No compartas `datos/` ni el archivo de «Exportar JSON». Llevan nombres, votos y comentarios. `datos/` guarda además miniaturas, caras, lugares y la huella de cada foto.

## Preguntas rápidas

**¿Puede borrarme algo sin querer?** No. macOS no ofrece un permiso de «solo leer Fotos» y por eso te pide acceso completo, pero no hay código que cambie nada. Está todo aquí para comprobarlo.

**¿Tengo que votarlas todas?** No. Vota hasta que te fíes y después mira solo lo que propone descartar.

**¿Vale para las fotos del iPhone?** Sí, si las tienes en la app Fotos del Mac. Con Google Fotos no funciona.

**¿De dónde sale el filtro de basura?** De 1.221 fotos sin gente de una fototeca real. Aquí está solo lo aprendido, no las fotos, y con ruido añadido para proteger cada una (privacidad diferencial). Puedes pausarlo, y se apaga solo si falla con las tuyas.

**¿Ve vídeos?** No.

**¿Está en otros idiomas?** De momento, solo en español.

## Por dentro

1. Apple Vision resume cada foto en 768 números, su huella.
2. Un proceso gaussiano aprende de tus votos con esa huella, las personas y los viajes.
3. Los límites también salen de tus votos: solo propone descartar donde, con fotos que no había visto, se equivocaba como mucho en el 4 %.
4. Tus reglas mandan sobre el modelo.
5. Una regresión logística aprende de lo mismo, solo para comparar.

Para que opine hacen falta 20 síes y 20 noes, y en cada grupo fotos de cinco momentos distintos. Los grupos de personas se leen de la base de datos de Fotos, en modo de solo lectura, porque Apple no ofrece otra forma. Una versión nueva de macOS puede dejar esa parte sin funcionar; el resto sigue igual.

¿Quieres más? Hay extras que se descargan aparte. [MODELOS.md](MODELOS.md) explica cómo y con qué licencia.

| Extra | Qué añade |
| --- | --- |
| YuNet y SFace | Reglas «sin mí» y sugerir quién sale cuando Fotos no lo sabe |
| Gemma | Etiquetas como «comida» o «mascota», comentarios libres, y confirmar que alguien sale a solas |
| Qwen | Convertir cualquier frase en regla. Sin él se abre un borrador que completas a mano |

## Échale una mano

- **Pruébala y [cuenta qué nota saca](https://github.com/carlossj28/contraluz/issues) con tu fototeca.** Solo los porcentajes, sin fotos ni nombres. Es lo que más falta hace.
- **Tradúcela.** Los textos están en `app/`.
- **Tócala por dentro.** El servidor, el modelo y la página están en `app/`; lo que habla con Fotos y con Apple Vision, en `ayudantes/`; entrenar tu propio filtro de basura, en `herramientas/`.

Las pruebas usan una fototeca inventada y nunca leen `datos/`:

```bash
.venv/bin/python pruebas/todas.py
```

Y antes de publicar un cambio, esto mira que no se te cuele nada personal:

```bash
python3 herramientas/repaso.py
```

**¿Te ha rescatado un atardecer? Déjale una estrella ⭐** y pásasela a esa persona que tiene 40.000 fotos sin ordenar.

## Licencia

[MIT](LICENSE): úsala, cámbiala y compártela. Los modelos, bibliotecas y datos de terceros tienen la suya, en [MODELOS.md](MODELOS.md).
