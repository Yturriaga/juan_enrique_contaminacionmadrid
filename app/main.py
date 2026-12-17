"""
API de predicción y consulta de NO₂ en Madrid (fase 8 de CRISP-DM: despliegue).

Arranque:   uvicorn app.main:app --reload
Documentación interactiva (Swagger): http://127.0.0.1:8000/docs
Interfaz web:                        http://127.0.0.1:8000/
"""
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config, db
from .externa import ErrorExterno, prevision_diaria
from .modelo import DIAS, REFERENCIA, nivel, servicio
from .schemas import MedicionIn, MedicionOut, Prediccion

DESCRIPCION = """
Predice el **NO₂ medio diario (µg/m³)** de las estaciones de calidad del aire del
Ayuntamiento de Madrid a partir de la estación, la fecha y la meteorología.

* **Consulta** (GET): estaciones, estadísticas, ranking, predicción y métricas del modelo.
* **Enriquecimiento externo**: `/prediccion/prevision` usa la API gratuita Open-Meteo.
* **CRUD** sobre las mediciones guardadas en SQLite: `/mediciones`.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    servicio.cargar()
    db.iniciar(servicio.estaciones)
    yield


app = FastAPI(title="NO₂ Madrid API", description=DESCRIPCION, version="1.0.0",
              lifespan=lifespan)
app.mount("/static", StaticFiles(directory=config.ESTATICOS), name="static")


# ---------------------------------------------------------------- utilidades
def _estacion(valor: str, con_datos: bool = False):
    est = servicio.resolver(valor)
    if est is None:
        raise HTTPException(404, f"Estación '{valor}' no encontrada. Consulta /estaciones.")
    if con_datos and int(est["codigo"]) not in servicio.con_datos:
        raise HTTPException(404, f"La estación '{est['nombre']}' existe pero no tiene datos "
                                 "de entrenamiento. Consulta /estaciones (tiene_datos).")
    return est


def _donde(condiciones: list, params: list) -> str:
    return (" WHERE " + " AND ".join(condiciones)) if condiciones else ""


def _prediccion(est, fecha: date, temperatura, viento, humedad, lluvia) -> Prediccion:
    no2 = round(servicio.predecir(est, fecha, temperatura, viento, humedad, lluvia), 1)
    return Prediccion(
        estacion=est["nombre"], codigo=int(est["codigo"]), tipo_estacion=est["tipo_estacion"],
        fecha=fecha, dia_semana=DIAS[fecha.weekday()],
        entrada={"temperatura": temperatura, "velocidad_viento": viento,
                 "humedad_relativa": humedad, "precipitacion": lluvia},
        no2_predicho=no2, nivel=nivel(no2), referencia=REFERENCIA)


# ---------------------------------------------------------------- web y estado
@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(config.ESTATICOS / "index.html")


@app.get("/salud", tags=["Estado"])
def salud():
    """Comprueba que la API, el modelo y la base de datos funcionan."""
    conn = db.conexion()
    try:
        n = conn.execute("SELECT COUNT(*) FROM mediciones").fetchone()[0]
    finally:
        conn.close()
    return {"estado": "ok", "modelo": servicio.modelo["nombre"], "mediciones_en_bd": n,
            "estaciones_con_datos": len(servicio.con_datos)}


# ---------------------------------------------------------------- estaciones
@app.get("/estaciones", tags=["Estaciones"])
def listar_estaciones(tipo: Optional[Literal["Urbana tráfico", "Urbana fondo", "Suburbana"]]
                      = Query(None, description="Filtra por tipo de estación")):
    """Catálogo de estaciones de control de calidad del aire de Madrid."""
    e = servicio.estaciones
    if tipo:
        e = e[e["tipo_estacion"] == tipo]
    out = e.to_dict(orient="records")
    for r in out:
        r["tiene_datos"] = int(r["codigo"]) in servicio.con_datos
    return out


@app.get("/estaciones/{estacion}", tags=["Estaciones"])
def detalle_estacion(estacion: str):
    """Ficha de una estación (por código o nombre) con su resumen histórico de NO₂."""
    est = _estacion(estacion)
    conn = db.conexion()
    try:
        r = conn.execute(
            "SELECT COUNT(*) n, AVG(no2_media) media, MAX(no2_media) maximo, "
            "MIN(no2_media) minimo, SUM(no2_media > 40) altos, MIN(fecha) desde, "
            "MAX(fecha) hasta FROM mediciones WHERE estacion_codigo = ?",
            (int(est["codigo"]),)).fetchone()
        dia_max = conn.execute(
            "SELECT fecha FROM mediciones WHERE estacion_codigo = ? "
            "ORDER BY no2_media DESC LIMIT 1", (int(est["codigo"]),)).fetchone()
    finally:
        conn.close()
    ficha = {k: (v.item() if hasattr(v, "item") else v) for k, v in est.to_dict().items()}
    resumen = None
    if r["n"]:
        resumen = {"dias_con_datos": r["n"], "no2_medio": round(r["media"], 1),
                   "no2_maximo": round(r["maximo"], 1), "no2_minimo": round(r["minimo"], 1),
                   "fecha_del_maximo": dia_max["fecha"],
                   "dias_con_media_superior_40": int(r["altos"]),
                   "porcentaje_dias_superior_40": round(100 * r["altos"] / r["n"], 1),
                   "desde": r["desde"], "hasta": r["hasta"]}
    return {"estacion": ficha, "resumen": resumen}


# ---------------------------------------------------------------- estadísticas
@app.get("/estadisticas/ranking", tags=["Estadísticas"])
def ranking(tipo: Optional[Literal["Urbana tráfico", "Urbana fondo", "Suburbana"]] = None,
            mes: Optional[int] = Query(None, ge=1, le=12, description="Solo ese mes del año"),
            orden: Literal["desc", "asc"] = Query("desc", description="desc = más contaminadas"),
            limite: int = Query(10, ge=1, le=30)):
    """Ranking de estaciones por NO₂ medio histórico."""
    cond, par = [], []
    if tipo:
        cond.append("tipo_estacion = ?"); par.append(tipo)
    if mes:
        cond.append("mes = ?"); par.append(mes)
    conn = db.conexion()
    try:
        filas = conn.execute(
            "SELECT estacion_codigo codigo, estacion, tipo_estacion, AVG(no2_media) no2_medio, "
            f"COUNT(*) dias FROM mediciones{_donde(cond, par)} GROUP BY estacion_codigo "
            f"ORDER BY no2_medio {orden.upper()} LIMIT ?", par + [limite]).fetchall()
    finally:
        conn.close()
    return [{"posicion": i + 1, "codigo": f["codigo"], "estacion": f["estacion"],
             "tipo_estacion": f["tipo_estacion"], "no2_medio": round(f["no2_medio"], 1),
             "dias": f["dias"]} for i, f in enumerate(filas)]


@app.get("/estadisticas/mensual", tags=["Estadísticas"])
def evolucion_mensual(estacion: Optional[str] = Query(
        None, description="Código o nombre; si se omite, media de todas las estaciones")):
    """Evolución del NO₂ medio mes a mes."""
    cond, par = [], []
    if estacion:
        cond.append("estacion_codigo = ?"); par.append(int(_estacion(estacion)["codigo"]))
    conn = db.conexion()
    try:
        filas = conn.execute(
            f"SELECT substr(fecha,1,7) anio_mes, AVG(no2_media) no2_medio, COUNT(*) dias "
            f"FROM mediciones{_donde(cond, par)} GROUP BY substr(fecha,1,7) "
            "ORDER BY anio_mes", par).fetchall()
    finally:
        conn.close()
    return [{"mes": f["anio_mes"], "no2_medio": round(f["no2_medio"], 1), "dias": f["dias"]}
            for f in filas]


@app.get("/estadisticas/dia-semana", tags=["Estadísticas"])
def por_dia_semana(estacion: Optional[str] = None):
    """NO₂ medio según el día de la semana (el tráfico laboral se nota en las estaciones de tráfico)."""
    cond, par = [], []
    if estacion:
        cond.append("estacion_codigo = ?"); par.append(int(_estacion(estacion)["codigo"]))
    conn = db.conexion()
    try:
        filas = conn.execute(
            f"SELECT dia_semana, AVG(no2_media) no2_medio FROM mediciones"
            f"{_donde(cond, par)} GROUP BY dia_semana", par).fetchall()
    finally:
        conn.close()
    datos = {f["dia_semana"]: round(f["no2_medio"], 1) for f in filas}
    return [{"dia_semana": d, "no2_medio": datos[d]} for d in DIAS if d in datos]


# ---------------------------------------------------------------- modelo y predicción
@app.get("/modelo/metricas", tags=["Modelo"])
def metricas_modelo():
    """Resultados de la evaluación del modelo (partición temporal) e importancia de variables."""
    return servicio.metricas()


@app.get("/prediccion", response_model=Prediccion, tags=["Predicción"])
def predecir(estacion: str = Query(..., description="Código (4) o nombre (Plaza de España)"),
             fecha: date = Query(..., description="AAAA-MM-DD; de ella salen el mes y el día de la semana"),
             temperatura: float = Query(..., ge=-30, le=50, description="°C, media del día"),
             velocidad_viento: float = Query(..., ge=0, le=40, description="m/s, media del día"),
             humedad_relativa: float = Query(..., ge=0, le=100, description="%, media del día"),
             precipitacion: float = Query(0.0, ge=0, le=500, description="mm en el día")):
    """Predice el NO₂ medio del día para una estación y unas condiciones meteorológicas."""
    est = _estacion(estacion, con_datos=True)
    return _prediccion(est, fecha, temperatura, velocidad_viento, humedad_relativa, precipitacion)


@app.get("/prediccion/prevision", tags=["Predicción"])
def prediccion_con_prevision(
        estacion: str = Query(..., description="Código o nombre"),
        fecha: Optional[date] = Query(None, description="Por defecto, mañana. Entre hace 7 y dentro de 15 días")):
    """Consulta la previsión meteorológica en **Open-Meteo** (API externa) para la ubicación de
    la estación y predice el NO₂ con ella.

    Aviso: el viento de Open-Meteo es una media a 10 m sobre una malla, y el de las estaciones
    municipales se mide a pie de calle; las magnitudes no son idénticas, así que tómalo como
    una estimación orientativa."""
    est = _estacion(estacion, con_datos=True)
    hoy = date.today()
    fecha = fecha or hoy + timedelta(days=1)
    if not (hoy - timedelta(days=7) <= fecha <= hoy + timedelta(days=15)):
        raise HTTPException(400, "La fecha debe estar entre hace 7 días y dentro de 15 días.")
    try:
        met = prevision_diaria(float(est["latitud"]), float(est["longitud"]), fecha)
    except ErrorExterno as e:
        raise HTTPException(503, f"{e}. Puedes usar /prediccion indicando tú la meteorología.")
    p = _prediccion(est, fecha, met["temperatura"], met["velocidad_viento"],
                    met["humedad_relativa"], met["precipitacion"])
    return {**p.model_dump(), "fuente_meteorologia": "Open-Meteo (api.open-meteo.com)",
            "aviso": "Viento a 10 m en malla, no a pie de calle: estimación orientativa."}


# ---------------------------------------------------------------- CRUD de mediciones
def _a_medicion(fila: sqlite3.Row) -> dict:
    return dict(fila)


def _valores(m: MedicionIn):
    est = _estacion(m.estacion)
    return (m.fecha.isoformat(), int(est["codigo"]), est["nombre"], est["tipo_estacion"],
            DIAS[m.fecha.weekday()], m.fecha.month, m.temperatura, m.velocidad_viento,
            m.humedad_relativa, m.precipitacion, m.no2_media)


@app.get("/mediciones", tags=["Mediciones (CRUD)"])
def listar_mediciones(estacion: Optional[str] = None, desde: Optional[date] = None,
                      hasta: Optional[date] = None,
                      limite: int = Query(50, ge=1, le=500),
                      desplazamiento: int = Query(0, ge=0)):
    """Lista mediciones (más recientes primero) con filtros y paginación."""
    if desde and hasta and desde > hasta:
        raise HTTPException(400, "'desde' no puede ser posterior a 'hasta'.")
    cond, par = [], []
    if estacion:
        cond.append("estacion_codigo = ?"); par.append(int(_estacion(estacion)["codigo"]))
    if desde:
        cond.append("fecha >= ?"); par.append(desde.isoformat())
    if hasta:
        cond.append("fecha <= ?"); par.append(hasta.isoformat())
    conn = db.conexion()
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM mediciones{_donde(cond, par)}",
                             par).fetchone()[0]
        filas = conn.execute(
            f"SELECT * FROM mediciones{_donde(cond, par)} ORDER BY fecha DESC, id DESC "
            "LIMIT ? OFFSET ?", par + [limite, desplazamiento]).fetchall()
    finally:
        conn.close()
    return {"total": total, "limite": limite, "desplazamiento": desplazamiento,
            "resultados": [_a_medicion(f) for f in filas]}


@app.get("/mediciones/{id}", response_model=MedicionOut, tags=["Mediciones (CRUD)"])
def obtener_medicion(id: int):
    conn = db.conexion()
    try:
        f = conn.execute("SELECT * FROM mediciones WHERE id = ?", (id,)).fetchone()
    finally:
        conn.close()
    if f is None:
        raise HTTPException(404, f"No existe la medición {id}.")
    return _a_medicion(f)


@app.post("/mediciones", response_model=MedicionOut, status_code=201,
          tags=["Mediciones (CRUD)"])
def crear_medicion(m: MedicionIn):
    """Añade una medición diaria. Solo puede haber una por estación y fecha."""
    valores = _valores(m)
    conn = db.conexion()
    try:
        try:
            cur = conn.execute(
                f"INSERT INTO mediciones ({','.join(db.COLUMNAS)}) "
                f"VALUES ({','.join('?' * len(db.COLUMNAS))})", valores)
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Ya existe una medición de esa estación en esa fecha.")
        f = conn.execute("SELECT * FROM mediciones WHERE id = ?", (cur.lastrowid,)).fetchone()
    finally:
        conn.close()
    return _a_medicion(f)


@app.put("/mediciones/{id}", response_model=MedicionOut, tags=["Mediciones (CRUD)"])
def reemplazar_medicion(id: int, m: MedicionIn):
    """Reemplaza todos los datos de una medición existente."""
    valores = _valores(m)
    conn = db.conexion()
    try:
        if conn.execute("SELECT 1 FROM mediciones WHERE id = ?", (id,)).fetchone() is None:
            raise HTTPException(404, f"No existe la medición {id}.")
        try:
            conn.execute(f"UPDATE mediciones SET {','.join(c + '=?' for c in db.COLUMNAS)} "
                         "WHERE id = ?", valores + (id,))
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Ya existe otra medición de esa estación en esa fecha.")
        f = conn.execute("SELECT * FROM mediciones WHERE id = ?", (id,)).fetchone()
    finally:
        conn.close()
    return _a_medicion(f)


@app.delete("/mediciones/{id}", status_code=204, tags=["Mediciones (CRUD)"])
def borrar_medicion(id: int):
    conn = db.conexion()
    try:
        cur = conn.execute("DELETE FROM mediciones WHERE id = ?", (id,))
        conn.commit()
    finally:
        conn.close()
    if cur.rowcount == 0:
        raise HTTPException(404, f"No existe la medición {id}.")
    return Response(status_code=204)
