#!/usr/bin/env python3
"""
Fases 6 y 7 de CRISP-DM: modelado y evaluación.

Compara varios modelos para predecir el NO2 medio diario (µg/m3) y guarda el mejor:
  - Línea base: media histórica por estación (lo mínimo que tiene que superar un modelo)
  - Regresión lineal (Ridge)
  - Random Forest
  - Gradient Boosting (HistGradientBoosting)

Validación: partición TEMPORAL. Se entrena con los datos hasta 2026-06-30 y se evalúa con
julio-octubre de 2026, que el modelo no ha visto (así se simula predecir el futuro).
Además se hace validación cruzada con 5 particiones sobre el conjunto de entrenamiento.

Salida:
  models/modelo_no2.joblib      modelo final (reentrenado con TODOS los datos)
  models/metricas.json          métricas, comparación e importancia de variables
  docs/figuras/*.png            gráficos para la memoria y la presentación

Uso (desde la raíz del proyecto):
  python src/entrenar_modelo.py
"""
import json
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

RAIZ = Path(__file__).resolve().parents[1]
FECHA_CORTE = "2026-06-30"
SEMILLA = 42

CATEGORICAS = ["estacion", "tipo_estacion", "dia_semana"]
NUMERICAS = ["mes", "temperatura", "velocidad_viento", "humedad_relativa", "precipitacion"]
OBJETIVO = "no2_media"


def cargar():
    d = pd.read_csv(RAIZ / "data" / "processed" / "dataset_no2_madrid.csv", sep=";",
                    decimal=",", parse_dates=["fecha"])
    return d


def preprocesado(escalar):
    num = StandardScaler() if escalar else "passthrough"
    return ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAS),
        ("num", num, NUMERICAS),
    ])


def modelos():
    return {
        "Ridge (regresión lineal)": Pipeline([
            ("prep", preprocesado(True)), ("m", Ridge(alpha=1.0))]),
        "Random Forest": Pipeline([
            ("prep", preprocesado(False)),
            ("m", RandomForestRegressor(n_estimators=200, min_samples_leaf=2,
                                        random_state=SEMILLA, n_jobs=-1))]),
        "Gradient Boosting": Pipeline([
            ("prep", preprocesado(False)),
            ("m", HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05,
                                                random_state=SEMILLA))]),
    }


def metricas(y, p):
    return {"MAE": round(float(mean_absolute_error(y, p)), 2),
            "RMSE": round(float(np.sqrt(mean_squared_error(y, p))), 2),
            "R2": round(float(r2_score(y, p)), 3)}


def main():
    d = cargar()
    X, y = d[CATEGORICAS + NUMERICAS], d[OBJETIVO]
    entreno = d["fecha"] <= FECHA_CORTE
    Xtr, ytr, Xte, yte = X[entreno], y[entreno], X[~entreno], y[~entreno]
    print(f"Entrenamiento: {len(Xtr)} filas | Test (futuro): {len(Xte)} filas")

    res = {}
    # Línea base: media histórica por estación (con el conjunto de entrenamiento)
    media_est = ytr.groupby(Xtr["estacion"]).mean()
    p_base = Xte["estacion"].map(media_est).fillna(ytr.mean())
    res["Línea base (media por estación)"] = {
        "test": metricas(yte, p_base), "cv_r2_media": None}

    kf = KFold(5, shuffle=True, random_state=SEMILLA)
    predicciones = {}
    for nombre, pipe in modelos().items():
        cv = cross_val_score(pipe, Xtr, ytr, cv=kf, scoring="r2", n_jobs=1)
        pipe.fit(Xtr, ytr)
        p = pipe.predict(Xte)
        predicciones[nombre] = p
        res[nombre] = {"test": metricas(yte, p), "cv_r2_media": round(float(cv.mean()), 3),
                       "cv_r2_std": round(float(cv.std()), 3)}
        print(f"{nombre:28s} test {res[nombre]['test']}  CV R2 {cv.mean():.3f} ± {cv.std():.3f}")
    print(f"{'Línea base':28s} test {res['Línea base (media por estación)']['test']}")

    mejor = min((k for k in res if not k.startswith("Línea")),
                key=lambda k: res[k]["test"]["MAE"])
    print("Mejor modelo (menor MAE en test):", mejor)

    # Importancia de variables (permutación sobre el test, con el modelo entrenado solo hasta junio)
    pipe_mejor = modelos()[mejor].fit(Xtr, ytr)
    imp = permutation_importance(pipe_mejor, Xte, yte, n_repeats=10, random_state=SEMILLA,
                                 scoring="neg_mean_absolute_error", n_jobs=1)
    importancia = {c: round(float(v), 3) for c, v in
                   sorted(zip(X.columns, imp.importances_mean), key=lambda t: -t[1])}

    # Error por tipo de estación en test
    err = (pd.DataFrame({"tipo": d.loc[~entreno, "tipo_estacion"].to_numpy(),
                         "ae": np.abs(yte.to_numpy() - predicciones[mejor])})
           .groupby("tipo")["ae"].mean().round(2).to_dict())

    # Modelo final: reentrenado con TODOS los datos disponibles
    final = modelos()[mejor].fit(X, y)
    (RAIZ / "models").mkdir(exist_ok=True)
    joblib.dump({"modelo": final, "categoricas": CATEGORICAS, "numericas": NUMERICAS,
                 "nombre": mejor}, RAIZ / "models" / "modelo_no2.joblib")

    salida = {
        "mejor_modelo": mejor,
        "fecha_corte_entrenamiento": FECHA_CORTE,
        "filas_entrenamiento": int(len(Xtr)), "filas_test": int(len(Xte)),
        "comparacion": res,
        "importancia_variables_MAE": importancia,
        "MAE_por_tipo_estacion_test": err,
        "media_no2_test": round(float(yte.mean()), 2),
        "nota": "Métricas medidas en julio-octubre de 2026 con el modelo entrenado hasta "
                "junio de 2026. El modelo desplegado se reentrena con todos los datos.",
    }
    (RAIZ / "models" / "metricas.json").write_text(
        json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")

    graficos(d, entreno, yte, predicciones[mejor], mejor, importancia)
    print(json.dumps({k: salida[k] for k in
                      ("importancia_variables_MAE", "MAE_por_tipo_estacion_test")},
                     indent=2, ensure_ascii=False))


def graficos(d, entreno, yte, pred, mejor, importancia):
    fig_dir = RAIZ / "docs" / "figuras"
    fig_dir.mkdir(parents=True, exist_ok=True)
    c1, c2, c3 = "#FF9800", "#1F3A5F", "#7A8896"
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False,
                         "axes.spines.right": False})

    # 1) NO2 medio por mes
    fig, ax = plt.subplots(figsize=(7, 3.8))
    m = d.groupby("mes")["no2_media"].mean()
    ax.bar(m.index, m.values, color=c1)
    ax.set_xlabel("Mes"); ax.set_ylabel("NO₂ medio (µg/m³)")
    ax.set_title("El NO₂ es más alto en invierno"); ax.set_xticks(range(1, 13))
    fig.tight_layout(); fig.savefig(fig_dir / "no2_por_mes.png", dpi=160); plt.close(fig)

    # 2) NO2 vs viento
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.scatter(d["velocidad_viento"], d["no2_media"], s=4, alpha=.25, color=c2)
    ax.set_xlabel("Velocidad del viento (m/s, media diaria)")
    ax.set_ylabel("NO₂ medio (µg/m³)")
    r = d["velocidad_viento"].corr(d["no2_media"])
    ax.set_title(f"Más viento, menos NO₂ (correlación {r:.2f})")
    fig.tight_layout(); fig.savefig(fig_dir / "no2_vs_viento.png", dpi=160); plt.close(fig)

    # 3) NO2 por tipo de estación
    fig, ax = plt.subplots(figsize=(7, 3.8))
    t = d.groupby("tipo_estacion")["no2_media"].mean().sort_values()
    ax.barh(t.index, t.values, color=[c3, c2, c1][:len(t)])
    ax.set_xlabel("NO₂ medio (µg/m³)"); ax.set_title("NO₂ medio por tipo de estación")
    fig.tight_layout(); fig.savefig(fig_dir / "no2_por_tipo.png", dpi=160); plt.close(fig)

    # 4) Real vs predicho en test
    fig, ax = plt.subplots(figsize=(5.2, 5))
    ax.scatter(yte, pred, s=5, alpha=.3, color=c2)
    lim = [0, max(yte.max(), pred.max()) + 3]
    ax.plot(lim, lim, color=c1, lw=2)
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("NO₂ real (µg/m³)"); ax.set_ylabel("NO₂ predicho (µg/m³)")
    ax.set_title(f"{mejor}: jul-oct 2026 (datos no vistos)", fontsize=10)
    fig.tight_layout(); fig.savefig(fig_dir / "real_vs_predicho.png", dpi=160); plt.close(fig)

    # 5) Importancia de variables
    fig, ax = plt.subplots(figsize=(7, 3.8))
    it = sorted(importancia.items(), key=lambda t: t[1])
    ax.barh([k for k, _ in it], [v for _, v in it], color=c1)
    ax.set_xlabel("Aumento del error (MAE, µg/m³) al desordenar la variable")
    ax.set_title("Qué variables pesan más en la predicción")
    fig.tight_layout(); fig.savefig(fig_dir / "importancia_variables.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
