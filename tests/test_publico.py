"""
Prueba 8 del enunciado de la EFT (4.5): las pruebas 1 y 3 repetidas contra la
URL publica, para comprobar que dan el mismo resultado que contra el origen.

La URL publica es la de API Gateway, que es el plan B del enunciado: el Learner
Lab deniega CloudFront en esta cuenta (cloudfront:ListDistributions responde
AccessDenied para el rol voclabs).

Estas dos pruebas necesitan red y el sistema arriba. La EC2 solo responde
mientras la sesion del Learner Lab esta activa, asi que se saltan solas cuando
URL_PUBLICA no esta definida: el pipeline no se cae por tener el laboratorio
apagado. Para ejecutarlas:

    URL_PUBLICA=https://xxxx.execute-api.us-east-1.amazonaws.com \
    CLAVE_PUBLICA=<la clave del anexo C> pytest tests/test_publico.py -v
"""
import os

import httpx
import pytest

URL = os.getenv("URL_PUBLICA", "").rstrip("/")
CLAVE = os.getenv("CLAVE_PUBLICA", "")

sin_url = pytest.mark.skipif(not URL, reason="URL_PUBLICA no definida")
sin_clave = pytest.mark.skipif(not (URL and CLAVE),
                               reason="URL_PUBLICA o CLAVE_PUBLICA no definidas")


@sin_url
def test_8a_sin_clave_la_url_publica_tambien_responde_401():
    # Es la prueba 1, repetida contra la URL publica
    r = httpx.post(f"{URL}/api/predict", json={"texto": "no tengo internet"}, timeout=20)
    assert r.status_code == 401


@sin_clave
def test_8b_con_clave_pero_sin_texto_la_url_publica_tambien_responde_422():
    # Es la prueba 3, repetida contra la URL publica
    r = httpx.post(f"{URL}/api/predict", json={}, headers={"X-API-Key": CLAVE}, timeout=20)
    assert r.status_code == 422


@sin_clave
def test_8c_la_url_publica_responde_por_https_y_llega_al_origen():
    # El certificado lo valida httpx por omision: si no fuera HTTPS valido, falla
    r = httpx.get(f"{URL}/api/health", timeout=20)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@sin_clave
def test_8d_las_metricas_tambien_se_alcanzan_por_la_url_publica():
    # Lo que el docente comprueba en su turno: /api/metricas con la clave
    r = httpx.get(f"{URL}/api/metricas", headers={"X-API-Key": CLAVE}, timeout=20)
    assert r.status_code == 200
    assert "disponibilidad" in r.json()
