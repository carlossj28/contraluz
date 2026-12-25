"""Etiquetas personales: quién sale a solas y quién sale sin ti. La app no trae ningún nombre: los pones tú."""
import re

from viajes import norm

ME="@yo"
ALONE=" a solas"    # No se ve a nadie más.
WITHOUT=" sin mí"   # Sale esa persona, con quien sea, y se ha comprobado que tú no.
UNCONFIRMED="@a solas sin confirmar"   # Solo se ve a una persona, pero falta que Gemma lo confirme.
COMPANY={ME,"grupo","pareja","amigas","amigos","familia","dos personas","varias personas","@mi pareja","@acompañada"}
SEEN=r"(?:es|soy|sale|salga|salgo|aparece|aparezca|aparezco|esta|este|estoy|se ve)"
KEEP=r"(?:guard|conserv)(?:ar|a|o)(?:l[ao]s?)?"
DROP=r"(?:borr|descart|elimin|quit)(?:ar|a|o)(?:l[ao]s?)?|fuera"
ABSENT=r"\bsin mi$|\b(?:(?:si|cuando|donde|que|pero|y) )?(?:yo )?no (?:salgo|salga|aparezco|aparezca|estoy|este)(?: yo)?\b"
FILLER=set("""a al aqui cuando de del donde el en es esta este estoy favor foto fotos imagen la las lo los para por que retrato
retratos sale salga salgo aparece aparezca aparezco se selfie selfies siempre soy toda todas un una ve""".split())


def alone_tag(name):
    return name+ALONE


def alone_person(tag):
    """De quién habla una etiqueta de «sale a solas». None si es otra etiqueta."""
    return tag[:-len(ALONE)] if tag.startswith("@") and tag.endswith(ALONE) else None


def without_tag(name):
    return name+WITHOUT


def without_person(tag):
    """De quién habla una etiqueta de «sale sin mí». None si es otra etiqueta."""
    return tag[:-len(WITHOUT)] if tag.startswith("@") and tag.endswith(WITHOUT) else None


def _mention(text,names):
    """Frases del texto y la única persona conocida que nombra. None si no hay ninguna o hay varias."""
    known={norm(n[1:]):n for n in names if n.startswith("@") and norm(n[1:])}
    clauses=[c for c in map(norm,re.split(r"[^\w\s]+",text)) if c]
    if not known or not clauses:
        return None
    who="|".join(sorted(map(re.escape,known),key=len,reverse=True))
    if len(set(re.findall(rf"\b(?:{who})\b"," . ".join(clauses))))!=1:
        return None
    return clauses,who,known


def _order(name,rest):
    """Qué pide el resto de la frase, y si no dice nada más."""
    orders={a for a,form in (("guardar",KEEP),("descartar",DROP)) if any(re.fullmatch(form,w) for w in rest)}
    extra=[w for w in rest if w not in FILLER and not re.fullmatch(KEEP+"|"+DROP,w)]
    return dict(name=name,action=next(iter(orders)) if len(orders)==1 else None,complete=not extra and len(orders)<2)


def read_alone(text,names):
    """Lee frases como «Es Nora sola. Borrar.» sin adivinar: quién sale a solas, qué hacer y si no dice nada más."""
    found=_mention(text,names)
    if not found:
        return None
    clauses,who,known=found
    after=rf"\b({who})(?: (?:{SEEN}|el|ella))* (?:solo|sola|solito|solita|a solas|en solitario)\b(?: y nadie mas)?"
    before=rf"\b(?:solo|solamente|unicamente)(?: {SEEN})*(?: a)? ({who})\b(?: y nadie mas)?(?! (?:y|e|con)\b)"
    name,rest=None,[]
    for clause in clauses:
        match=None if name else re.search(after,clause) or re.search(before,clause)
        if match:
            lead=clause[:match.start()].split()
            if {"no","ni","nunca","tampoco"}&set(lead) or match[0].startswith("sol") and lead and re.fullmatch(KEEP+"|"+DROP,lead[-1]):
                return None  # «Borrar solo Nora» no dice que Nora salga a solas.
            name=known[match[1]]
            tail=clause[match.end():]
            if name==ME and tail:
                return None  # «Yo solo guardo…» habla de mí, no de la foto.
            clause=" ".join(lead)+tail
        rest+=clause.split()
    return _order(name,rest) if name else None


def read_without(text,names):
    """Lee frases como «Nora sin mí. Borrar.» o «Nora, si no salgo yo, fuera.» sin adivinar."""
    found=_mention(text,set(names)-{ME})
    if not found:
        return None
    clauses,who,known=found
    name,absent,rest=None,False,[]
    for clause in clauses:
        clause,times=re.subn(ABSENT," ",clause)
        absent=absent or times>0
        match=re.search(rf"\b(?:{who})\b",clause)
        if match:
            name=known[match[0]]
            clause=re.sub(rf"\b(?:{who})\b"," ",clause)
        rest+=clause.split()
    return _order(name,rest) if name and absent else None


def standing(rules):
    """Lo que tus criterios activos protegen: viajes que quieres conservar y personas pendientes de cómo salen."""
    active=[r for r in rules if r["active"] and r["include"]]
    kept={t for r in active if r.get("travel") and r["action"]=="guardar" for t in r["include"]}
    guarded={alone_person(t) or without_person(t) for r in active for t in r["include"]}-{None}
    return kept,guarded


def individual_choice(values,matched,kept=()):
    """Un criterio explícito de «a solas» prevalece sobre una puntuación aprendida. Acción, motivo y si hay que comparar."""
    alone=[t for t in values if alone_person(t)]
    if len(alone)!=1 or values.intersection(COMPANY-{alone_person(alone[0])}):
        return None
    chosen=next((r for r in matched if alone[0] in r["include"]),None)
    if not chosen or chosen["action"]=="descartar" and values.intersection(kept):
        return None  # Choca con un viaje que quieres conservar: decides tú.
    why=chosen["topic"]+" — "+chosen["reason"]
    if chosen["action"]=="descartar" and UNCONFIRMED in values:
        return "revisar",why+" Solo veo a esa persona, pero no he podido comprobar que no vaya con alguien.",chosen["compare"]
    return chosen["action"],why,chosen["compare"]
