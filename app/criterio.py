"""Criterio personal: huella visual y personas y viajes reconocidos. Aprende de tus votos, solo en este Mac."""
import json
import time
from bisect import bisect_left
from collections import Counter, deque, namedtuple
from functools import lru_cache
from threading import Lock, Thread

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold

import aprendizaje
import basura
import huella
import personas
import viajes
from biblioteca import PHOTOS, derived, photos, write_json
from contexto import individual_choice, standing, without_person
from gaussiano import Gaussian
from motor import JUNK, classify, tags as clean_tags

RECORDS=PHOTOS/"seguimiento"   # Predicción hecha antes de cada voto, con lo aprendido hasta entonces.
VOTES,EACH,DAYS=60,20,5        # Para el primer modelo: votos en total, de cada clase y en cuántos ratos distintos.
BAD_DISCARD=.04                # Error tolerado al proponer descartar. Los umbrales salen de tus votos.
RIVAL_DISCARD=.05              # El de la regresión, que solo sirve para comparar.
BAD_KEEP=.10
LAG=50                         # Votos que puede llevar de retraso el modelo con el que se predice.
REST=15                        # Segundos entre un aprendizaje y el siguiente. Uno por voto gastaría batería para nada.
training=Lock()
learning=Lock()
quiet=Lock()                   # Quien lo tiene necesita el servidor para sí.
waiting=deque(maxlen=1)        # Perfil más reciente del que falta aprender.
latest=None                    # Último modelo terminado.
Score=namedtuple("Score","p low high rival",defaults=(None,))


@derived()
def library():
    return {r["key"]:r for r in photos()}


def recognised(key,profile,vote=None):
    """Etiquetas @ que la app conoce sin preguntar. En fotos votadas respeta tus correcciones."""
    vote=vote or {}
    found=set(personas.person_tags(key,profile.get("identities",{}),vote.get("ignorePeople",[])))
    found|={t for t in viajes.travel_tags(key,profile["rules"]) if t not in vote.get("ignoreTravel",[])}
    return found|set(vote.get("context",[]))


def limits(p,y,bad_discard=BAD_DISCARD):
    """Umbrales con los que el error observado en fotos no vistas queda dentro de lo tolerado."""
    order=np.argsort(p)
    n=np.arange(1,len(p)+1)
    good=np.where((np.cumsum(y[order])+1)/(n+2)<=bad_discard)[0]
    low=p[order][good[-1]] if len(good) else 0
    order=order[::-1]
    good=np.where((np.cumsum(~y[order])+1)/(n+2)<=BAD_KEEP)[0]
    high=p[order][good[-1]] if len(good) else 1
    return float(min(low,.45)),float(max(high,.55))


def regression():
    return LogisticRegression(alpha=1,max_iter=3000)


def fit(algorithm,prints,known,y):
    seen=Counter(t for tags in known for t in tags)
    vocabulary=sorted(t for t,n in seen.items() if n>=3)
    center=prints.mean(0)
    scale=np.linalg.norm(prints-center,axis=1).mean() or 1

    def table(x,tags):
        flags=np.array([[t in row for t in vocabulary] for row in tags],float).reshape(len(tags),-1)
        return np.hstack([(x-center)/scale,flags])
    model=algorithm().fit(table(prints,known),y)
    return lambda x,tags:model.predict_proba(table(x,tags))[:,1]


def give_way():
    """Entre un paso y el siguiente de aprender: si alguien necesita el servidor para sí, espera a que acabe."""
    with quiet:
        pass


class Learner:
    """Un algoritmo, su nota para cada foto votada sin haberla visto y los umbrales que salen de esas notas."""
    def __init__(self,algorithm,bad_discard,prints,known,y,folds):
        self.unseen=np.zeros(len(y))
        for a,b in folds:
            give_way()
            part=fit(algorithm,prints[a],[known[i] for i in a],y[a])
            self.unseen[b]=part(prints[b],[known[i] for i in b])
        self.low,self.high=limits(self.unseen,y,bad_discard)
        give_way()
        self.predict=fit(algorithm,prints,known,y)


class Model:
    """Decide el proceso gaussiano. La regresión aprende de los mismos votos, solo para compararla."""
    def __init__(self,votes):
        keys=[k for k,_,_ in votes]
        y=np.array([a=="guardar" for _,a,_ in votes],dtype=bool)
        known=[t for _,_,t in votes]
        prints=np.stack([huella.read(k) for k in keys])
        folds=list(StratifiedGroupKFold(5,shuffle=True,random_state=0).split(prints,y,huella.sessions(keys)))
        self.main=Learner(Gaussian,BAD_DISCARD,prints,known,y,folds)
        self.rival=Learner(regression,RIVAL_DISCARD,prints,known,y,folds)
        self.low,self.high=self.main.low,self.main.high
        self.unseen=dict(zip(keys,map(float,self.main.unseen)))
        self.compared=dict(zip(keys,map(float,self.rival.unseen)))
        self.examples,self.votes=votes,len(y)

    def scores(self,pairs):
        """Nota de cada (foto, etiquetas). En bloque sale mucho más barato que de una en una."""
        result={k:(self.unseen[k],self.compared[k]) for k,_ in pairs if k in self.unseen}
        fresh=[(k,v,t) for k,v,t in ((k,huella.read(k),t) for k,t in pairs if k not in result) if v is not None]
        for start in range(0,len(fresh),1000):
            keys,prints,tags=zip(*fresh[start:start+1000])
            result.update(zip(keys,zip(*(m.predict(np.stack(prints),tags) for m in (self.main,self.rival)))))
        return [self._score(*result[k]) if k in result else None for k,_ in pairs]

    def _score(self,p,other):
        return Score(float(p),self.low,self.high,Score(float(other),self.rival.low,self.rival.high))

    def score(self,key,tags):
        return self.scores([(key,tags)])[0]


@lru_cache(maxsize=2)
def _train(votes):
    y=[a=="guardar" for _,a,_ in votes]
    if len(y)<VOTES or min(sum(y),len(y)-sum(y))<EACH:
        return None
    groups=huella.sessions([k for k,_,_ in votes])
    if min(len({g for g,v in zip(groups,y) if v==side}) for side in (True,False))<DAYS:
        return None
    return Model(votes)


def examples(profile):
    """Votos de los que se aprende. Los motivos que convertiste en criterios se vinculan a sus fotos:
    desactivar el criterio o editar el comentario retira esa asociación."""
    return tuple(sorted((key,d["action"],tuple(sorted(recognised(key,profile,d))))
                        for key,d in aprendizaje.contextualize(profile)["decisions"].items()
                        if d["action"]!="revisar" and key in library() and huella.file(key).exists()))


def train(profile):
    """Modelo con todos los votos. Espera a que esté terminado."""
    global latest
    votes=examples(profile)
    with training:
        latest=_train(votes)
        return latest


def recent(profile,unknown=None):
    """El último modelo terminado, para no hacer esperar. Puede faltarle algún voto; nunca conoce el de la foto `unknown`."""
    model=latest
    if model and unknown not in model.unseen:
        votes=examples(profile)
        if len(model.unseen.keys()^{k for k,_,_ in votes})<=LAG:
            if votes!=model.examples:  # Le falta un voto, o un nombre o criterio nuevo: se pone al día por detrás.
                learn_soon(profile)
            return model
    return train(profile)


def learn(profile):
    """Aprende en segundo plano, de uno en uno. Los votos que llegan mientras tanto se aprenden juntos después."""
    waiting.append(profile)
    while waiting and learning.acquire(blocking=False):
        try:
            if waiting:
                train(waiting.pop())
                time.sleep(REST)
        finally:
            learning.release()


def learn_soon(profile):
    Thread(target=learn,args=(profile,),daemon=True).start()


def score(profile,key,tags=None):
    model=recent(profile)
    if not model or key not in library():
        return None
    return model.score(key,{t for t in tags if t.startswith("@")} if tags is not None else recognised(key,profile))


def near(key,others):
    """Si es de la misma ráfaga que otra foto o se hizo con 15 segundos de diferencia o menos."""
    row=library()[key]
    if row["burst"] and any(library()[k]["burst"]==row["burst"] for k in others):
        return True
    times=sorted(library()[k]["date"] for k in others)
    at=bisect_left(times,row["date"]-15)
    return at<len(times) and times[at]<=row["date"]+15


def record_file(key):
    return RECORDS/(key+".json")


def decide(labels,profile,scored=None,key=None,junk=None):
    """Decide el modelo principal. Si hay otro para comparar, al lado va lo que diría con las mismas reglas."""
    values=personas.portrait_context(clean_tags(labels),profile,key)
    if junk if junk is not None else key and basura.junk(key) and basura.trusted(profile["decisions"]):
        values.add(JUNK)
    rating=judge(values,profile,scored)
    if scored and scored.rival:
        other=judge(values,profile,scored.rival)
        rating["regresion"]=dict(action=other["action"],visual=other["visual"])
    return rating


def learned(values,scored):
    """Qué diría la app antes de mirar tus criterios, por qué y con qué nota."""
    if scored:
        action="descartar" if scored.p<=scored.low else "guardar" if scored.p>=scored.high else "revisar"
        return action,{"guardar":"Se parece a las fotos que sueles guardar.",
                       "descartar":"Se parece a las fotos que sueles descartar.",
                       "revisar":"Está cerca del límite de lo que sueles guardar."}[action],round(scored.p,3)
    visual=frozenset(t for t in values if not t.startswith("@") and t!=JUNK)
    if visual:
        return classify(visual),"Por las etiquetas de Gemma. Aún no hay bastantes votos tuyos para un modelo propio.",.5
    return "revisar","Aún no hay bastantes votos tuyos para opinar.",.5


def judge(values,profile,scored):
    """Tus reglas tienen la última palabra. Las que nombran personas o viajes pesan más."""
    opinion,why,note=learned(values,scored)
    action=opinion
    kept,guarded=standing(profile["rules"])
    possible=[r for r in profile["rules"] if r["active"] and r["include"] and values.issuperset(r["include"])]
    matched=[r for r in possible if not values.intersection(r["exclude"])]
    matched=[r for r in matched if any(t.startswith("@") for t in r["include"])] or matched
    if matched:
        why=" · ".join(r["topic"]+" — "+r["reason"] for r in matched)
        actions={r["action"] for r in matched}
        action=matched[0]["action"]
        if len(actions)>1:
            action,why="revisar","Criterios en conflicto. "+why
        ordered=any(without_person(t) for r in matched for t in r["include"])  # Pediste proponerlas todas, sin dudar.
        if action=="descartar" and (opinion=="guardar" and not ordered or values.intersection(kept)):
            action="revisar"
            why+=" Aun así, merece una revisión."
    if action=="descartar" and not any(t.startswith("@") for r in matched for t in r["include"]):
        if values.intersection(guarded) or any(values.intersection(r["exclude"]) for r in possible):
            action="revisar"
            why="Falta confirmar el contexto personal o se cumple una excepción de tus criterios."
    compare=any(r["compare"] for r in matched)
    direct=individual_choice(values,matched,kept)
    if direct:
        action,why,compare=direct
    return dict(action=action,why=why,compare=compare,visual=note)


def record(profile,key,observed):
    """Anota qué habría propuesto el modelo sin conocer el voto de esta foto. Nunca reescribe una anotación."""
    target=record_file(key)
    if target.exists():
        return json.loads(target.read_text())
    earlier={k:d for k,d in profile["decisions"].items() if k!=key}
    past={**profile,"decisions":earlier}
    model=recent(past,key)
    tags=recognised(key,past)
    scored=model.score(key,tags) if model else None
    if not scored:
        return None
    data=dict(rating=decide(sorted(tags)+observed,past,scored,key),votes=model.votes,
              near=near(key,[k for k in earlier if k in library()]))
    write_json(target,data)
    return data
