# NO₂ Madrid: predicción de la contaminación por dióxido de nitrógeno

Proyecto final de **Big Data I** (Grado en Datos y Analítica de Negocio, ESIC University, curso
2026/2027), desarrollado con la metodología **CRISP-DM**.

Un modelo de IA predice el **NO₂ medio de un día** en las estaciones de calidad del aire de
Madrid a partir de la estación, la fecha y la meteorología, y una **API** (FastAPI) sirve las
predicciones y las estadísticas históricas.

| | |
|---|---|
| **Repositorio GitHub** | `https://github.com/<USUARIO>/<REPOSITORIO>` ← *sustituir por la dirección real* |
| **Equipo** | *Nombre 1, Nombre 2, Nombre 3* ← *sustituir* |

## Resultado en una frase

Con un error medio de **5,3 µg/m³** sobre datos que el modelo no había visto (la línea base de
"repetir la media de cada estación" tiene 8,8), la API devuelve la predicción y un nivel
orientativo para cualquier estación y condiciones meteorológicas. Limitaciones, en la
[memoria](docs/memoria_CRISP-DM.md#limitaciones-importantes-para-usar-el-modelo-con-criterio):
subestima los picos más altos.

## Cómo ejecutarlo

Requiere **Python 3.10 o superior**.

```bash
git clone https://github.com/<USUARIO>/<REPOSITORIO>.git
cd <REPOSITORIO>

python -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn app.main:app --reload
```

Abre en el navegador:

* **http://127.0.0.1:8000/** → interfaz web
* **http://127.0.0.1:8000/docs** → documentación interactiva de la API (se puede probar desde ahí)

El repositorio ya incluye el dataset, el modelo entrenado y todo lo necesario: no hay que descargar
nada. La base de datos SQLite se crea sola en el primer arranque.

> Si tu versión de scikit-learn no puede leer el modelo guardado, la API lo **reentrena
> automáticamente** al arrancar (unos 30 segundos) y sigue funcionando.

### Reproducir el trabajo desde los datos originales

```bash
python src/preparar_dataset.py    # une los 3 ficheros de data/raw → data/processed
python src/entrenar_modelo.py     # entrena, valida, guarda el modelo y las gráficas
python -m pytest                  # 22 pruebas automáticas
```

## Ejemplos de uso de la API

```bash
# Predecir el NO₂ de Plaza de España el 14-01-2026 con poco viento
curl "http://127.0.0.1:8000/prediccion?estacion=4&fecha=2026-01-14&temperatura=5&velocidad_viento=0.3&humedad_relativa=70&precipitacion=0"

# Las 5 estaciones más contaminadas en enero
curl "http://127.0.0.1:8000/estadisticas/ranking?mes=1&limite=5"

# Resumen histórico de una estación (acepta código o nombre)
curl "http://127.0.0.1:8000/estaciones/Plaza%20de%20Espa%C3%B1a"

# Predicción con la previsión meteorológica de Open-Meteo (necesita internet)
curl "http://127.0.0.1:8000/prediccion/prevision?estacion=4"

# CRUD: crear, consultar, modificar y borrar una medición
curl -X POST "http://127.0.0.1:8000/mediciones" -H "Content-Type: application/json" \
  -d '{"fecha":"2026-11-05","estacion":"4","temperatura":10,"velocidad_viento":0.5,"humedad_relativa":60,"precipitacion":0,"no2_media":42.5}'
curl "http://127.0.0.1:8000/mediciones?estacion=4&limite=3"
curl -X DELETE "http://127.0.0.1:8000/mediciones/15240"
```

La lista completa de endpoints, con sus parámetros, está en la
[memoria](docs/memoria_CRISP-DM.md#6-despliegue) y en `/docs`.

## Estructura del proyecto

```
├── README.md
├── requirements.txt
├── app/                     API FastAPI
│   ├── main.py              endpoints (GET + CRUD)
│   ├── modelo.py            carga del modelo y predicción
│   ├── db.py                persistencia SQLite
│   ├── externa.py           cliente de Open-Meteo
│   ├── schemas.py           validación de datos
│   └── static/index.html    interfaz web
├── src/
│   ├── preparar_dataset.py  fase de preparación de datos
│   └── entrenar_modelo.py   modelado y evaluación
├── data/
│   ├── raw/                 3 ficheros originales del Ayuntamiento de Madrid
│   └── processed/           dataset final, catálogo de estaciones, informe de limpieza
├── models/                  modelo entrenado y métricas
├── docs/                    memoria CRISP-DM y gráficas
├── tests/                   pruebas automáticas (pytest)
└── presentacion/            presentación en PowerPoint
```

## Fases de CRISP-DM

Todo el detalle está en [`docs/memoria_CRISP-DM.md`](docs/memoria_CRISP-DM.md):

1. **Comprensión del negocio**: la calidad del aire en Madrid y a quién sirve la predicción.
2. **Comprensión de los datos**: tres ficheros abiertos y catálogo de datos del dataset final.
3. **Preparación**: limpieza, unión por estación y fecha, y cómo se resuelven los huecos de
   meteorología.
4. **Modelado**: cuatro modelos comparados con validación temporal.
5. **Evaluación**: métricas, importancia de variables y limitaciones.
6. **Despliegue**: la API, su interfaz y sus pruebas.

## Requisitos del enunciado

| Requisito | Dónde |
|---|---|
| Dataset público, > 7 características, ≥ 2 categóricas, > 10.000 registros | 15.239 registros, 8 características (3 categóricas) · `data/processed/` |
| Comprensión del negocio, de los datos y preparación | `docs/memoria_CRISP-DM.md` · `src/preparar_dataset.py` |
| API con peticiones GET y parámetros | `app/main.py` |
| Entrenamiento y validación de un modelo de IA | `src/entrenar_modelo.py` · `models/metricas.json` |
| Enriquecimiento con una API externa | Open-Meteo · `app/externa.py` · `/prediccion/prevision` |
| API con todas las peticiones CRUD | `/mediciones` |
| Persistencia en base de datos | SQLite · `app/db.py` |
| Interfaz de usuario | `app/static/index.html` (en `/`) |
| Presentación en PowerPoint | `presentacion/` |

## Datos y licencias

Datos abiertos del Ayuntamiento de Madrid ([datos.madrid.es](https://datos.madrid.es)).
La calidad del aire horaria se publica con licencia CC BY 4.0. La previsión meteorológica
procede de [Open-Meteo](https://open-meteo.com) (uso no comercial, sin clave).
