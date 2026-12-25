"""Entrena el filtro de basura que se publica en app/basura.json, o uno tuyo.

Uso: python herramientas/entrena_basura.py carpeta_con_basura carpeta_con_otras_fotos [salida.json]

Aprende 768 pesos sobre la huella de Apple Vision y les suma ruido gaussiano, calibrado para que el resultado sea
casi igual esté o no una foto concreta entre los ejemplos (privacidad diferencial, con EPSILON y DELTA). Por eso los pesos
se pueden publicar sin las fotos. El ruido no tiene semilla: ni quien lo entrena puede quitarlo después.
No uses como ejemplos fotos con personas."""
import json
import sys
from math import erf, exp, sqrt
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ALPHA=300        # Cuánto se encogen los pesos. Más alto, menos ruido hace falta.
EPSILON,DELTA=2,1e-5


def precision(epsilon,delta):
    """Sensibilidad entre desviación del ruido que hace falta (mecanismo gaussiano exacto, Balle y Wang, 2018)."""
    normal=lambda t:(1+erf(t/sqrt(2)))/2
    low,high=1e-6,20.
    for _ in range(200):
        mu=(low+high)/2
        leak=normal(mu/2-epsilon/mu)-exp(epsilon)*normal(-mu/2-epsilon/mu)
        low,high=(mu,high) if leak<delta else (low,mu)
    return low


def train(prints,junk):
    """Pesos con ruido. Cada fila de `prints` es una huella de norma 1; la última columna añadida es el sesgo."""
    table=np.hstack([prints,np.ones((len(prints),1))])
    assert np.linalg.norm(prints,axis=1).max()<1.0001
    weights=LogisticRegression(alpha=ALPHA,fit_intercept=False,max_iter=5000).fit(table,junk).coef_[0]
    # Cambiar una foto mueve los pesos, como mucho, dos veces la norma de su fila entre ALPHA.
    sensitivity=2*sqrt(2)/ALPHA
    return weights+np.random.default_rng().normal(size=len(weights))*sensitivity/precision(EPSILON,DELTA)


def save(weights,target,threshold=0.,**notes):
    data=dict(huella="Apple Vision, revisión 2",**notes,ruido=dict(epsilon=EPSILON,delta=DELTA),
              sesgo=round(float(weights[-1]-threshold),4),pesos=[round(float(w),4) for w in weights[:-1]])
    Path(target).write_text(json.dumps(data,ensure_ascii=False)+"\n")


def prints_of(folder):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
    import huella
    photos=[p for p in sorted(Path(folder).iterdir()) if p.suffix.lower() in (".jpg",".jpeg",".png",".heic")]
    return list(huella.measure(photos).values())


if __name__=="__main__":
    if len(sys.argv)<3:
        sys.exit(__doc__)
    junk,others=prints_of(sys.argv[1]),prints_of(sys.argv[2])
    if min(len(junk),len(others))<100:
        sys.exit("Hacen falta al menos 100 fotos de cada clase.")
    target=sys.argv[3] if len(sys.argv)>3 else "basura.json"
    save(train(np.array(junk+others),[True]*len(junk)+[False]*len(others)),target,ejemplos=len(junk)+len(others))
    print("Escrito",target)
