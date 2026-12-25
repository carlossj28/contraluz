"""Etiquetas, criterios de serie y lectura de instrucciones."""
import io
import json
import os
import subprocess
import unicodedata
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ["HF_HUB_OFFLINE"]="1"   # Ningún modelo se descarga ni avisa a nadie: todo se lee del disco.
os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
os.environ["TOKENIZERS_PARALLELISM"]="false"

from PIL import Image, ImageOps, UnidentifiedImageError
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

from biblioteca import MODELS

QWEN=MODELS/"qwen"
JUNK="parece basura"   # La pone el filtro incluido (basura.py), no Gemma.
VOCAB="""personas, grupo, retrato, selfie, niños, celebración, deporte, mascota, perro, gato,
paisaje, mar, playa, vegetación, montaña, naturaleza, atardecer, noche, ciudad, arquitectura,
monumento, comida, restaurante, coche, habitación, escritorio, objeto, dibujo, meme, sticker,
captura, chat, documento, recibo, cartel, pantalla, desenfoque, composición cuidada"""
# Ejemplos generales sobre las etiquetas de Gemma. Solo opinan mientras no hay votos bastantes para un modelo propio.
GENERAL={
    "guardar":[
        "personas|retrato","personas|grupo","grupo|celebración|personas","selfie|personas",
        "niños|personas","personas|playa","mascota|gato","mascota|perro","mascota",
        "grupo|personas|comida","paisaje|naturaleza","paisaje|montaña","paisaje|mar",
        "paisaje|atardecer","ciudad|arquitectura|composición cuidada","monumento|personas",
        "personas|deporte","grupo|personas|restaurante","personas|celebración",
        "retrato","paisaje","naturaleza|vegetación|paisaje","personas|desenfoque",
    ],
    "descartar":[
        "meme","meme|dibujo","meme|captura","sticker","sticker|dibujo","captura",
        "captura|chat","chat|pantalla","recibo","documento|recibo","captura|recibo",
        "captura|pantalla","cartel|captura","meme|pantalla","sticker|captura","chat|captura|pantalla",
    ],
    "revisar":[
        "documento","objeto","comida","coche","escritorio","habitación","dibujo",
        "comida|restaurante","ciudad","arquitectura","cartel","pantalla","desenfoque",
        "documento|captura","coche|objeto","pantalla|escritorio","objeto|desenfoque",
    ],
}
BEINGS={"personas","grupo","retrato","selfie","niños","mascota","perro","gato"}


def clean(text):
    return " ".join(unicodedata.normalize("NFC",text).casefold().strip(" #.").split())[:60]


def tags(values):
    if isinstance(values,str):
        values=values.split(",")
    if not isinstance(values,list):
        return []
    return list(dict.fromkeys(clean(x) for x in values if isinstance(x,str) and clean(x)))[:24]


def personal(tag):
    """Nombres, vínculos y recuerdos. Los pones tú: ningún modelo puede inventarlos mirando una foto."""
    return tag.startswith(("@","mi ","mis "))


def rule(topic,reason,action,include,exclude="",compare=False):
    return dict(topic=topic,reason=reason,action=action,include=tags(include),exclude=tags(exclude),
                compare=compare,active=True)


def initial():
    """Memoria sin estrenar: el filtro de basura, que puedes pausar, y unos ejemplos inventados, en pausa."""
    rules=[{**rule("Papeles, capturas y pantallas","Descartar lo que parece un documento, una captura o una pantalla, si no se ve a nadie.",
                   "descartar",JUNK),"id":"basura"}]
    for n,example in enumerate([
        rule("Ejemplo · Mascotas","Guardar las fotos en las que salga una mascota.","guardar","mascota"),
        rule("Ejemplo · Tickets","Descartar los tickets, salvo que salga alguien.","descartar","recibo","personas"),
        rule("Ejemplo · Nora a solas","Guardar los retratos en los que solo salga Nora.","guardar","@nora a solas"),
        rule("Ejemplo · Nora sin mí","Descartar las fotos de Nora en las que no salgo yo.","descartar","@nora sin mí"),
    ],1):
        rules.append({**example,"id":f"ejemplo-{n}","active":False})
    return dict(version=2,revision=0,rules=rules,decisions={},identities={},dismissed=[])


def extras(rules):
    """Etiquetas de tus criterios que Gemma no buscaría por sí sola."""
    known={clean(v) for v in VOCAB.split(",")}|{JUNK}
    return sorted({t for r in rules if r["active"] for t in r["include"]+r["exclude"] if t not in known and not personal(t)})[:50]


def converted(source):
    """HEIC y otros formatos que solo entiende macOS, pasados a JPEG con su propia herramienta."""
    with TemporaryDirectory() as folder:
        original,copy=Path(folder,"original"),Path(folder,"copia.jpg")
        original.write_bytes(source.getvalue())
        subprocess.run(["sips","-s","format","jpeg","-Z","1600",str(original),"--out",str(copy)],capture_output=True,timeout=60)
        if not copy.exists():
            raise ValueError("No puedo leer esa imagen.")
        return io.BytesIO(copy.read_bytes())


def open_image(source):
    """Abre una imagen desde memoria (BytesIO), ya girada y con 1.600 píxeles como mucho."""
    try:
        raw=Image.open(source)
    except UnidentifiedImageError:
        raw=Image.open(converted(source))
    with raw:
        if raw.width*raw.height>82000000:
            raise ValueError("Resolución excesiva. Elige una copia más pequeña.")
        raw.draft("RGB",(1600,1600))
        raw.thumbnail((1600,1600))
        return ImageOps.exif_transpose(raw).convert("RGB")


def preview(image):
    data=io.BytesIO()
    image.save(data,format="JPEG",quality=86,exif=b"")
    return data.getvalue()


def installed(folder):
    """Si un modelo opcional está descargado y se puede usar."""
    return (folder/"config.json").exists() and find_spec("mlx_vlm") is not None


@lru_cache(maxsize=1)
def model():
    from mlx_vlm import load
    return load(str(QWEN))


def ask(prompt):
    from mlx_vlm import generate
    from mlx_vlm.prompt_utils import apply_chat_template
    net,processor=model()
    for attempt in range(2):
        query=prompt+(" Responde únicamente un objeto JSON breve válido." if attempt else "")
        query=query.replace("<|","‹|").replace("|>","|›")  # El texto escrito por la persona no puede abrir marcas del modelo.
        formatted=apply_chat_template(processor,net.config,query,num_images=0)
        result=generate(net,processor,formatted,max_tokens=260,temperature=0.0,verbose=False).text
        try:
            return json.loads(result[result.index("{"):result.rindex("}")+1])
        except (ValueError,TypeError):
            continue
    raise ValueError("No he podido interpretar la respuesta. Prueba con una frase más corta.")


def parse_instruction(text,context,action):
    """Convierte una frase en un criterio con Qwen. Si no está o no la entiende, devuelve un borrador para rellenar a mano."""
    draft=rule(text[:60].strip(" .") or "Criterio nuevo",text,action if action in GENERAL else "revisar",[])
    if not installed(QWEN):
        return draft
    prompt="""Convierte una preferencia para un álbum en UNA regla reutilizable. Solo JSON
{"topic":"título breve","action":"guardar","include":["tag"],"exclude":[],"compare":false}.
action es guardar, descartar o revisar. include son las condiciones obligatorias SIMULTÁNEAS.
exclude son excepciones que bloquean la acción si aparece CUALQUIERA. compare=true solo si pide
elegir entre tomas. No añadas filtros no mencionados. Etiquetas simples en español. Usa términos
literales de esta lista si encajan: """+VOCAB+""".
Admite etiquetas nuevas. No mezcles condiciones alternativas.
Ejemplos:
"Quiero guardar las fotos de comida si sale gente" => {"topic":"Comida en compañía","action":"guardar","include":["comida","personas"],"exclude":[],"compare":false}
"Descarta la comida salvo que salga gente" => {"topic":"Comida sola","action":"descartar","include":["comida"],"exclude":["personas"],"compare":false}
"No quiero fotos de carteles" => {"topic":"Carteles","action":"descartar","include":["cartel"],"exclude":[],"compare":false}
"De cada montaña solo conservaría una" => {"topic":"Montañas","action":"revisar","include":["montaña"],"exclude":[],"compare":true}
Si es una explicación utiliza la decisión indicada, y únicamente condiciones que el usuario mencione.
Si se menciona una persona concreta, un recuerdo o viaje concreto, utiliza una etiqueta
personal con prefijo @ (ej. @viaje islandia, @nora). Nunca sustituyas esos datos por etiquetas visuales.
Ejemplo "Foto con Nora" => {"topic":"Nora","action":"guardar","include":["@nora"],"exclude":[],"compare":false}
Si no hay criterio claro deja include vacío. Texto a interpretar: """+json.dumps(
        dict(instruccion=text,decision=action,contexto=[t for t in tags(context) if t.startswith("@")]),ensure_ascii=False)
    result=ask(prompt)
    main=tags(result.get("include"))
    choice=result.get("action")
    if choice not in GENERAL or not main:
        return draft
    topic=str(result.get("topic") or main[0])[:100]
    return rule(topic,text,choice,main,tags(result.get("exclude")),result.get("compare") is True)


@lru_cache(maxsize=1)
def general():
    vector=DictVectorizer()
    examples=[(dict.fromkeys(e.split("|"),1.),action) for action,group in GENERAL.items() for e in group]
    rows,labels=zip(*examples)
    return vector,LogisticRegression(alpha=.5,max_iter=500).fit(vector.fit_transform(rows),labels)


@lru_cache(maxsize=50000)
def classify(values):
    """Qué suele hacerse con una foto que tiene estas etiquetas visuales."""
    vector,fitted=general()
    matrix=vector.transform([dict.fromkeys(values,1.)])
    p=fitted.predict_proba(matrix)[0]
    if matrix.nnz==0 or p.max()<.58:
        return "revisar"
    action=str(fitted.classes_[p.argmax()])
    return "revisar" if action=="descartar" and BEINGS.intersection(values) else action
