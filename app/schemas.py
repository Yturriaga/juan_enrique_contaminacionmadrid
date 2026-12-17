"""Modelos de entrada y salida de la API (validación con Pydantic)."""
from datetime import date

from pydantic import BaseModel, Field


class MedicionIn(BaseModel):
    """Datos para crear o reemplazar una medición diaria."""
    fecha: date = Field(examples=["2026-11-05"])
    estacion: str = Field(description="Código (p. ej. 4) o nombre (p. ej. 'Plaza de España')",
                          examples=["4"])
    temperatura: float = Field(ge=-30, le=50, description="°C, media diaria")
    velocidad_viento: float = Field(ge=0, le=40, description="m/s, media diaria")
    humedad_relativa: float = Field(ge=0, le=100, description="%, media diaria")
    precipitacion: float = Field(ge=0, le=500, description="mm acumulados en el día")
    no2_media: float = Field(ge=0, le=500, description="µg/m³, media diaria de NO₂")


class MedicionOut(BaseModel):
    id: int
    fecha: date
    estacion_codigo: int
    estacion: str
    tipo_estacion: str
    dia_semana: str
    mes: int
    temperatura: float
    velocidad_viento: float
    humedad_relativa: float
    precipitacion: float
    no2_media: float


class Prediccion(BaseModel):
    estacion: str
    codigo: int
    tipo_estacion: str
    fecha: date
    dia_semana: str
    entrada: dict
    no2_predicho: float = Field(description="µg/m³, media diaria prevista")
    nivel: str
    referencia: str
