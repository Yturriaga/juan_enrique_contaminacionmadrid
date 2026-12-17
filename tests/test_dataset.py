"""Comprueba que el dataset cumple los requisitos del enunciado y está limpio."""
from pathlib import Path

import pandas as pd

RUTA = Path(__file__).resolve().parents[1] / "data" / "processed" / "dataset_no2_madrid.csv"


def cargar():
    return pd.read_csv(RUTA, sep=";", decimal=",", parse_dates=["fecha"])


def test_mas_de_10000_registros():
    assert len(cargar()) > 10_000


def test_mas_de_7_caracteristicas_y_2_categoricas():
    d = cargar()
    caracteristicas = [c for c in d.columns if c not in ("fecha", "no2_media")]
    categoricas = [c for c in caracteristicas if d[c].dtype == object or str(d[c].dtype) == "str"]
    assert len(caracteristicas) > 7
    assert len(categoricas) >= 2


def test_sin_nulos_ni_duplicados():
    d = cargar()
    assert d.isna().sum().sum() == 0
    assert not d.duplicated(["fecha", "estacion"]).any()


def test_rangos_fisicamente_razonables():
    d = cargar()
    assert d["no2_media"].between(0, 300).all()
    assert d["humedad_relativa"].between(0, 100).all()
    assert (d["velocidad_viento"] >= 0).all() and (d["precipitacion"] >= 0).all()
    assert d["temperatura"].between(-30, 50).all()
