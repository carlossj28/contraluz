"""Personas: los grupos que ya hace Fotos, el nombre que tú les pones y, con los modelos de caras, un cotejo propio."""
import hashlib
import io
import math
import os
from collections import Counter, defaultdict

import numpy as np
from PIL import Image, ImageOps

import compania
import rostros
from biblioteca import PHOTOS, WORK, derived, path, photos, read_json, write_json
from contexto import COMPANY, ME, UNCONFIRMED, alone_person, alone_tag, standing, without_person, without_tag

APPLE=WORK/"rostros"/"apple.json"
ALIKE=.35        # Una cara así de parecida a las tuyas puede ser la tuya aunque Fotos no te nombre.
BACKGROUND=.25   # Una cara menor que la cuarta parte de la suya puede ser gente del fondo.
ENOUGH=20        # Caras tuyas para poder comparar. Con 20 se te escapa un 2 % de tus fotos; con 5, un 5 %.
MOST=120         # Caras de referencia por persona: las más grandes.
SHOWN=30         # Caras de muestra por grupo.


@derived()
def apple():
    """Caras y grupos de cada foto según Fotos. Vacío si no se han podido leer."""
    return read_json(APPLE,{})


def memberships(key):
    return list(dict.fromkeys(f["person"] for f in apple().get(key,[])))


def person_tags(key,aliases,skipped=()):
    return sorted({aliases[p] for p in memberships(key) if p in aliases and p not in skipped})


def single_face(key):
    """Fotos solo reconoce a una persona y no se ve a nadie más. None si falta que Gemma lo confirme."""
    return compania.one(key) if len(memberships(key))==1 and len(apple().get(key,[]))<=1 else False


def subject(key,aliases):
    """La única persona con nombre, si en Fotos nadie más tiene una cara comparable.
    Quien no tiene cara o la tiene muy pequeña puede ser gente del fondo o ir con ella: eso lo aclara Gemma."""
    names=person_tags(key,aliases)
    if len(names)!=1:
        return None
    own=rest=0
    for face in apple().get(key,[]):
        if aliases.get(face["person"])==names[0]:
            own=max(own,face["size"])
        else:
            rest=max(rest,face["size"])
    return None if rest>own*BACKGROUND else names[0]


def place(key,aliases,name):
    """Dónde está su cara en la foto. None si Fotos la reconoce sin vérsela."""
    own=[f for f in apple().get(key,[]) if f["size"] and aliases.get(f["person"])==name]
    best=max(own,key=lambda f:f["size"],default=None)
    return best and (best["x"],best["y"])


def alone(key,aliases,name):
    """Si sale a solas: True, False o None si no se ha podido comprobar."""
    if subject(key,aliases)!=name:
        return False
    single,beside=single_face(key),compania.apart(key,place(key,aliases,name))
    if single or beside:
        return True
    return None if single is None and beside is None else False


def portrait_context(labels,profile,key=None):
    """Añade «a solas» y «sin mí» cuando consta. Un único nombre reconocido no basta. Respeta tus correcciones."""
    values=set(labels)
    aliases=profile.get("identities",{})
    named=values.intersection({ME,*aliases.values()})
    if key and len(named)==1 and ME not in named and without_me(key,aliases):
        values.add(without_tag(next(iter(named))))
    stated={t for t in values if alone_person(t)}
    people=values.intersection({*aliases.values(),*standing(profile["rules"])[1]})|{alone_person(t) for t in stated}
    if len(people)!=1 or values.intersection(COMPANY-people):
        return values-stated
    name=next(iter(people))
    if not stated and key:
        sure=alone(key,aliases,name)
        if sure is not False:
            values.add(alone_tag(name))
        if sure is None:
            values.add(UNCONFIRMED)
    return values


@derived()
def single_rows():
    """Fotos en las que solo se reconoce a una persona."""
    return [r for r in photos() if len(memberships(r["key"]))==1]


def _subjects(profile,person):
    """De quién hablan tus criterios activos de «a solas» o de «sin mí»."""
    return {person(t) for r in profile["rules"] if r["active"] for t in r["include"]}-{None}


def to_count(profile):
    """Fotos que puede decidir un criterio «a solas» y en las que falta saber si va con alguien."""
    aliases=profile.get("identities",{})
    names=_subjects(profile,alone_person)
    rows=[r for r in photos() if (name:=subject(r["key"],aliases)) in names and not single_face(r["key"])
          and compania.apart(r["key"],place(r["key"],aliases,name)) is None] if names else []
    return sorted(rows,key=lambda r:(r["key"] in profile["decisions"],not path(r).is_file(),r["date"]))


def alone_count(name,aliases):
    return sum(subject(r["key"],aliases)==name for r in photos())


def votes_on(profile,tag):
    """Qué has votado en las fotos a las que se aplicaría una etiqueta «a solas» o «sin mí»."""
    from aprendizaje import contextualize
    who,names=without_person(tag),{ME,*profile.get("identities",{}).values()}
    def holds(key,labels):
        if who:  # En las ya votadas no se te ha buscado la cara: basta con quién nombra Fotos.
            return names.intersection(labels)=={who}
        return tag in portrait_context(labels,profile,key)
    decisions=enrich(contextualize(profile))["decisions"]
    return Counter(d["action"] for key,d in decisions.items() if holds(key,d["tags"]+d["context"]))


def enrich(data):
    aliases=data.get("identities",{})
    decisions={}
    for key,v in data["decisions"].items():
        linked=person_tags(key,aliases,v.get("ignorePeople",[]))
        decisions[key]={**v,"context":list(dict.fromkeys(v.get("context",[])+linked))}
    return {**data,"decisions":decisions}


# --- Cotejo propio de caras, solo si están YuNet y SFace ---

def pair(faces,boxes):
    """Qué cara medida aquí corresponde a cada cara de Fotos, por su sitio en la imagen. Fotos mide desde abajo."""
    near=sorted((math.hypot((f["x"]-x)/w-.5,(1-f["y"]-y)/h-.5),j,k)
                for j,f in enumerate(faces) if f["size"] for k,(x,y,w,h,_) in enumerate(boxes))
    found={}
    for distance,j,k in near:
        if distance<.48 and j not in found and k not in found.values():
            found[j]=k
    return found


def _references(aliases):
    """Fotos de las que sacar caras de referencia de cada nombre: las de cara más grande que ya tienen miniatura."""
    here=set(os.listdir(PHOTOS)) if PHOTOS.is_dir() else set()
    best=defaultdict(list)
    for i,row in enumerate(photos()):
        for f in apple().get(row["key"],[]):
            if f["person"] in aliases and f["size"] and path(row).name in here:
                best[aliases[f["person"]]].append((-f["size"],i))
    chosen={i for found in best.values() for _,i in sorted(found)[:MOST]}
    return [photos()[i] for i in sorted(chosen)]


def study(aliases,limit=25):
    """Mide unas cuantas caras de referencia de las que falten. Devuelve cuántas fotos ha mirado."""
    if not aliases or not rostros.available():
        return 0
    rows=[r for r in _references(aliases) if not rostros.file(r).exists()][:limit]
    for row in rows:
        rostros.extract(row)
    return len(rows)


@derived(2)
def _gallery(aliases,_):
    aliases=dict(aliases)
    vectors,names,keys=[],[],[]
    for row in _references(aliases):
        if rostros.file(row).exists():
            boxes,found=rostros.read(row)
            faces=apple().get(row["key"],[])
            for j,k in pair(faces,boxes).items():
                if faces[j]["person"] in aliases:
                    vectors.append(found[k])
                    names.append(aliases[faces[j]["person"]])
                    keys.append(row["key"])
    return np.array(vectors,dtype="float32").reshape(-1,128),np.array(names,dtype=object),np.array(keys,dtype=object)


def gallery(aliases):
    """Caras de referencia ya medidas: vectores, de quién son y de qué foto salen."""
    done=len(os.listdir(rostros.VECTORS)) if rostros.VECTORS.is_dir() else 0
    return _gallery(tuple(sorted(aliases.items())),done)


def signature(key,aliases):
    """Si cambias los nombres que importan en esta foto, lo comprobado con los anteriores deja de valer."""
    relevant=sorted(p for p,name in aliases.items() if name==ME)+sorted((p,aliases[p]) for p in memberships(key) if p in aliases)
    return hashlib.sha256(repr(relevant).encode()).hexdigest()[:16]


def _searched(key,aliases):
    found=read_json(compania.search(key))
    return found if found and found["firma"]==signature(key,aliases) else None


def look(rows,aliases):
    """Te busca donde Fotos no te nombra: caras parecidas a la tuya y gente que no enseña la suya.
    Solo guarda dos números por foto. Sin caras tuyas suficientes para comparar no concluye nada."""
    known,names,_=gallery(aliases)
    mine=known[names==ME]
    if len(mine)<ENOUGH:
        return 0
    done=0
    for row in rows:
        key=row["key"]
        named_here=person_tags(key,aliases)
        if len(named_here)!=1 or named_here[0]==ME or _searched(key,aliases) or not path(row).is_file() or not compania.boxes(key).exists():
            continue
        rostros.extract(row)
        boxes,vectors=rostros.read(row)
        faces=apple().get(key,[])
        matched=pair(faces,boxes)
        heads=[(x+w/2,1-y-h/2) for x,y,w,h,_ in boxes]  # Fotos y los cuerpos se miden desde abajo.
        own=max((f["size"] for f in faces if aliases.get(f["person"])==named_here[0]),default=0)
        named=set()
        turned=doubtful=0
        for j,face in enumerate(faces):
            friend=face["person"] in aliases
            if not face["size"]:
                turned+=friend
            elif j in matched:
                if friend:
                    named.add(matched[j])
            elif friend:
                heads.append((face["x"],face["y"]))
            elif face["size"]>own*BACKGROUND:
                doubtful+=1  # Fotos ve una cara sin nombre que aquí no se puede comparar.
        rest=[v for i,v in enumerate(vectors) if i not in named]
        alike=float((mine @ np.array(rest).T).max()) if rest else 0
        hidden=max(0,compania.faceless(key,place(key,aliases,named_here[0]),heads)-turned)
        write_json(compania.search(key),dict(yo=round(alike,3),ocultos=max(hidden,doubtful),firma=signature(key,aliases)))
        done+=1
    return done


def without_me(key,aliases):
    """Si se te ha buscado en la foto y no estás. Mientras falte mirarlo, no se da por hecho."""
    found=_searched(key,aliases) if compania.search(key).exists() else None
    return bool(found) and found["yo"]<ALIKE and not found["ocultos"]


def to_look(profile):
    """Fotos sin votar que puede decidir un criterio «sin mí» y en las que falta buscar tu cara."""
    aliases=profile.get("identities",{})
    wanted=_subjects(profile,without_person)
    if not wanted or not rostros.available():
        return []
    return [r for r in photos() if r["key"] not in profile["decisions"] and set(names:=person_tags(r["key"],aliases))<=wanted
            and len(names)==1 and not _searched(r["key"],aliases)]


def _candidates(vectors,aliases,skip=(),key=None):
    """A quién se parecen unas caras, solo si se distingue claramente de los demás nombres."""
    known,names,keys=gallery(aliases)
    use=keys!=key
    known,names=known[use],names[use]
    found=set()
    if not len(known):
        return []
    for scores in vectors@known.T:
        best=int(np.argmax(scores))
        name=names[best]
        other,same=scores[names!=name],scores[names==name]
        if name in skip or len(other) and scores[best]-other.max()<.08:
            continue
        if scores[best]>=.60 or scores[best]>=.50 and sum(same>=.45)>=2:
            found.add(name)
    return sorted(found)


def suggestions(row,aliases):
    """Personas con nombre que podrían salir en la foto aunque Fotos no las haya agrupado."""
    if not aliases or not rostros.available() or not path(row).is_file():
        return []
    rostros.extract(row)
    return _candidates(rostros.read(row)[1],aliases,person_tags(row["key"],aliases),row["key"])


def manual_matches(blob,aliases):
    if not aliases or not rostros.available():
        return []
    with Image.open(io.BytesIO(blob)) as img:
        img.thumbnail((1200,1200))
        frame=np.asarray(ImageOps.exif_transpose(img).convert("RGB"))[:,:,::-1].copy()
    return _candidates(rostros.describe(frame)[1],aliases)


# --- Panel de personas ---

@derived()
def groups():
    """Cada grupo de Fotos: nombre que tiene allí, en cuántas fotos sale y dónde está su cara, de mayor a menor."""
    found={}
    for i,row in enumerate(photos()):
        best={}
        for f in apple().get(row["key"],[]):
            group=found.setdefault(f["person"],dict(name=f["name"],faces=[]))
            if f["size"]>.005 and 0<=f["x"]<=1 and 0<=f["y"]<=1 and f["size"]>best.get(f["person"],(0,))[0]:
                best[f["person"]]=(f["size"],f["x"],1-f["y"])
        for person in set(memberships(row["key"])):
            found[person]["faces"].append((*best.get(person,(0,0,0)),i))
    for group in found.values():
        group["faces"].sort(reverse=True)
    return found


def cards(profile):
    """Los grupos que ya se pueden enseñar: con nombre, primero; después, los que salen en más fotos."""
    names=profile.get("identities",{})
    here=set(os.listdir(PHOTOS)) if PHOTOS.is_dir() else set()
    rows=photos()
    output=[]
    for person,group in groups().items():
        shown=[i for size,_,_,i in group["faces"] if size and path(rows[i]).name in here][:SHOWN]
        if shown or person in names:
            output.append(dict(id=person,name=group["name"],total=len(group["faces"]),positions=shown))
    return sorted(output,key=lambda g:(g["id"] not in names,not g["name"],-g["total"]))


@derived(400)
def crop(person,position):
    face=next((f for f in groups().get(person,{"faces":[]})["faces"] if f[3]==position and f[0]),None)
    if not face:
        raise KeyError(person)
    size,x,y,_=face
    with Image.open(path(photos()[position])) as image:
        w,h=image.size
        side=min(max(60,int(size*3.36*min(w,h))),w,h)
        left,top=max(0,min(w-side,round(x*w-side/2))),max(0,min(h-side,round(y*h-side/2)))
        data=io.BytesIO()
        image.crop((left,top,left+side,top+side)).resize((176,176),Image.Resampling.LANCZOS).convert("RGB").save(data,format="JPEG",quality=86)
        return data.getvalue()
