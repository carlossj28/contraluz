"""Comparación de caras con YuNet y SFace. Opcional: sin estos modelos la app se queda con lo que ya reconoce Fotos."""
import os

os.environ.setdefault("OPENCV_LOG_LEVEL","ERROR")
from functools import lru_cache
from importlib.util import find_spec
from threading import Lock

import numpy as np

from biblioteca import MODELS, WORK, path

YUNET=MODELS/"yunet.onnx"
SFACE=MODELS/"sface.onnx"
VECTORS=WORK/"rostros"/"vectores"
lock=Lock()


@lru_cache(maxsize=1)
def opencv():
    return find_spec("cv2") is not None


def available():
    return YUNET.is_file() and SFACE.is_file() and opencv()


@lru_cache(maxsize=1)
def models():
    import cv2 as cv
    cv.setNumThreads(2)
    return cv.FaceDetectorYN.create(str(YUNET),"",(320,320),0.84,0.3,1000),cv.FaceRecognizerSF.create(str(SFACE),"")


def _detect(frame):
    """Caras de la imagen, en sus propios píxeles."""
    import cv2 as cv
    if frame is None:
        raise OSError("Sin miniatura")
    ratio=min(1.,960/max(frame.shape[:2]))
    image=cv.resize(frame,None,fx=ratio,fy=ratio,interpolation=cv.INTER_AREA) if ratio<1 else frame
    detector,_=models()
    detector.setInputSize((image.shape[1],image.shape[0]))
    _,boxes=detector.detect(image)
    if boxes is None:
        return []
    boxes=boxes.copy()
    boxes[:,:14]/=ratio
    return boxes


def count(source):
    import cv2 as cv
    with lock:
        return len(_detect(cv.imread(str(source))))


def describe(frame):
    """Dónde está cada cara, de 0 a 1 y desde arriba, y los 128 números que la resumen."""
    regions,vectors=[],[]
    with lock:
        for rect in _detect(frame):
            h,w=frame.shape[:2]
            x,y,width,height=rect[:4]
            if min(width,height)<36 or not (0<=x+width/2<w and 0<=y+height/2<h):
                continue
            recognizer=models()[1]
            vector=recognizer.feature(recognizer.alignCrop(frame,rect)).reshape(-1).copy()
            norm=np.linalg.norm(vector)
            if np.isfinite(norm) and norm>1e-6:
                vectors.append(vector/norm)
                regions.append([x/w,y/h,width/w,height/h,rect[-1]])
    return np.asarray(regions,dtype="float32").reshape(-1,5),np.asarray(vectors,dtype="float32").reshape(-1,128)


def file(row):
    return VECTORS/(row["key"]+".npz")


def extract(row):
    if file(row).exists():
        return
    import cv2 as cv
    boxes,vectors=describe(cv.imread(str(path(row))))
    VECTORS.mkdir(mode=0o700,parents=True,exist_ok=True)
    temp=file(row).with_suffix(f".{os.getpid()}.tmp")
    with temp.open("wb") as out:
        np.savez(out,boxes=boxes,vectors=vectors)
    temp.replace(file(row))


def read(row):
    with np.load(file(row),allow_pickle=False) as data:
        return data["boxes"],data["vectors"]
