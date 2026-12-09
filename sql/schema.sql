-- Esquema del DMS. Se ejecuta al crear el contenedor de PostgreSQL y es idempotente
-- (python -m app.cli init-db también lo aplica).

CREATE TABLE IF NOT EXISTS documentos (
    id              BIGSERIAL PRIMARY KEY,
    doc_grupo       UUID        NOT NULL DEFAULT gen_random_uuid(),  -- agrupa versiones
    version         INT         NOT NULL DEFAULT 1,
    categoria       TEXT        NOT NULL,
    titulo          TEXT        NOT NULL,
    nombre_archivo  TEXT        NOT NULL,
    mime            TEXT,
    tamano_bytes    BIGINT,
    sha256          CHAR(64)    NOT NULL,
    objeto_clave    TEXT        NOT NULL,            -- clave del archivo dentro de STORAGE_DIR
    metadatos       JSONB       NOT NULL DEFAULT '{}'::jsonb,
    texto_extraido  TEXT,
    indexado        BOOLEAN     NOT NULL DEFAULT FALSE,
    estado          TEXT        NOT NULL DEFAULT 'activo' CHECK (estado IN ('activo', 'archivado')),
    vence_en        DATE,
    creado_por      TEXT        NOT NULL,
    creado_en       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (doc_grupo, version)
);
CREATE INDEX IF NOT EXISTS ix_doc_sha   ON documentos (sha256);
CREATE INDEX IF NOT EXISTS ix_doc_cat   ON documentos (categoria, estado);
CREATE INDEX IF NOT EXISTS ix_doc_vence ON documentos (vence_en) WHERE estado = 'activo';
CREATE INDEX IF NOT EXISTS ix_doc_meta  ON documentos USING GIN (metadatos);

CREATE TABLE IF NOT EXISTS pedidos (
    id                BIGSERIAL PRIMARY KEY,
    folio             TEXT UNIQUE NOT NULL,
    remitente         TEXT,
    documento_imagen  BIGINT REFERENCES documentos (id),
    documento_docx    BIGINT REFERENCES documentos (id),
    estado            TEXT NOT NULL CHECK (estado IN ('procesado', 'requiere_revision', 'error')),
    total_items       INT NOT NULL DEFAULT 0,
    items_ok          INT NOT NULL DEFAULT 0,
    items_revisar     INT NOT NULL DEFAULT 0,
    items_sin_match   INT NOT NULL DEFAULT 0,
    ocr_conf_prom     NUMERIC(5, 2),
    creado_en         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pedido_items (
    id              BIGSERIAL PRIMARY KEY,
    pedido_id       BIGINT NOT NULL REFERENCES pedidos (id) ON DELETE CASCADE,
    linea           INT NOT NULL,
    texto_original  TEXT NOT NULL,
    cantidad        NUMERIC(12, 3),
    unidad          TEXT,
    clave_aspel     TEXT,
    descripcion     TEXT,
    existencia      NUMERIC(14, 3),
    score           NUMERIC(5, 2),
    estado          TEXT NOT NULL
);

-- Bitácora de auditoría de solo anexado (carga, consulta, descarga, archivado...)
CREATE TABLE IF NOT EXISTS auditoria (
    id            BIGSERIAL PRIMARY KEY,
    ts            TIMESTAMPTZ NOT NULL DEFAULT now(),
    usuario       TEXT NOT NULL,
    accion        TEXT NOT NULL,
    documento_id  BIGINT,
    detalle       JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE OR REPLACE FUNCTION auditoria_inmutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'La tabla auditoria es de solo anexado';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_auditoria_inmutable ON auditoria;
CREATE TRIGGER trg_auditoria_inmutable
    BEFORE UPDATE OR DELETE ON auditoria
    FOR EACH ROW EXECUTE FUNCTION auditoria_inmutable();
