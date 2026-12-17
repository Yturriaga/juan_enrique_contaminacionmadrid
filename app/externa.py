"""Consumo de una API externa: Open-Meteo (previsión meteorológica gratuita, sin clave)."""
from datetime import date
from statistics import mean

import httpx

from . import config


class ErrorExterno(Exception):
    """La API externa no está disponible o devolvió datos inesperados."""


def prevision_diaria(latitud: float, longitud: float, fecha: date) -> dict:
    """Devuelve la meteorología media del día en esas coordenadas, con las mismas variables
    y unidades que el dataset: temperatura (°C), viento (m/s), humedad (%) y lluvia (mm)."""
    params = {
        "latitude": latitud, "longitude": longitud,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation",
        "wind_speed_unit": "ms", "timezone": "Europe/Madrid",
        "start_date": fecha.isoformat(), "end_date": fecha.isoformat(),
    }
    try:
        r = httpx.get(config.OPEN_METEO_URL, params=params, timeout=config.TIMEOUT_EXTERNA)
        r.raise_for_status()
        horario = r.json()["hourly"]

        def serie(clave):
            return [v for v in horario[clave] if v is not None]

        temp, hum = serie("temperature_2m"), serie("relative_humidity_2m")
        viento, lluvia = serie("wind_speed_10m"), serie("precipitation")
        if not (temp and hum and viento and lluvia):
            raise ErrorExterno("Open-Meteo no devolvió datos completos para esa fecha")
        return {
            "temperatura": round(mean(temp), 1),
            "velocidad_viento": round(mean(viento), 2),
            "humedad_relativa": round(mean(hum), 0),
            "precipitacion": round(sum(lluvia), 1),
        }
    except ErrorExterno:
        raise
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
        raise ErrorExterno(f"No se pudo consultar Open-Meteo (error: {type(e).__name__})") from e
