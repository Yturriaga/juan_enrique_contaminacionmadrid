"""Rutas y configuración de la aplicación."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATASET = RAIZ / "data" / "processed" / "dataset_no2_madrid.csv"
ESTACIONES = RAIZ / "data" / "processed" / "estaciones.csv"
MODELO = RAIZ / "models" / "modelo_no2.joblib"
METRICAS = RAIZ / "models" / "metricas.json"
ESTATICOS = Path(__file__).resolve().parent / "static"

# API externa (se puede cambiar por variable de entorno, útil para pruebas)
OPEN_METEO_URL = os.environ.get("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast")
TIMEOUT_EXTERNA = 8.0  # segundos


def db_path() -> Path:
    """Ruta de la base de datos SQLite (se lee en cada llamada para poder cambiarla en tests)."""
    return Path(os.environ.get("NO2_DB_PATH", RAIZ / "data" / "no2_madrid.db"))
