"""Persistencia en SQLite: tabla `mediciones`, cargada la primera vez desde el dataset."""
import sqlite3

import pandas as pd

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS mediciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    estacion_codigo INTEGER NOT NULL,
    estacion TEXT NOT NULL,
    tipo_estacion TEXT NOT NULL,
    dia_semana TEXT NOT NULL,
    mes INTEGER NOT NULL,
    temperatura REAL NOT NULL,
    velocidad_viento REAL NOT NULL,
    humedad_relativa REAL NOT NULL,
    precipitacion REAL NOT NULL,
    no2_media REAL NOT NULL,
    UNIQUE (fecha, estacion_codigo)
);
CREATE INDEX IF NOT EXISTS ix_mediciones_estacion ON mediciones(estacion_codigo);
CREATE INDEX IF NOT EXISTS ix_mediciones_fecha ON mediciones(fecha);
"""

COLUMNAS = ["fecha", "estacion_codigo", "estacion", "tipo_estacion", "dia_semana", "mes",
            "temperatura", "velocidad_viento", "humedad_relativa", "precipitacion",
            "no2_media"]


def conexion() -> sqlite3.Connection:
    ruta = config.db_path()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(ruta)
    conn.row_factory = sqlite3.Row
    return conn


def iniciar(estaciones: pd.DataFrame) -> int:
    """Crea las tablas y, si está vacía, la rellena con el dataset. Devuelve nº de filas."""
    conn = conexion()
    try:
        conn.executescript(ESQUEMA)
        n = conn.execute("SELECT COUNT(*) FROM mediciones").fetchone()[0]
        if n == 0:
            d = pd.read_csv(config.DATASET, sep=";", decimal=",")
            codigos = dict(zip(estaciones["nombre"], estaciones["codigo"]))
            d["estacion_codigo"] = d["estacion"].map(codigos)
            d = d.dropna(subset=["estacion_codigo"])
            d["estacion_codigo"] = d["estacion_codigo"].astype(int)
            filas = d[COLUMNAS].itertuples(index=False, name=None)
            conn.executemany(
                f"INSERT INTO mediciones ({','.join(COLUMNAS)}) "
                f"VALUES ({','.join('?' * len(COLUMNAS))})", filas)
            conn.commit()
            n = conn.execute("SELECT COUNT(*) FROM mediciones").fetchone()[0]
        return n
    finally:
        conn.close()
