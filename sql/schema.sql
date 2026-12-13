-- Esquema de la base del asistente ANDA (Caso 2 - telco).
-- Lo aplica el servicio de carga antes de insertar los datos tratados.

CREATE TABLE IF NOT EXISTS clientes (
    cliente_id       TEXT PRIMARY KEY,
    fecha_alta       TEXT,
    plan             TEXT,
    tipo_servicio    TEXT,
    region           TEXT,
    segmento         TEXT,
    antiguedad_meses INTEGER,
    deuda_vigente    INTEGER,
    canal_preferido  TEXT,
    acepta_contacto  INTEGER
);

CREATE TABLE IF NOT EXISTS faq (
    articulo_id    TEXT PRIMARY KEY,
    pregunta       TEXT,
    respuesta      TEXT,
    categoria      TEXT,
    intencion      TEXT,
    vistas_12m     INTEGER,
    ultima_edicion TEXT
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id         TEXT PRIMARY KEY,
    cliente_id        TEXT,
    canal             TEXT,
    fecha_apertura    TIMESTAMPTZ,
    fecha_cierre      TIMESTAMPTZ,
    categoria         TEXT,
    texto_consulta    TEXT,          -- ya enmascarado (RNF5)
    tiempo_espera_seg NUMERIC,
    resuelto          INTEGER,
    csat              NUMERIC,
    reabierto         INTEGER
);

-- Cada consulta resuelta por el asistente queda registrada (RF10, RNF12).
CREATE TABLE IF NOT EXISTS predicciones (
    id             BIGSERIAL PRIMARY KEY,
    texto_entrada  TEXT,             -- entrada enmascarada, nunca el crudo
    intencion      TEXT,
    confianza      REAL,
    modelo_version TEXT,
    derivada       BOOLEAN DEFAULT FALSE,
    respuesta_llm  TEXT,             -- lo que redacto el LLM, cuando llega
    estado_llm     TEXT DEFAULT 'pendiente',
    motivo_llm     TEXT,             -- por que no hay texto, cuando quedo degradado
    latencia_llm_ms INTEGER,
    latencia_ms    INTEGER,          -- lo que tardo POST /api/predict, para el p50 y p95
    resultado      TEXT,             -- respondida, derivada, error_ia o humano
    creado_en      TIMESTAMPTZ DEFAULT now()
);

-- Para una base que ya existia con el esquema de EP2: el volumen de Postgres no
-- se vuelve a crear, asi que las columnas nuevas se agregan aparte.
ALTER TABLE predicciones ADD COLUMN IF NOT EXISTS respuesta_llm TEXT;
ALTER TABLE predicciones ADD COLUMN IF NOT EXISTS estado_llm TEXT DEFAULT 'pendiente';
ALTER TABLE predicciones ADD COLUMN IF NOT EXISTS motivo_llm TEXT;
ALTER TABLE predicciones ADD COLUMN IF NOT EXISTS latencia_llm_ms INTEGER;
ALTER TABLE predicciones ADD COLUMN IF NOT EXISTS latencia_ms INTEGER;
ALTER TABLE predicciones ADD COLUMN IF NOT EXISTS resultado TEXT;

-- La vista de metricas filtra por hora sobre las ultimas 24 h (EFT 2.3).
CREATE INDEX IF NOT EXISTS idx_predicciones_creado ON predicciones (creado_en);

CREATE INDEX IF NOT EXISTS idx_tickets_cliente ON tickets (cliente_id);
CREATE INDEX IF NOT EXISTS idx_faq_intencion ON faq (intencion);
