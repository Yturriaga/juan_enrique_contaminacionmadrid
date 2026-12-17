#!/usr/bin/env python3
"""
Fase 3 de CRISP-DM: preparación de los datos.

Une tres ficheros abiertos del Ayuntamiento de Madrid por código de estación y fecha:
  1. Calidad del aire horaria            (NO2 = magnitud 8)
  2. Meteorología diaria                 (81 viento, 83 temperatura, 86 humedad, 89 precipitación)
  3. Catálogo de estaciones de control   (tipo de estación y coordenadas)

Genera en data/processed/:
  - dataset_no2_madrid.csv      dataset de modelado (una fila = un día en una estación)
  - estaciones.csv              catálogo limpio de estaciones
  - informe_preparacion.json    recuentos de la limpieza (para la memoria)

Uso (desde la raíz del proyecto):
  python src/preparar_dataset.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
RAW = RAIZ / "data" / "raw"
PROC = RAIZ / "data" / "processed"

MIN_HORAS_VALIDAS = 18  # un día solo cuenta si tiene >= 18 de 24 horas válidas (75 %)
MAGNITUD_NO2 = 8
MAG_METEO = {81: "velocidad_viento", 83: "temperatura", 86: "humedad_relativa",
             89: "precipitacion"}
DIAS = {0: "lunes", 1: "martes", 2: "miercoles", 3: "jueves",
        4: "viernes", 5: "sabado", 6: "domingo"}


def leer_aire(ruta):
    """NO2 horario en formato ancho -> media diaria por estación (solo horas validadas)."""
    a = pd.read_csv(ruta, sep=";", dtype=str, encoding="utf-8-sig")
    a.columns = [c.strip('"') for c in a.columns]
    a = a[a["MAGNITUD"].astype(int) == MAGNITUD_NO2].copy()
    horas = [f"H{h:02d}" for h in range(1, 25)]
    flags = [f"V{h:02d}" for h in range(1, 25)]
    vals = a[horas].apply(pd.to_numeric, errors="coerce")
    vals = vals.where(a[flags].eq("V").to_numpy())  # descarta datos no validados (N)
    out = pd.DataFrame({
        "fecha": pd.to_datetime(dict(year=a["ANO"].astype(int), month=a["MES"].astype(int),
                                     day=a["DIA"].astype(int)), errors="coerce"),
        "estacion": a["ESTACION"].astype(int),
        "horas_validas": vals.notna().sum(axis=1),
        "no2_media": vals.mean(axis=1),
    })
    n_origen = len(out)
    out = out.dropna(subset=["fecha"])
    out = out[out["horas_validas"] >= MIN_HORAS_VALIDAS]
    return out.drop(columns="horas_validas").reset_index(drop=True), n_origen


def leer_meteo(ruta):
    """Meteorología diaria en formato ancho (D01..D31 / V01..V31) -> formato largo."""
    m = pd.read_csv(ruta, sep=";", dtype=str, encoding="utf-8-sig")
    m["MAGNITUD"] = m["MAGNITUD"].astype(int)
    m = m[m["MAGNITUD"].isin(MAG_METEO)]
    filas = []
    for d in range(1, 32):
        sub = m[["ESTACION", "MAGNITUD", "ANO", "MES", f"D{d:02d}", f"V{d:02d}"]].copy()
        sub.columns = ["estacion", "magnitud", "ano", "mes", "valor", "flag"]
        sub["dia"] = d
        filas.append(sub)
    l = pd.concat(filas, ignore_index=True)
    l = l[l["flag"] == "V"]  # solo datos validados
    l["valor"] = pd.to_numeric(l["valor"].str.replace(",", "."), errors="coerce")
    l["fecha"] = pd.to_datetime(dict(year=l["ano"].astype(int), month=l["mes"].astype(int),
                                     day=l["dia"]), errors="coerce")
    l = l.dropna(subset=["fecha", "valor"])  # descarta fechas imposibles (p. ej. 31 de abril)
    l["variable"] = l["magnitud"].map(MAG_METEO)
    l["estacion"] = l["estacion"].astype(int)
    return l[["fecha", "estacion", "variable", "valor"]]


def haversine(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi, dl = p2 - p1, np.radians(lon2 - lon1)
    h = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(h))


def leer_estaciones(ruta):
    est = pd.read_csv(ruta, sep=";", dtype=str, encoding="utf-8-sig")
    est["codigo"] = est["CODIGO_CORTO"].astype(int)
    est["latitud"] = est["LATITUD"].astype(float)
    est["longitud"] = est["LONGITUD"].astype(float)
    est["altitud"] = est["ALTITUD"].astype(int)
    est = est.rename(columns={"ESTACION": "nombre", "NOM_TIPO": "tipo_estacion",
                              "DIRECCION": "direccion"})
    est["nombre"] = est["nombre"].str.strip()
    est["direccion"] = est["direccion"].str.strip()
    return est[["codigo", "nombre", "tipo_estacion", "altitud", "latitud", "longitud",
                "direccion"]]


def main(ruta_aire, ruta_meteo, ruta_est, dir_salida):
    dir_salida = Path(dir_salida)
    dir_salida.mkdir(parents=True, exist_ok=True)
    est = leer_estaciones(ruta_est)
    aire, n_origen = leer_aire(ruta_aire)
    meteo = leer_meteo(ruta_meteo)

    ancho = meteo.pivot_table(index=["fecha", "estacion"], columns="variable",
                              values="valor", aggfunc="mean").reset_index()
    con_coord = est.set_index("codigo")[["latitud", "longitud"]]
    # Solo las estaciones meteorológicas con coordenadas (mismo código que una del catálogo)
    # pueden usarse como "vecina más cercana".
    ancho = ancho[ancho["estacion"].isin(con_coord.index)]

    # Para cada estación de aire y variable: candidatas meteo ordenadas por cercanía
    # (la propia primero, distancia 0). Cada día se usa la primera con dato válido.
    vars_meteo = list(MAG_METEO.values())
    mide = ancho.groupby("estacion")[vars_meteo].agg(lambda s: s.notna().any())
    candidatas = {}
    for e in aire["estacion"].unique():
        if e not in con_coord.index:
            continue
        for var in vars_meteo:
            cands = mide.index[mide[var]]
            d = haversine(con_coord.loc[e, "latitud"], con_coord.loc[e, "longitud"],
                          con_coord.loc[cands, "latitud"].to_numpy(),
                          con_coord.loc[cands, "longitud"].to_numpy())
            candidatas[(e, var)] = [cands[i] for i in np.argsort(d, kind="stable")]

    base = aire.merge(est.rename(columns={"codigo": "estacion"}), on="estacion", how="inner")
    n_tras_horas = len(base)
    base["_orden"] = np.arange(len(base))
    for var in vars_meteo:
        base[var] = np.nan
        base[var + "_propia"] = False
        for rango in range(max(len(v) for k, v in candidatas.items() if k[1] == var)):
            falta = base[var].isna()
            if not falta.any():
                break
            mapa = {e: c[rango] for (e, v), c in candidatas.items() if v == var and len(c) > rango}
            tmp = base.loc[falta, ["_orden", "fecha", "estacion"]].copy()
            tmp["_est_meteo"] = tmp["estacion"].map(mapa)
            serie = ancho[["fecha", "estacion", var]].rename(
                columns={"estacion": "_est_meteo", var: "_v"})
            tmp = tmp.merge(serie, on=["fecha", "_est_meteo"], how="left").dropna(subset=["_v"])
            idx = base.index[base["_orden"].isin(tmp["_orden"])]
            base.loc[idx, var] = base.loc[idx, "_orden"].map(tmp.set_index("_orden")["_v"])
            usada = base.loc[idx, "estacion"].map(mapa)
            base.loc[idx, var + "_propia"] = (usada == base.loc[idx, "estacion"]).to_numpy()

    base["dia_semana"] = base["fecha"].dt.day_of_week.map(DIAS)
    base["mes"] = base["fecha"].dt.month
    base = base.dropna(subset=vars_meteo + ["no2_media"])

    final = base[["fecha", "nombre", "tipo_estacion", "dia_semana", "mes"] + vars_meteo
                 + ["no2_media"]].rename(columns={"nombre": "estacion"})
    final = final.sort_values(["fecha", "estacion"]).reset_index(drop=True)
    final["no2_media"] = final["no2_media"].round(2)
    final.to_csv(dir_salida / "dataset_no2_madrid.csv", index=False, sep=";", decimal=",")
    est.to_csv(dir_salida / "estaciones.csv", index=False, sep=";", decimal=",")

    informe = {
        "filas_dia_no2_origen": int(n_origen),
        "filas_tras_filtro_18h_y_catalogo": int(n_tras_horas),
        "filas_dataset_final": int(len(final)),
        "descartadas_menos_de_18h": int(n_origen - n_tras_horas),
        "descartadas_sin_meteo": int(n_tras_horas - len(final)),
        "estaciones": int(final["estacion"].nunique()),
        "fecha_min": str(final["fecha"].min().date()),
        "fecha_max": str(final["fecha"].max().date()),
        "nulos": int(final.isna().sum().sum()),
        "pct_filas_con_dato_de_estacion_propia": {
            v: round(float(base[v + "_propia"].mean() * 100), 1) for v in vars_meteo},
    }
    (dir_salida / "informe_preparacion.json").write_text(
        json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(informe, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) not in (1, 5):
        sys.exit(__doc__)
    if len(sys.argv) == 5:
        main(*sys.argv[1:])
    else:
        main(RAW / "calidad_aire_horario_madrid.csv",
             RAW / "meteorologicos_diarios_madrid.csv",
             RAW / "estaciones_control_aire_madrid.csv", PROC)
