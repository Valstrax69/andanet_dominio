"""
Metricas de uso y disponibilidad del asistente (EFT 2.3).

Las sirve GET /api/metricas, que pide clave como el resto de la API publica.
Los numeros salen de la tabla predicciones y del estado real de cada pieza: no
se calculan en el front ni se inventan.

Son seis bloques, los que pide el enunciado:

  uso            predicciones por hora de las ultimas 24 horas
  disponibilidad base, SageMaker, cola y LLM
  latencia       p50 y p95 de POST /api/predict, en milisegundos
  errores        tasa de error y de respuestas en modo degradado
  modelo         version en uso y fecha de entrenamiento
  caso           lo que pide el caso 2: conversaciones, derivacion y degradado

La ventana es de 24 horas en todos los bloques, para que las cifras se puedan
comparar entre si. Si la base no esta, se devuelve el bloque vacio y la
disponibilidad lo dice: la vista tiene que seguir cargando.
"""
import os

import httpx

from app import cola
from app.db import conectar, db_viva

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://gateway:8080")
VENTANA_HORAS = int(os.getenv("VENTANA_METRICAS_HORAS", "24"))

# Lo que se guarda en la columna resultado de cada fila
RESPONDIDA = "respondida"
DERIVADA = "derivada"
ERROR_IA = "error_ia"
HUMANO = "humano"


def _consultar(sql, parametros=()):
    """Devuelve las filas, o None si la base no esta disponible.

    Igual que en el resto del dominio, un fallo de la base no puede tumbar la
    respuesta: la vista de metricas muestra lo que haya y marca el resto.
    """
    try:
        with conectar() as conn:
            return conn.execute(sql, parametros).fetchall()
    except Exception:
        return None


def uso():
    """Predicciones por hora de las ultimas 24 horas."""
    filas = _consultar(
        "SELECT date_trunc('hour', creado_en) AS hora, count(*) "
        "FROM predicciones WHERE creado_en >= now() - make_interval(hours => %s) "
        "GROUP BY hora ORDER BY hora",
        (VENTANA_HORAS,),
    )
    if filas is None:
        return {"por_hora": [], "total": None}
    return {
        "por_hora": [{"hora": f[0].isoformat(), "total": f[1]} for f in filas],
        "total": sum(f[1] for f in filas),
    }


def latencia():
    """p50 y p95 de POST /api/predict, medidos en el propio dominio.

    percentile_cont interpola entre los dos valores vecinos, que es lo correcto
    para un percentil sobre una muestra chica.
    """
    filas = _consultar(
        "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY latencia_ms), "
        "       percentile_cont(0.95) WITHIN GROUP (ORDER BY latencia_ms), "
        "       count(latencia_ms) "
        "FROM predicciones "
        "WHERE creado_en >= now() - make_interval(hours => %s) AND latencia_ms IS NOT NULL",
        (VENTANA_HORAS,),
    )
    # La forma del bloque no cambia aunque la base no responda: el front lee
    # siempre las mismas claves.
    p50 = p95 = None
    n = 0
    if filas:
        p50, p95, n = filas[0]
    return {
        "p50_ms": round(p50) if p50 is not None else None,
        "p95_ms": round(p95) if p95 is not None else None,
        "muestras": n,
        "requisito_p95_ms": 3000,   # RNF1 del caso 2: 95% bajo 3 s
    }


def _conteo_por(columna):
    filas = _consultar(
        f"SELECT {columna}, count(*) FROM predicciones "
        "WHERE creado_en >= now() - make_interval(hours => %s) "
        f"GROUP BY {columna}",
        (VENTANA_HORAS,),
    )
    if filas is None:
        return None
    return {(f[0] or "sin_dato"): f[1] for f in filas}


def _tasa(parte, total):
    if not total:
        return None
    return round(parte / total, 4)


def errores():
    """Tasa de error y de respuestas en modo degradado."""
    por_resultado = _conteo_por("resultado")
    por_estado_llm = _conteo_por("estado_llm")
    if por_resultado is None or por_estado_llm is None:
        return {"total": None}
    total = sum(por_resultado.values())
    return {
        "total": total,
        "tasa_error": _tasa(por_resultado.get(ERROR_IA, 0), total),
        "tasa_degradado": _tasa(por_estado_llm.get("degradado", 0), total),
        "tasa_error_cola": _tasa(por_estado_llm.get("error_cola", 0), total),
        "por_resultado": por_resultado,
        "por_estado_llm": por_estado_llm,
    }


def caso():
    """Las metricas que pide el caso 2 en la seccion 3 del enunciado."""
    por_resultado = _conteo_por("resultado")
    por_intencion = _conteo_por("intencion")
    if por_resultado is None:
        return {"conversaciones": None}
    total = sum(por_resultado.values())
    derivadas = por_resultado.get(DERIVADA, 0) + por_resultado.get(HUMANO, 0)
    return {
        "conversaciones": total,
        "tasa_derivacion": _tasa(derivadas, total),
        "tasa_resueltas_sin_ejecutivo": _tasa(por_resultado.get(RESPONDIDA, 0), total),
        "por_intencion": por_intencion or {},
    }


def _salud_ia():
    """Estado del micro de IA y, con el, del endpoint de SageMaker.

    Va por el gateway, igual que pedir_intencion: es la misma ruta interna que
    Caddy bloquea desde internet.
    """
    try:
        r = httpx.get(f"{GATEWAY_URL}/api/ia/health", timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"status": f"error: {type(e).__name__}"}


def _estado_llm():
    """El LLM no se consulta: se mira como le fue en la ventana.

    Llamar a NVIDIA para saber si esta vivo gastaria una peticion de cuota cada
    vez que alguien abre la vista. Lo que importa para disponibilidad es si las
    redacciones estan llegando.
    """
    por_estado = _conteo_por("estado_llm")
    if por_estado is None:
        return {"estado": "sin_dato"}
    listos = por_estado.get("listo", 0)
    degradados = por_estado.get("degradado", 0)
    intentos = listos + degradados
    if not intentos:
        return {"estado": "sin_trafico", "listos": 0, "degradados": 0}
    return {
        "estado": "ok" if listos else "degradado",
        "listos": listos,
        "degradados": degradados,
        "tasa_exito": _tasa(listos, intentos),
    }


def disponibilidad():
    ia = _salud_ia()
    return {
        "base": db_viva(),
        "cola": cola.estado(),
        "sagemaker": {
            "motor": ia.get("motor"),
            "estado": ia.get("motor_estado", ia.get("status")),
            "endpoint": ia.get("endpoint", ""),
        },
        "llm": _estado_llm(),
    }


def modelo():
    """Version en uso y fecha de entrenamiento, leidas del micro de IA."""
    ia = _salud_ia()
    return {
        "version": ia.get("modelo_version"),
        "version_datos": ia.get("modelo_datos_version"),
        "entrenado_en": ia.get("entrenado_en", ""),
        "columnas": ia.get("columnas"),
        "clases": ia.get("clases"),
        "umbral_confianza": float(os.getenv("UMBRAL_CONFIANZA", "0.55")),
    }


def todo():
    return {
        "ventana_horas": VENTANA_HORAS,
        "uso": uso(),
        "disponibilidad": disponibilidad(),
        "latencia": latencia(),
        "errores": errores(),
        "modelo": modelo(),
        "caso": caso(),
    }
