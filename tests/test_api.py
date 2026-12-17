from datetime import date, timedelta

import httpx

PRED = dict(estacion="4", fecha="2026-01-14", temperatura=5, velocidad_viento=0.3,
            humedad_relativa=70, precipitacion=0)
MEDICION = {"fecha": "2030-01-01", "estacion": "Plaza de España", "temperatura": 10,
            "velocidad_viento": 0.5, "humedad_relativa": 60, "precipitacion": 0,
            "no2_media": 42.5}


# ------------------------------------------------------------ estado y estaciones
def test_salud(client):
    r = client.get("/salud")
    assert r.status_code == 200 and r.json()["estado"] == "ok"
    assert r.json()["mediciones_en_bd"] > 10_000


def test_pagina_inicial(client):
    assert client.get("/").status_code == 200


def test_estaciones_y_filtro(client):
    todas = client.get("/estaciones").json()
    sub = client.get("/estaciones", params={"tipo": "Suburbana"}).json()
    assert len(todas) == 24 and 0 < len(sub) < len(todas)
    assert all(e["tipo_estacion"] == "Suburbana" for e in sub)


def test_detalle_por_nombre_sin_tildes_ni_mayusculas(client):
    r = client.get("/estaciones/plaza de espana")
    assert r.status_code == 200 and r.json()["estacion"]["codigo"] == 4
    assert r.json()["resumen"]["dias_con_datos"] > 600


def test_estacion_inexistente(client):
    assert client.get("/estaciones/999").status_code == 404


# ------------------------------------------------------------ estadísticas
def test_ranking_ordenado_y_limitado(client):
    r = client.get("/estadisticas/ranking", params={"limite": 5}).json()
    valores = [x["no2_medio"] for x in r]
    assert len(r) == 5 and valores == sorted(valores, reverse=True)
    asc = client.get("/estadisticas/ranking", params={"orden": "asc", "limite": 5}).json()
    assert asc[0]["no2_medio"] <= r[0]["no2_medio"]


def test_ranking_parametro_invalido(client):
    assert client.get("/estadisticas/ranking", params={"mes": 13}).status_code == 422
    assert client.get("/estadisticas/ranking", params={"orden": "x"}).status_code == 422


def test_mensual_y_dia_semana(client):
    mensual = client.get("/estadisticas/mensual").json()
    assert [m["mes"] for m in mensual][:2] == ["2025-01", "2025-02"]
    assert mensual[-1]["mes"] == "2026-10" and len(mensual) == 22
    assert len(client.get("/estadisticas/dia-semana", params={"estacion": "4"}).json()) == 7


def test_metricas_modelo(client):
    m = client.get("/modelo/metricas").json()
    base = m["comparacion"]["Línea base (media por estación)"]["test"]["MAE"]
    assert m["comparacion"][m["mejor_modelo"]]["test"]["MAE"] < base  # el modelo mejora a la base


# ------------------------------------------------------------ predicción
def test_prediccion_valida(client):
    r = client.get("/prediccion", params=PRED)
    d = r.json()
    assert r.status_code == 200 and d["dia_semana"] == "miercoles"
    assert 0 <= d["no2_predicho"] < 150 and d["nivel"] in ("bajo", "moderado", "alto")


def test_mas_viento_implica_menos_no2(client):
    calma = client.get("/prediccion", params={**PRED, "velocidad_viento": 0.2}).json()
    ventoso = client.get("/prediccion", params={**PRED, "velocidad_viento": 3.5}).json()
    assert ventoso["no2_predicho"] < calma["no2_predicho"]


def test_prediccion_errores(client):
    assert client.get("/prediccion", params={**PRED, "temperatura": 500}).status_code == 422
    assert client.get("/prediccion", params={**PRED, "fecha": "no-es-fecha"}).status_code == 422
    assert client.get("/prediccion", params={**PRED, "estacion": "999"}).status_code == 404
    assert client.get("/prediccion", params={**PRED, "estacion": "55"}).status_code == 404
    sin = {k: v for k, v in PRED.items() if k != "temperatura"}
    assert client.get("/prediccion", params=sin).status_code == 422


# ------------------------------------------------------------ API externa (simulada)
class RespuestaFalsa:
    def raise_for_status(self):
        pass

    def json(self):
        return {"hourly": {"temperature_2m": [10.0] * 12 + [20.0] * 12,
                           "relative_humidity_2m": [50] * 24,
                           "wind_speed_10m": [1.0] * 24,
                           "precipitation": [0.5] * 24}}


def test_prevision_con_open_meteo_simulado(client, monkeypatch):
    monkeypatch.setattr("app.externa.httpx.get", lambda *a, **k: RespuestaFalsa())
    r = client.get("/prediccion/prevision", params={"estacion": "4"})
    d = r.json()
    assert r.status_code == 200
    assert d["entrada"] == {"temperatura": 15.0, "velocidad_viento": 1.0,
                            "humedad_relativa": 50.0, "precipitacion": 12.0}
    assert "Open-Meteo" in d["fuente_meteorologia"]


def test_prevision_si_la_api_externa_falla(client, monkeypatch):
    def falla(*a, **k):
        raise httpx.ConnectError("sin red")
    monkeypatch.setattr("app.externa.httpx.get", falla)
    r = client.get("/prediccion/prevision", params={"estacion": "4"})
    assert r.status_code == 503 and "/prediccion" in r.json()["detail"]


def test_prevision_fecha_fuera_de_rango(client):
    lejos = (date.today() + timedelta(days=40)).isoformat()
    assert client.get("/prediccion/prevision",
                      params={"estacion": "4", "fecha": lejos}).status_code == 400


# ------------------------------------------------------------ CRUD
def test_crud_completo(client):
    r = client.post("/mediciones", json=MEDICION)
    assert r.status_code == 201
    m = r.json()
    assert m["estacion_codigo"] == 4 and m["dia_semana"] == "martes" and m["mes"] == 1
    id_ = m["id"]

    assert client.post("/mediciones", json=MEDICION).status_code == 409  # duplicada

    assert client.get(f"/mediciones/{id_}").json()["no2_media"] == 42.5

    r = client.put(f"/mediciones/{id_}", json={**MEDICION, "no2_media": 50.0})
    assert r.status_code == 200 and r.json()["no2_media"] == 50.0

    lista = client.get("/mediciones", params={"estacion": "4", "desde": "2030-01-01"}).json()
    assert lista["total"] == 1 and lista["resultados"][0]["id"] == id_

    assert client.delete(f"/mediciones/{id_}").status_code == 204
    assert client.get(f"/mediciones/{id_}").status_code == 404
    assert client.delete(f"/mediciones/{id_}").status_code == 404
    assert client.put(f"/mediciones/{id_}", json=MEDICION).status_code == 404


def test_crud_validacion(client):
    assert client.post("/mediciones", json={**MEDICION, "humedad_relativa": 150}).status_code == 422
    assert client.post("/mediciones", json={**MEDICION, "estacion": "Narnia"}).status_code == 404
    assert client.get("/mediciones", params={"limite": 0}).status_code == 422
    assert client.get("/mediciones", params={"desde": "2026-02-01",
                                             "hasta": "2026-01-01"}).status_code == 400


def test_paginacion(client):
    a = client.get("/mediciones", params={"limite": 3}).json()
    b = client.get("/mediciones", params={"limite": 3, "desplazamiento": 3}).json()
    assert len(a["resultados"]) == 3 and a["resultados"][0]["id"] != b["resultados"][0]["id"]
