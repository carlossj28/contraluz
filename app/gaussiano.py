"""Proceso gaussiano: compara cada foto con todas las votadas y hace más caso a las que más se le parecen."""
import numpy as np
from scipy.linalg import cho_solve,solve_triangular
from scipy.special import erf,expit

# Rasmussen y Williams (2006), algoritmos 3.1 y 3.2, con núcleo fijo 4·exp(−d²/2).
# No se usa el de scikit-learn: calcula las distancias de una en una, varias veces más lento, y con SciPy 1.18
# en Apple Silicon lee la mitad sin limpiar de la factorización de Cholesky, que desvía la varianza.
# La factorización es la de NumPy porque, al contrario que la de SciPy, deja trabajar al resto del servidor mientras tanto.
HEIGHT=4.
# Cinco funciones de error que aproximan la media de la sigmoide (Williams y Barber, 1998).
WIDTHS=np.array([.41,.4,.37,.44,.39])[:,None]
WEIGHTS=np.array([-1854.8214151,3516.89893646,221.29346712,128.12323805,-2010.49422654])[:,None]


def kernel(a,b):
    """Parecido entre cada fila de a y cada fila de b, con un solo producto de matrices y sin copias."""
    like=a@b.T
    like-=(a*a).sum(1)[:,None]/2
    like-=(b*b).sum(1)/2
    np.minimum(like,0,out=like)
    np.exp(like,out=like)
    like*=HEIGHT
    return like


class Gaussian:
    def fit(self,x,y):
        like=kernel(x,x)
        target=y.astype(float)
        f=np.zeros(len(y))
        best=-np.inf
        diagonal=np.diag_indices(len(y))
        b=np.empty(like.shape,order="F")  # Simétrica: escribir b.T es escribir b.
        for _ in range(100):
            p=expit(f)
            w=p*(1-p)
            root=np.sqrt(w)
            np.multiply(like,root,out=b.T)
            b*=root
            b[diagonal]+=1
            upper=np.linalg.cholesky(b).T  # Traspuesta, SciPy la usa sin copiarla.
            step=w*f+target-p
            a=step-root*cho_solve((upper,False),root*(like@step),check_finite=False)
            f=like@a
            fit=-a@f/2-np.logaddexp(0,(1-2*target)*f).sum()-np.log(np.diag(upper)).sum()
            if fit-best<1e-6:
                break
            best=fit
        # Para puntuar basta la precisión simple: misma nota hasta la quinta cifra, con la mitad de memoria y mucho antes.
        self.x,self.pull,self.root,self.upper=(np.asarray(v,np.float32) for v in (x,target-p,root,upper))
        return self

    def predict_proba(self,x):
        like=kernel(self.x,np.asarray(x,np.float32))
        mean=like.T @ self.pull
        spread=np.empty(len(x))
        for start in range(0,len(x),50):  # De pocas en pocas, para no parar tampoco aquí al servidor.
            part=slice(start,start+50)
            known=solve_triangular(self.upper,self.root[:,None]*like[:,part],trans="T",check_finite=False)
            spread[part]=HEIGHT-(known*known).sum(0)
        p=((WEIGHTS*erf(WIDTHS*mean/np.sqrt(1+2*WIDTHS**2*spread))).sum(0)+WEIGHTS.sum())/2
        return np.column_stack([1-p,p])
