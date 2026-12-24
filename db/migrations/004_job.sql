-- Coda dei lavori del worker (issue #89). NULLS NOT DISTINCT richiede PostgreSQL 15 o successivo.
-- Ripetibile: il ripristino di una copia precedente lascia la tabella ma toglie la riga da schema_migrations.
CREATE TABLE IF NOT EXISTS job (
    id            bigserial PRIMARY KEY,
    kind          text        NOT NULL CHECK (kind IN ('paese', 'ember', 'riferimenti', 'entsoe')),
    country       char(2)     CHECK (country ~ '^[A-Z]{2}$'),
    period        text,                                   -- AAAA-MM per i paesi, AAAA per i lavori annuali
    requested_by  text        NOT NULL CHECK (requested_by IN ('pianificazione', 'persona', 'mcp')),
    state         text        NOT NULL DEFAULT 'in coda'
                  CHECK (state IN ('in coda', 'in corso', 'ok', 'parziale', 'errore', 'annullato')),
    requested_at  timestamptz NOT NULL DEFAULT now(),
    run_after     timestamptz NOT NULL DEFAULT now(),
    started_at    timestamptz,
    finished_at   timestamptz,
    attempts      int         NOT NULL DEFAULT 0,
    message       text        NOT NULL DEFAULT '',
    result        jsonb       NOT NULL DEFAULT '{}',
    CHECK (kind <> 'paese' OR country IS NOT NULL)
);

-- Un solo lavoro in coda o in corso per tipo e paese (anche quando il paese manca).
CREATE UNIQUE INDEX IF NOT EXISTS job_attivo ON job (kind, country) NULLS NOT DISTINCT WHERE state IN ('in coda', 'in corso');
-- Lo stesso periodo non si pianifica due volte, qualunque sia stato l'esito.
CREATE UNIQUE INDEX IF NOT EXISTS job_pianificato ON job (kind, country, period) NULLS NOT DISTINCT WHERE requested_by = 'pianificazione';
CREATE INDEX IF NOT EXISTS job_da_prendere ON job (run_after, id) WHERE state = 'in coda';
