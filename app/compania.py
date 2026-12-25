"""Cuánta gente se ve en una foto: detectores locales y, si está instalada, Gemma. Solo guarda números, ningún rostro."""
import json
import re
import subprocess
from functools import lru_cache
from threading import Lock

import rostros
from biblioteca import TOOLS, WORK, path, write, write_json

TOOL=TOOLS/"cuerpos"
COUNTS=WORK/"huellas"/"gente"
SIMILAR=.5   # Otro cuerpo de la mitad del suyo o más no es gente del fondo.
COMPANY=re.compile(r"\b(pareja|grupo|familia|juntos|juntas|acompañad[ao]s?|amig[ao]s|dos|tres|varias personas|multitud)\b")
lock=Lock()


def file(key):
    """Cuántos cuerpos, medios cuerpos y caras ve cada detector."""
    return COUNTS/(key+".json")


def company(key):
    """Lo que dice Gemma de si hay alguien con la persona principal. La gente del fondo no cuenta."""
    return COUNTS/(key+".compania")


def boxes(key):
    """Cuerpos («c») y medios cuerpos («m») que ve Apple: tipo, x, y, ancho y alto, de 0 a 1 y desde abajo."""
    return COUNTS/(key+".cajas")


def search(key):
    """Búsqueda de tu cara donde Fotos no te nombra: parecido de la más dudosa y cuánta gente no enseña la suya."""
    return COUNTS/(key+".yo")


def measure(rows):
    """Guarda dónde están los cuerpos en las fotos que falten y ya tengan miniatura. Devuelve cuántas."""
    sources={str(path(r)):r["key"] for r in rows if not boxes(r["key"]).exists() and path(r).is_file()}
    if not sources or not TOOL.exists():
        return 0
    result=subprocess.run([str(TOOL),"--cajas",*sources],capture_output=True,text=True,timeout=300)
    made=0
    for line in result.stdout.splitlines():
        name,*found=line.split("\t")
        if name in sources:
            seen=[item.split() for item in found]
            write_json(boxes(sources[name]),[[kind,*map(float,box)] for kind,trust,*box in seen if float(trust)>=.5])
            made+=1
    return made


def _size(box):
    return (box[2]*box[3])**.5


def _overlap(a,b):
    """Parte del menor que tapa el otro: por encima de 0,6 son el mismo cuerpo."""
    wide=min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0])
    high=min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1])
    return max(0,wide)*max(0,high)/max(1e-9,min(a[2]*a[3],b[2]*b[3]))


def _owner(bodies,point):
    """El cuerpo de quien está en ese punto. Sin punto, el más grande."""
    here=[b for b in bodies if point and b[0]<=point[0]<=b[0]+b[2] and b[1]<=point[1]<=b[1]+b[3]]
    return max(here or bodies,key=_size)


def rival(key,point):
    """Tamaño del mayor de los demás cuerpos respecto al de quien está en ese punto. None si falta medirlo."""
    if not boxes(key).exists():
        return None
    found=json.loads(boxes(key).read_text())
    top=0
    for kind in "cm":
        same=[b[1:] for b in found if b[0]==kind]
        if len(same)>1:
            own=_owner(same,point)
            top=max([top]+[_size(b)/_size(own) for b in same if b is not own and _overlap(b,own)<.6])
    return top


def _couples(options):
    """A cuántos cuerpos se les puede dar una cara distinta."""
    owner={}
    def give(body,tried):
        for face in options[body]:
            if face not in tried:
                tried.add(face)
                if face not in owner or give(owner[face],tried):
                    owner[face]=body
                    return True
        return False
    return sum(give(body,set()) for body in range(len(options)))


def faceless(key,point,faces):
    """Cuántos cuerpos de un tamaño parecido al de quien está en ese punto no enseñan la cara. Una cara no vale para dos."""
    found=json.loads(boxes(key).read_text())
    hidden=0
    for kind in "cm":
        same=[b[1:] for b in found if b[0]==kind]
        if not same:
            continue
        near=[b for b in same if _size(b)>=SIMILAR*_size(_owner(same,point))]
        # La cabeza está dentro de su cuerpo y en la mitad de arriba.
        options=[[i for i,(x,y) in enumerate(faces) if b[0]<=x<=b[0]+b[2] and b[1]+b[3]/2<=y<=b[1]+b[3]] for b in near]
        hidden=max(hidden,len(near)-_couples(options))
    return hidden


def apart(key,point):
    """Si va sola aunque haya gente al fondo: nadie sale de un tamaño parecido y Gemma no ve a nadie con ella. None si no se sabe."""
    size=rival(key,point)
    if size is None:
        return None
    if size>=SIMILAR:
        return False
    return company(key).read_text()=="no" if company(key).exists() else None


@lru_cache(maxsize=50000)
def _measured(source):
    return json.loads(source.read_text())


def seen(key):
    """Recuento de los detectores. None si falta. Una vez medido no cambia: se lee del disco una sola vez."""
    return _measured(file(key)) if file(key).exists() else None


def ensure(rows,limit=200):
    """Cuenta a la gente en las fotos que falten y ya tengan miniatura. Devuelve cuántas ha contado."""
    if not TOOL.exists():
        return 0
    faces=rostros.available()
    with lock:
        ready={p.stem for p in COUNTS.glob("*.json")} if COUNTS.is_dir() else set()
        sources={}
        for row in rows:
            old=row["key"] in ready
            # Las contadas antes de instalar YuNet se completan con él.
            if (not old or faces and seen(row["key"])["yunet"] is None) and path(row).exists():
                sources[str(path(row))]=row["key"]
                if len(sources)==limit:
                    break
        if not sources:
            return 0
        result=subprocess.run([str(TOOL),*sources],capture_output=True,text=True,timeout=300)
        made=0
        for line in result.stdout.splitlines():
            name,*counts=line.split("\t")
            if name not in sources or len(counts)!=3:
                continue
            bodies,halves,found=map(int,counts)
            try:
                extra=rostros.count(name) if faces else None
            except OSError:
                continue
            write_json(file(sources[name]),dict(cuerpos=bodies,medios=halves,caras=found,yunet=extra))
            made+=1
        _measured.cache_clear()
        return made


def nobody(key):
    """Apple Vision no ve ninguna cara ni medio cuerpo. Falso mientras no se haya mirado."""
    counts=seen(key)
    return counts is not None and counts["caras"]==0 and counts["medios"]==0


def described(key):
    """Si la descripción de Gemma habla de más gente. None si no ha descrito la foto."""
    from profesor import observation
    info=observation(key)
    return bool(COMPANY.search(info["teacher"]["why"].casefold())) if info else None


def one(key):
    """Si se ve a una sola persona. None si los detectores solo ven a una pero falta que Gemma lo confirme."""
    counts=seen(key)
    if not counts or max(v for v in counts.values() if v is not None)!=1:
        return False
    more=described(key)
    if more:
        return False
    faces=counts["caras"] if counts["yunet"] is None else counts["yunet"]
    return True if more is False and faces==1 else None


def answer(key,beside):
    write(company(key),"sí" if beside else "no")
