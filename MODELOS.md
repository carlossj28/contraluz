# Modelos, bibliotecas y datos de terceros

Contraluz funciona sin descargar ningún modelo. Los de esta lista son opcionales, no vienen incluidos y cada uno tiene su licencia. Comprobado el 25 de diciembre de 2026: mira la página de cada uno antes de usarlo.

## Modelos opcionales

Todos van en `datos/modelos/`. Ejecuta los comandos desde la carpeta de Contraluz y vuelve a abrir la app al terminar.

### YuNet y SFace: comparar caras

| Modelo | Página | Licencia | Tamaño |
| --- | --- | --- | --- |
| YuNet | [opencv/face_detection_yunet](https://huggingface.co/opencv/face_detection_yunet) | MIT | 0,2 MB |
| SFace | [opencv/face_recognition_sface](https://huggingface.co/opencv/face_recognition_sface) | Apache 2.0 | 39 MB |

```bash
zsh instalar.command caras
```

```bash
mkdir -p datos/modelos
```

```bash
curl -L -o datos/modelos/yunet.onnx https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx
```

```bash
curl -L -o datos/modelos/sface.onnx https://huggingface.co/opencv/face_recognition_sface/resolve/main/face_recognition_sface_2021dec.onnx
```

Para comprobar la descarga, `shasum -a 256 datos/modelos/*.onnx` tiene que dar:

```text
0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79  datos/modelos/sface.onnx
8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4  datos/modelos/yunet.onnx
```

### Gemma y Qwen: describir fotos y entender frases

| Modelo | Página | Original | Licencia | Tamaño |
| --- | --- | --- | --- | --- |
| Gemma 4 E4B, 4 bits | [mlx-community/gemma-4-e4b-it-4bit](https://huggingface.co/mlx-community/gemma-4-e4b-it-4bit) | [google/gemma-4-E4B-it](https://huggingface.co/google/gemma-4-E4B-it) | Apache 2.0. La conversión lleva la etiqueta «gemma» | 5,2 GB |
| Qwen3-VL 4B Instruct, 4 bits | [mlx-community/Qwen3-VL-4B-Instruct-4bit](https://huggingface.co/mlx-community/Qwen3-VL-4B-Instruct-4bit) | [Qwen/Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) | Apache 2.0 | 3,1 GB |

```bash
zsh instalar.command gemma
```

```bash
.venv/bin/hf download mlx-community/gemma-4-e4b-it-4bit --local-dir datos/modelos/gemma
```

```bash
.venv/bin/hf download mlx-community/Qwen3-VL-4B-Instruct-4bit --local-dir datos/modelos/qwen
```

Puedes instalar solo uno de los dos.

### Apple Vision

Calcula la huella de cada foto y cuenta caras y cuerpos. Viene con macOS y no se redistribuye nada de Apple.

## Incluido en este repositorio

| Archivo | Qué es | Origen y licencia |
| --- | --- | --- |
| `app/basura.json` | El filtro de papeles, capturas y pantallas: 768 pesos y un límite | Propio. Entrenado con 1.221 fotos sin personas de una sola fototeca, con ruido de privacidad diferencial (ε = 2, δ = 10⁻⁵), que limita lo que se puede averiguar de cualquiera de ellas |
| `ayudantes/mapa.json` | Fronteras simplificadas, para saber en qué país se hizo cada foto sin conexión | [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/), dominio público |

## Bibliotecas

Se instalan con `instalar.command`; no están en el repositorio.

| Biblioteca | Licencia |
| --- | --- |
| [FastAPI](https://github.com/fastapi/fastapi), [Pydantic](https://github.com/pydantic/pydantic) | MIT |
| [Uvicorn](https://github.com/encode/uvicorn), [NumPy](https://github.com/numpy/numpy), [SciPy](https://github.com/scipy/scipy), [scikit-learn](https://github.com/scikit-learn/scikit-learn), [Babel](https://github.com/python-babel/babel) | BSD de 3 cláusulas |
| [Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU |
| [pycountry](https://github.com/pycountry/pycountry) | LGPL 2.1 |
| [geonamescache](https://github.com/yaph/geonamescache) | MIT. Sus ciudades son de [GeoNames](https://www.geonames.org/export/), CC BY 4.0 |
| [tzdata](https://github.com/python/tzdata) | Apache 2.0 |
| [OpenCV](https://github.com/opencv/opencv-python), opcional | Apache 2.0 |
| [MLX](https://github.com/ml-explore/mlx), [mlx-vlm](https://github.com/Blaizzy/mlx-vlm), [llguidance](https://github.com/guidance-ai/llguidance), opcionales | MIT |
| [Transformers](https://github.com/huggingface/transformers), opcional | Apache 2.0 |
