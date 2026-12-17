"""Carga del modelo entrenado, catálogo de estaciones y lógica de predicción."""
import importlib
import json
import sys
import unicodedata
import warnings
from datetime import date
from typing import Optional

import joblib
import pandas as pd
from sklearn.exceptions import InconsistentVersionWarning

from . import config

DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]

REFERENCIA = ("Orientativo: guía de la OMS 2021 (25 µg/m³ de media en 24 h) y valor límite "
              "anual de la UE (40 µg/m³). El valor límite anual no se aplica a un solo día.")


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in t if not unicodedata.combining(c)).lower().strip()


def nivel(no2: float) -> str:
    if no2 < 25:
        return "bajo"
    if no2 <= 40:
        return "moderado"
    return "alto"


class Servicio:
    """Mantiene en memoria el modelo y el catálogo de estaciones."""

    def __init__(self):
        self.modelo = None
        self.estaciones = None
        self.con_datos = set()

    def cargar(self):
        self.estaciones = pd.read_csv(config.ESTACIONES, sep=";", decimal=",")
        self.modelo = self._cargar_modelo()
        categorias = (self.modelo["modelo"].named_steps["prep"]
                      .named_transformers_["cat"].categories_[0])  # nombres de estación vistos
        self.con_datos = set(self.estaciones.loc[
            self.estaciones["nombre"].isin(categorias), "codigo"].astype(int))

    @staticmethod
    def _cargar_modelo():
        """Carga el modelo; si el fichero no existe o es de otra versión de scikit-learn,
        lo reentrena automáticamente (tarda unos 30 segundos)."""
        try:
            with warnings.catch_warnings():
                # Un aviso de versión distinta de scikit-learn se trata como error: mejor reentrenar
                warnings.simplefilter("error", InconsistentVersionWarning)
                return joblib.load(config.MODELO)
        except Exception as e:  # noqa: BLE001
            print(f"[aviso] No se pudo cargar {config.MODELO.name} ({type(e).__name__}); "
                  "se reentrena el modelo...")
            sys.path.insert(0, str(config.RAIZ / "src"))
            importlib.import_module("entrenar_modelo").main()
            return joblib.load(config.MODELO)

    # ---- estaciones ----------------------------------------------------------------
    def resolver(self, valor: str) -> Optional[pd.Series]:
        """Busca una estación por código (4) o por nombre (sin tildes, sin mayúsculas)."""
        v = str(valor).strip()
        if v.isdigit():
            r = self.estaciones[self.estaciones["codigo"] == int(v)]
            return r.iloc[0] if len(r) else None
        n = normalizar(v)
        nombres = self.estaciones["nombre"].map(normalizar)
        exacta = self.estaciones[nombres == n]
        if len(exacta):
            return exacta.iloc[0]
        parcial = self.estaciones[nombres.str.contains(n, regex=False)]
        return parcial.iloc[0] if len(parcial) == 1 else None

    def predecir(self, est: pd.Series, fecha: date, temperatura: float,
                 velocidad_viento: float, humedad_relativa: float,
                 precipitacion: float) -> float:
        fila = pd.DataFrame([{
            "estacion": est["nombre"], "tipo_estacion": est["tipo_estacion"],
            "dia_semana": DIAS[fecha.weekday()], "mes": fecha.month,
            "temperatura": temperatura, "velocidad_viento": velocidad_viento,
            "humedad_relativa": humedad_relativa, "precipitacion": precipitacion,
        }])[self.modelo["categoricas"] + self.modelo["numericas"]]
        return max(0.0, float(self.modelo["modelo"].predict(fila)[0]))

    def metricas(self) -> dict:
        return json.loads(config.METRICAS.read_text(encoding="utf-8"))


servicio = Servicio()
