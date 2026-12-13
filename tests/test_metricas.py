"""
Prueba 7 del enunciado de la EFT (4.5): GET /api/metricas con y sin clave.

Sin base de datos levantada, los bloques que la necesitan vienen en None y los
que no (disponibilidad, modelo) vienen igual. Esa es justamente la condicion
que se quiere: la vista tiene que cargar aunque la base no responda.
"""
from fastapi.testclient import TestClient

from app.main import app

CLIENTE = TestClient(app)
CLAVE = {"X-API-Key": "clave-de-prueba"}


def test_metricas_sin_clave_es_401():
    assert CLIENTE.get("/api/metricas").status_code == 401


def test_metricas_con_clave_responde_200():
    r = CLIENTE.get("/api/metricas", headers=CLAVE)
    assert r.status_code == 200


def test_metricas_trae_los_seis_bloques():
    # Los seis que pide la tabla de la seccion 2.3
    datos = CLIENTE.get("/api/metricas", headers=CLAVE).json()
    for bloque in ("uso", "disponibilidad", "latencia", "errores", "modelo", "caso"):
        assert bloque in datos


def test_la_disponibilidad_nombra_las_cuatro_piezas():
    datos = CLIENTE.get("/api/metricas", headers=CLAVE).json()["disponibilidad"]
    for pieza in ("base", "cola", "sagemaker", "llm"):
        assert pieza in datos


def test_la_latencia_declara_el_requisito_del_caso():
    # RNF1 del caso 2: 95% de las respuestas bajo 3 s
    assert CLIENTE.get("/api/metricas", headers=CLAVE).json()["latencia"]["requisito_p95_ms"] == 3000


def test_sin_base_las_metricas_no_rompen():
    # Los bloques que dependen de la base quedan en None, no lanzan error
    datos = CLIENTE.get("/api/metricas", headers=CLAVE).json()
    assert datos["uso"]["total"] is None
    assert datos["errores"]["total"] is None
