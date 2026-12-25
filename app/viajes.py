"""Viajes: el destino y las fechas salen de tu frase; qué fotos son del viaje, de dónde y cuándo se hicieron."""
import math
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from biblioteca import PHOTOS, derived, photos, read_json

TRAVEL_WORDS=r"\b(viajes?|vacaciones|escapada|estuve|visita|viajamos|ruta|luna de miel|visite|fuimos|cuando fui|destino|verano en|dias en|finde en)\b"
MONTHS="enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
MONTH="|".join(MONTHS)
# Palabras que siguen a una preposición sin ser un destino, aunque en algún sitio haya un pueblo que se llame así.
COMMON=set("""mi mis tu tus su sus nuestro nuestra el la las lo los un una unos unas este esta ese esa todo toda todos todas otro otra
casa playa campo monte montana pueblo ciudad norte sur este oeste costa verano invierno otono primavera semana santa navidad ano anos
fin finde puente luna miel dia dias noche viaje viajes vacaciones escapada ruta visita fotos foto familia amigos amigas pareja boda
trabajo cuando que donde con sin para guardar borrar descartar conservar revisar""".split())|set(MONTHS)


def norm(value):
    simple=unicodedata.normalize("NFKD",value.casefold())
    return " ".join(re.sub(r"[^a-z0-9 ]"," ","".join(c for c in simple if not unicodedata.combining(c))).split())


@derived()
def geo():
    """País y posición aproximada de cada foto. Vacío hasta que se conecta con Fotos."""
    return read_json(PHOTOS/"destinos.json",{})


@lru_cache(maxsize=1)
def countries():
    import pycountry
    from babel import Locale
    names=Locale.parse("es").territories
    result={}
    for c in pycountry.countries:
        label=names.get(c.alpha_2,c.name)
        for word in (label,c.name,c.alpha_3):
            result[norm(word)]=(c.alpha_3,label)
    for alias,key in {"eeuu":"usa","estados unidos de america":"usa","reino unido":"gbr","uk":"gbr","holanda":"nld","inglaterra":"gbr",
                      "republica checa":"cze","birmania":"mmr","costa de marfil":"civ","bosnia":"bih","emiratos arabes":"are",
                      "macedonia":"mkd","palestina":"pse"}.items():
        result[alias]=result[key]
    result.pop("granada",None)  # En español casi siempre es la ciudad. El país queda como «Grenada».
    return result


@lru_cache(maxsize=1)
def cities():
    import geonamescache
    return list(geonamescache.GeonamesCache().get_cities().values())


@lru_cache(maxsize=1)
def city_names():
    """Las ciudades con cada nombre: primero las que lo tienen como oficial y, en cada grupo, la más poblada."""
    official,other={},{}
    for c in sorted(cities(),key=lambda c:-c["population"]):
        official.setdefault(norm(c["name"]),[]).append(c)
        for n in c["alternatenames"]:
            other.setdefault(n.casefold(),[]).append(c)
    for spanish,english in {"nueva york":"new york city","nueva delhi":"new delhi","londres":"london","tokio":"tokyo","lisboa":"lisbon"}.items():
        official[spanish]=official[english]
    return {n:official.get(n,[])+other.get(n,[]) for n in official.keys()|other.keys()}


def distance(place,lat,lon):
    if place.get("lat") is None:
        return math.inf
    a,b=math.radians(place["lat"]),math.radians(lat)
    chord=math.sin((a-b)/2)**2+math.cos(a)*math.cos(b)*math.sin(math.radians(place["lon"]-lon)/2)**2
    return 12742*math.asin(math.sqrt(min(1,chord)))


@derived()
def spots():
    """Los sitios distintos donde tienes fotos."""
    return list({(p["lat"],p["lon"]):p for p in geo().values() if p.get("lat") is not None}.values())


@derived(256)
def destination(word,zone=""):
    """País o ciudad. Si hay varias con ese nombre: la del viaje que ya guardaste, la que más has fotografiado o la más poblada."""
    key=norm(word)
    if key in countries():
        code,label=countries()[key]
        return dict(code=code,label=label)
    found=city_names().get(key)
    if not found:
        raise ValueError("No he podido ubicar ese destino. Prueba con el nombre de la ciudad o el país.")
    near=lambda c:sum(distance(p,c["latitude"],c["longitude"])<=35 for p in spots())
    city=max(found,key=lambda c:(c["timezone"]==zone,near(c))) if len(found)>1 else found[0]
    return dict(city=city["geonameid"],label=word.strip().title(),lat=city["latitude"],lon=city["longitude"],zone=city["timezone"])


def wanted(text):
    """Destinos que puede nombrar la frase, tal como están escritos y el más probable primero: países y, tras una preposición, ciudades."""
    words=norm(text).split()
    written=re.findall(r"[^\W_]+",text)
    if len(written)!=len(words):
        written=words
    spans=[(i,n," ".join(words[i:i+n])) for n in (4,3,2,1) for i in range(len(words)-n+1)]
    label={p:" ".join(written[i:i+n]) for i,n,p in reversed(spans)}
    lands=[p for _,_,p in spans if p in countries() and (len(p)>3 or p in ("usa","uk"))]
    towns=[]
    for i,n,phrase in sorted(spans,key=lambda s:(s[0]>0 and words[s[0]-1] not in ("a","en"),-s[1])):
        if i and words[i-1] in ("a","en","de","por","hasta","desde") and not set(phrase.split())<=COMMON \
                and not re.search(r"\d",phrase) and phrase not in lands and phrase in city_names():
            towns.append(phrase)
    inside=[]
    if lands:
        import pycountry
        iso=pycountry.countries.get(alpha_3=countries()[lands[0]][0]).alpha_2
        inside=[t for t in towns if any(c["countrycode"]==iso for c in city_names()[t])]
    return [label[p] for p in dict.fromkeys(inside+lands+towns)]


def is_trip(text):
    phrase=norm(text)
    if re.search(TRAVEL_WORDS,phrase):
        return True
    if not re.search(r"\b(?:19|20)\d{2}\b",phrase):
        return False
    if re.search(r"\bfotos (?:que hice |que saque )?(?:de|en)\b",phrase):
        return bool(wanted(text))
    rest=re.sub(r"\b(?:en |de )?(?:19|20)\d{2}\b","",phrase).strip()
    return rest in countries() or 0<len(rest.split())<=3 and rest in city_names()


def period(text):
    """Año, mes, primer día y último que dice la frase. 0 o vacío si no los dice."""
    phrase=norm(text)
    years=sorted({int(y) for y in re.findall(r"\b(?:19|20)\d\d\b",phrase)})
    months=[i for i,name in enumerate(MONTHS,1) if re.search(rf"\b{name}\b",phrase)]
    year,month=years[0] if len(years)==1 else 0,months[0] if len(months)==1 else 0
    span=re.search(rf"\b(\d\d?)(?: de ({MONTH}))?(?: (?:del? )?(\d{{4}}))? (?:al?|y(?: el)?|hasta(?: el)?) (\d\d?) de ({MONTH})\b",phrase)
    if not span or not years:
        return year,month,"",""
    last=(years[-1],MONTHS.index(span[5])+1,int(span[4]))
    first=[int(span[3] or years[0]),MONTHS.index(span[2] or span[5])+1,int(span[1])]
    if len(years)==1 and tuple(first)>last:
        first[0]-=1  # «Del 28 de diciembre al 4 de enero de 2020» empieza el año anterior.
    try:
        return 0,0,str(date(*first)),str(date(*last))
    except ValueError:
        raise ValueError("Revisa las fechas: alguno de esos días no existe.") from None


def anchor(place,target):
    if "code" in target:
        return place["code"]==target["code"]
    return distance(place,target["lat"],target["lon"])<=35


def zone_for(target,place):
    if "zone" in target:
        return target["zone"]
    import pycountry
    iso=pycountry.countries.get(alpha_3=target["code"]).alpha_2
    nearby=(c for c in cities() if c["countrycode"]==iso)
    best=min(nearby,key=lambda c:distance(place,c["latitude"],c["longitude"]),default=None)
    return best["timezone"] if best else "UTC"


def find_visits(word,year=0,month=0,start="",end=""):
    """Estancias en un destino: seguidas, sin fotos en otro país de por medio ni más de diez días sin ninguna."""
    target=destination(word)
    known=geo()
    points=[]
    for row in photos():
        place=known.get(row["key"],{})
        if not row["date"] or place.get("lat") is None:
            continue
        points.append((row["date"],anchor(place,target),place))
    points.sort(key=lambda t:t[0])
    visits=[]
    foreign=False
    for stamp,found,place in points:
        if not found:
            foreign=foreign or place["code"]!="water"
            continue
        if not visits or foreign or stamp-visits[-1][-1][0]>10*86400:
            visits.append([])
        visits[-1].append((stamp,place))
        foreign=False
    selected=[]
    for visit in visits:
        zone=ZoneInfo(zone_for(target,visit[0][1]))
        left=datetime.fromtimestamp(visit[0][0],zone).date()
        right=datetime.fromtimestamp(visit[-1][0],zone).date()
        days=[left+timedelta(days=n) for n in range((right-left).days+1)]
        if not any((not year or d.year==year) and (not month or d.month==month) for d in days):
            continue
        if start:
            left=max(left,date.fromisoformat(start))
        if end:
            right=min(right,date.fromisoformat(end))
        spec=dict(destination=word,zone=zone.key,start=str(left),end=str(right),probable=True)
        if left<=right and spec not in selected:
            selected.append(spec)
    return selected


@derived(128)
def membership(destination_name,start,end,zone_name):
    target=destination(destination_name,zone_name)
    zone=ZoneInfo(zone_name)
    left,right=date.fromisoformat(start),date.fromisoformat(end)
    if right<left:
        raise ValueError("La fecha final debe ser posterior al inicio.")
    known=geo()
    found={}
    for row in photos():
        if not row["date"] or not left<=datetime.fromtimestamp(row["date"],zone).date()<=right:
            continue
        place=known.get(row["key"],{"code":"unknown"})
        if place["code"]=="screen":
            evidence="screen"
        elif anchor(place,target):
            evidence="gps"
        elif place["code"] in ("unknown","water") and ("code" in target or place.get("lat") is None):
            evidence="probable"
        else:
            evidence="other"
        found[row["key"]]=evidence
    return found


def members(spec):
    return membership(spec["destination"],spec["start"],spec["end"],spec["zone"])


def preview(spec):
    counts=Counter(members(spec).values())
    if not counts["gps"]:
        raise ValueError("No encuentro fotos con ubicación en ese destino y esas fechas.")
    return {**spec,"gps":counts["gps"],"probables":counts["probable"],"screens":counts["screen"],"other":counts["other"],
            "city":"city" in destination(spec["destination"],spec["zone"])}


def trips(key,rules):
    """Viajes de tus criterios activos a los que pertenece una foto, y por qué."""
    found=[]
    for r in rules:
        spec=r.get("travel")
        if spec and r["active"]:
            evidence=members(spec).get(key)
            if evidence=="gps" or evidence=="probable" and spec["probable"]:
                found.append((r["include"][0],evidence,spec))
    return found


def travel_tags(key,rules):
    return list(dict.fromkeys(tag for tag,_,_ in trips(key,rules)))


def source(row,rules):
    """Para enseñar junto a la foto por qué cuenta como parte de un viaje."""
    for tag,evidence,spec in trips(row["key"],rules):
        day=datetime.fromtimestamp(row["date"],ZoneInfo(spec["zone"])).date()
        why="Ubicación en "+destination(spec["destination"],spec["zone"])["label"] if evidence=="gps" else "Coincide por fecha · viaje probable"
        return dict(tag=tag,day=str(day),evidence=why)
    return {}


def intention(text):
    """Qué se pide hacer con el viaje. Las excepciones y dudas impiden aplicar una decisión a todo él."""
    phrase=norm(text)
    if re.search(r"\b(?:revis\w*|pregunt\w*|dud\w*|decidir|salvo|excepto|solo si|menos las|si apare\w*)\b",phrase):
        return "revisar"
    if re.search(r"\bno (?:quiero |hay que |me |se )?(?:borr\w*|elimin\w*|descart\w*)\b",phrase):
        return "guardar"
    if re.search(r"\bno\b",phrase):
        return "revisar"
    discard=re.search(r"\b(?:descart\w*|borr\w*|elimin\w*)\b",phrase)
    keep=re.search(r"\b(?:guard\w*|conserv\w*|manten\w*|quedarme)\b",phrase)
    return "revisar" if discard and keep else "descartar" if discard else "guardar"


def interpret(text):
    """Propone un criterio por cada viaje que encaja con la frase. No aplica nada: lo decides tú en el editor."""
    places=wanted(text)
    if not places:
        raise ValueError("Indica un destino concreto, por ejemplo «Viaje a Islandia en 2019».")
    when=period(text)
    word,visits=next(((p,v) for p in places if (v:=find_visits(p,*when))),(places[0],[]))
    if not visits:
        return dict(visits=[],destination=word,message="Sin fotos con ubicación que confirmen ese viaje. Comprueba el destino o el año.")
    label=destination(word)["label"]
    choices=[dict(topic=label+" · "+spec["start"],reason=text,action=intention(text),include=["@viaje "+label.lower()+" "+spec["start"]],
                  exclude=[],compare=False,active=True,travel=preview(spec)) for spec in visits]
    return dict(visits=choices,destination=word)
