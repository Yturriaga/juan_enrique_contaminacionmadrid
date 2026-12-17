# Memoria del proyecto: predicción del NO₂ en Madrid (CRISP-DM)

Proyecto final de Big Data I · Grado en Datos y Analítica de Negocio · Curso 2026/2027

---

## 1. Comprensión del negocio

**Contexto.** El Ayuntamiento de Madrid mantiene una red de estaciones que mide la calidad del
aire. El dióxido de nitrógeno (NO₂) procede sobre todo del tráfico y es uno de los
contaminantes más vigilados: afecta a la salud respiratoria y está sujeto a límites
regulados. Medir lo que ya ha pasado no basta para decidir con antelación: se actúa mejor si se
sabe qué va a pasar.

**Qué ofrece este proyecto.** Un modelo que predice el **NO₂ medio de un día** en una estación a
partir de la estación, la fecha y la meteorología (temperatura, viento, humedad y lluvia), y una
**API** que sirve esa predicción y las estadísticas históricas.

**Quién se beneficia y cómo.**

| Cliente | Uso de la información |
|---|---|
| Ayuntamiento (Sostenibilidad y Control Ambiental) | Anticipar jornadas de contaminación alta y valorar medidas preventivas; priorizar estaciones y épocas críticas |
| Ciudadanía y aplicaciones | Avisos y recomendaciones (deporte al aire libre, ventilación) |
| Colegios, residencias, hospitales | Planificar actividades al aire libre para proteger a colectivos sensibles |
| Planificación urbana e investigación | Entender qué factores pesan más (viento, estación del año, tipo de zona) y evaluar medidas |

**Beneficios que se pueden defender:** menos exposición de la población vulnerable, menor riesgo de
incumplimiento normativo, actuar solo cuando hace falta y transparencia con datos abiertos.

**Objetivo de minería de datos.** Regresión: predecir `no2_media` (µg/m³) con un error medio
claramente inferior a la línea base de "repetir la media histórica de cada estación".

**Referencias de nivel usadas en la API (orientativas).** Guía de la OMS 2021 (25 µg/m³ de
media en 24 h) y valor límite anual de la UE (40 µg/m³, que se aplica a la media anual y no a un
día suelto). Por eso `nivel` es *bajo* (< 25), *moderado* (25–40) o *alto* (> 40) y se presenta
solo como orientación.

> **Alcance.** El modelo complementa a la red oficial de medición, no la sustituye.

---

## 2. Comprensión de los datos

### 2.1 Fuentes (todas públicas, del Portal de Datos Abiertos del Ayuntamiento de Madrid)

| Fichero | Contenido | Enlace |
|---|---|---|
| `calidad_aire_horario_madrid.csv` | Mediciones horarias de contaminantes por estación (de ahí sale el NO₂). Licencia CC BY 4.0 | [Calidad del aire. Datos horarios desde 2001](https://datos.madrid.es/dataset/201200-0-calidad-aire-horario) |
| `meteorologicos_diarios_madrid.csv` | Meteorología diaria por estación meteorológica | [Datos meteorológicos. Datos diarios desde 2019](https://datos.madrid.es/dataset/300351-0-meteorologicos-diarios) |
| `estaciones_control_aire_madrid.csv` | Catálogo de estaciones: tipo, altitud, coordenadas | [Calidad del aire. Estaciones de control](https://datos.gob.es/es/catalogo/l01280796-calidad-del-aire-estaciones-de-control1) |

Los tres comparten el **código de estación** (`ESTACION` en los datos, `CODIGO_CORTO` en el
catálogo), que es la clave de unión; la fecha completa la clave.

### 2.2 Estructura de los ficheros originales

* **Calidad del aire horaria:** una fila por estación, contaminante (`MAGNITUD`) y día, con 24
  columnas de valor `H01..H24` y 24 de validez `V01..V24` (`V` = validado, `N` = no válido).
  El NO₂ es la magnitud 8. Años 2025 y 2026.
* **Meteorología diaria:** una fila por estación, magnitud y mes, con 31 pares `D01..D31` /
  `V01..V31`. Magnitudes: 81 velocidad del viento, 82 dirección, 83 temperatura, 86 humedad
  relativa, 87 presión, 88 radiación solar, 89 precipitación.
* **Catálogo:** 24 estaciones, 3 tipos (urbana de tráfico, urbana de fondo y suburbana).

### 2.3 Catálogo de datos del dataset de trabajo (`data/processed/dataset_no2_madrid.csv`)

15.239 filas (un día en una estación) · 23 estaciones · del 01-01-2025 al 31-10-2026 ·
8 características + variable objetivo + fecha.

| Columna | Tipo | Unidad / valores | Descripción | Mín · media · máx |
|---|---|---|---|---|
| `fecha` | fecha | AAAA-MM-DD | Día de la medición (identificador, no se usa para predecir) | 2025-01-01 · 2026-10-31 |
| `estacion` | **categórica** | 23 nombres | Estación de calidad del aire | — |
| `tipo_estacion` | **categórica** | Urbana tráfico · Urbana fondo · Suburbana | Tipo de zona que mide la estación | — |
| `dia_semana` | **categórica** | lunes … domingo | Día de la semana (derivada de la fecha) | — |
| `mes` | numérica | 1 – 12 | Mes del año (derivada de la fecha) | 1 · 6,1 · 12 |
| `temperatura` | numérica | °C | Temperatura media del día | -0,5 · 17,9 · 33,5 |
| `velocidad_viento` | numérica | m/s | Velocidad media del viento | 0,1 · 0,8 · 4,2 |
| `humedad_relativa` | numérica | % | Humedad relativa media | 15 · 54,8 · 99 |
| `precipitacion` | numérica | mm | Lluvia acumulada en el día | 0 · 0,9 · 49,6 |
| **`no2_media`** | **objetivo** | µg/m³ | Media diaria de NO₂ | 0,05 · 21,3 · 86,5 |

### 2.4 Qué muestran los datos

* **Tipo de zona.** El NO₂ medio es 22,9 µg/m³ en estaciones de tráfico, 22,1 en las de fondo
  urbano y 13,8 en las suburbanas (`figuras/no2_por_tipo.png`).
* **Estacionalidad.** Invierno (dic–feb) 28,8 µg/m³ frente a verano (jun–ago) 15,7
  (`figuras/no2_por_mes.png`).
* **Viento.** Es la variable meteorológica que más se relaciona con el NO₂: correlación de
  -0,54 (con más viento, los contaminantes se dispersan; `figuras/no2_vs_viento.png`).
  La temperatura tiene -0,25, la humedad 0,12 y la precipitación casi 0 (-0,01).
* **Día de la semana.** Entre semana el NO₂ medio es 22,9 y los domingos 16,6, coherente con el
  peso del tráfico.
* **Frecuencia de valores altos.** El 31,3 % de los días-estación superan 25 µg/m³ de media y el
  9,3 % superan 40.

![NO2 por mes](figuras/no2_por_mes.png)
![NO2 vs viento](figuras/no2_vs_viento.png)

---

## 3. Preparación de los datos

Script reproducible: `src/preparar_dataset.py`. Pasos y su efecto:

1. **Selección del NO₂** (magnitud 8) del fichero de calidad del aire: 15.380 combinaciones
   estación-día.
2. **Descarte de datos no validados.** Solo se usan horas con marca `V`.
3. **Del formato ancho al largo y agregación diaria.** Las 24 horas se promedian en un valor
   diario. Un día se acepta solo con **al menos 18 de 24 horas válidas** (75 %): se descartan
   141 estación-día (0,9 %), quedando 15.239.
4. **Meteorología a formato largo.** Las 31 columnas por día se pasan a filas, se convierten las
   comas decimales, se descartan datos no válidos y fechas imposibles (p. ej. 31 de abril).
5. **Unión por estación y fecha.** No todas las estaciones de aire tienen sensores
   meteorológicos propios, y cada una mide cosas distintas (el viento solo lo miden 4 de las 13
   estaciones que comparten código). Regla: cada día se usa la estación propia si tiene dato
   válido y, si no, **la estación más cercana que sí lo mide** (distancia haversine con las
   coordenadas del catálogo). El porcentaje de filas con dato de su propia estación es: viento
   17,3 %, temperatura 56,3 %, humedad 47,4 % y precipitación 21,7 %.
6. **Variables derivadas:** `dia_semana` y `mes` a partir de la fecha, y `tipo_estacion` del
   catálogo.
7. **Comprobaciones finales:** sin valores nulos, sin duplicados (fecha, estación) y rangos físicos
   razonables. Están automatizadas en `tests/test_dataset.py`.

Se descartó trabajar con la meteorología horaria de la Comunidad de Madrid porque sus estaciones
no coinciden con las de la capital (ninguna del municipio 079), por lo que no podía unirse con
el NO₂ de la ciudad.

---

## 4. Modelado

Script: `src/entrenar_modelo.py`. Se comparan cuatro enfoques:

| Modelo | Descripción |
|---|---|
| Línea base | Predice la media histórica de cada estación. Es lo mínimo que debe superar un modelo |
| Ridge | Regresión lineal regularizada |
| Random Forest | 200 árboles |
| Gradient Boosting | `HistGradientBoostingRegressor`, 400 iteraciones, tasa 0,05 |

Las variables categóricas se codifican *one-hot* y las numéricas se escalan en el modelo lineal.

**Validación.** Partición **temporal**: se entrena con datos hasta el 30-06-2026 (12.434 filas) y
se evalúa con julio–octubre de 2026 (2.805 filas), que el modelo no ha visto, para simular el uso
real de predecir el futuro. Se reporta también la validación cruzada de 5 particiones.

> **Por qué temporal y no aleatoria.** Los días consecutivos se parecen mucho entre sí. Con una
> partición aleatoria, el modelo "ve" el día anterior y el siguiente de cada día de prueba y los
> resultados salen inflados (R² de 0,85–0,87 en validación cruzada, frente a 0,68 en el test
> temporal). La cifra honesta es la temporal.

---

## 5. Evaluación

Resultados en el periodo de prueba (jul–oct 2026):

| Modelo | MAE (µg/m³) | RMSE (µg/m³) | R² | R² validación cruzada |
|---|---|---|---|---|
| Línea base (media por estación) | 8,79 | 11,27 | 0,17 | — |
| Ridge | 6,95 | 9,27 | 0,44 | 0,54 |
| Random Forest | 5,62 | 7,43 | 0,64 | 0,85 |
| **Gradient Boosting (elegido)** | **5,32** | **7,05** | **0,68** | 0,87 |

El modelo elegido **reduce el error medio casi un 40 % respecto a la línea base** (de 8,8 a 5,3 µg/m³
sobre una media de 21,3). Se desplegó reentrenado con todos los datos disponibles.

**Importancia de las variables** (aumento del error al desordenar cada una): velocidad del viento
(3,2 µg/m³), mes (2,7), estación (1,8), humedad (0,8), día de la semana (0,7), temperatura (0,6),
tipo de estación (0,4) y precipitación (0,03, prácticamente nula).

![Real vs predicho](figuras/real_vs_predicho.png)
![Importancia](figuras/importancia_variables.png)

**Cumplimiento del objetivo de negocio.** La información deseada se obtiene: la API devuelve una
predicción de NO₂ y un nivel orientativo para cualquier estación y condiciones meteorológicas, con
un error medio de 5,3 µg/m³, notablemente mejor que la línea base.

### Limitaciones (importantes para usar el modelo con criterio)

1. **Subestima los picos.** En la gráfica real/predicho se ve que los días con NO₂ muy alto
   (> 50 µg/m³) se predicen por debajo. El modelo capta bien el nivel típico y la tendencia, pero
   no es fiable para afirmar que un día concreto superará un umbral alto.
2. **Cambio entre años.** En jul–oct de 2026 hubo más NO₂ (21,3) que en los mismos meses de 2025
   (18,6), y el modelo solo conoce un año completo. Con más años el modelo mejoraría.
3. **Meteorología prestada.** Solo el 17 % de las filas tiene el viento medido en su propia
   estación. En el resto se usa el de la estación cercana, lo que añade ruido.
4. **Granularidad diaria.** No se predice la hora del pico, porque la meteorología pública
   disponible para la capital es diaria.
5. **Correlación, no causalidad.** El modelo aprende patrones, no causas.
6. **Fuera de la red de estaciones.** La estación 55 (Urb. Embajada) está en el catálogo pero no
   tiene datos de NO₂ en el fichero, por lo que no se puede predecir para ella.

---

## 6. Despliegue

API REST con **FastAPI** (`app/main.py`), base de datos **SQLite**, interfaz web y consumo de
una API externa. Documentación interactiva automática en `/docs`.

### 6.1 Endpoints

**Consulta (GET)**

| Endpoint | Parámetros | Devuelve |
|---|---|---|
| `/salud` | — | Estado de API, modelo y base de datos |
| `/estaciones` | `tipo` | Catálogo de estaciones |
| `/estaciones/{estacion}` | código o nombre | Ficha y resumen histórico (media, máximo, días > 40) |
| `/estadisticas/ranking` | `tipo`, `mes`, `orden`, `limite` | Estaciones ordenadas por NO₂ medio |
| `/estadisticas/mensual` | `estacion` | Evolución mensual del NO₂ |
| `/estadisticas/dia-semana` | `estacion` | NO₂ medio por día de la semana |
| `/prediccion` | `estacion`, `fecha`, `temperatura`, `velocidad_viento`, `humedad_relativa`, `precipitacion` | NO₂ previsto y nivel |
| `/prediccion/prevision` | `estacion`, `fecha` | Lo mismo, con la meteorología de **Open-Meteo** |
| `/modelo/metricas` | — | Métricas y comparación de modelos |

**CRUD sobre `/mediciones`** (persistencia en SQLite): `GET /mediciones` (filtros
`estacion`, `desde`, `hasta` y paginación), `GET /mediciones/{id}`, `POST`, `PUT /{id}` y
`DELETE /{id}`. Solo puede haber una medición por estación y fecha (si no, `409`).

Los errores se devuelven con su código HTTP: `404` (estación o medición inexistente), `422`
(parámetro inválido o fuera de rango), `400` (fecha fuera de rango) y `503` (API externa caída).

### 6.2 Funcionalidades adicionales cubiertas

* **Modelo de IA entrenado y validado** (sección 4 y 5).
* **API externa:** Open-Meteo para obtener la meteorología prevista de la ubicación de la estación.
* **CRUD completo** y **persistencia** en SQLite (`data/no2_madrid.db`, creada al arrancar a
  partir del dataset).
* **Interfaz de usuario** en `/`: predicción, ranking y gestión de mediciones.

### 6.3 Pruebas

`pytest` ejecuta 22 pruebas: requisitos del dataset, todos los endpoints, los casos de error, el
flujo CRUD completo y el consumo de la API externa (con una respuesta simulada y con un fallo
de red).

> **Nota sobre Open-Meteo.** Su viento es una media a 10 m sobre una malla, mientras que el de
> las estaciones municipales se mide a pie de calle, así que las predicciones de
> `/prediccion/prevision` son orientativas (la respuesta lo indica). Las pruebas automáticas
> simulan el servicio; conviene probar el endpoint una vez con conexión a internet.

---

## 7. Ciclo de vida

No aplica, según el enunciado.

## 8. Posibles mejoras

* Añadir más años de datos (la meteorología está disponible desde 2019) para captar la variación
  entre años.
* Incorporar tráfico y calendario de festivos como variables.
* Calibrar el viento de Open-Meteo frente al de las estaciones con el histórico de su API.
* Entrenar un modelo específico para anticipar episodios altos (clasificación).
