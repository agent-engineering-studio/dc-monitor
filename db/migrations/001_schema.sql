-- Schema di dc-monitor (issue #10). Le migrazioni si applicano in ordine di nome con pipeline.store.migrate
-- e sono registrate in schema_migrations: una migrazione già applicata non si riesegue.
CREATE EXTENSION IF NOT EXISTS postgis;

-- Un'esecuzione della pipeline per un paese. Ipotesi, regole e fonti con le loro date sono conservate per
-- intero: ogni stima si può riprodurre.
CREATE TABLE run (
    id            bigserial PRIMARY KEY,
    country       char(2)     NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
    generated_at  timestamptz NOT NULL,
    assumptions   jsonb       NOT NULL,
    rules         jsonb,                               -- regole di verify.Rules, se la verifica è stata eseguita
    sources       jsonb       NOT NULL,                -- fonti con licenza e data di lettura
    summary       jsonb       NOT NULL                 -- riepilogo completo, come summary_XX.json
);
CREATE INDEX run_country_time ON run (country, generated_at DESC);

-- Un data center come oggetto OSM. Prima e ultima esecuzione in cui è comparso.
CREATE TABLE site (
    osm_id      text PRIMARY KEY CHECK (osm_id ~ '^[nwrx][0-9]+$'),
    country     char(2) NOT NULL,
    kind        text    NOT NULL CHECK (kind IN ('building', 'campus', 'point')),
    name        text    NOT NULL DEFAULT '',
    operator    text    NOT NULL DEFAULT '',
    footprint   geometry(MultiPolygon, 4326),
    centroid    geometry(Point, 4326) NOT NULL,
    first_seen  bigint  NOT NULL REFERENCES run (id),
    last_seen   bigint  NOT NULL REFERENCES run (id)
);
CREATE INDEX site_centroid_gix ON site USING gist (centroid);
CREATE INDEX site_footprint_gix ON site USING gist (footprint);
CREATE INDEX site_country ON site (country);

-- Stima di un sito in un'esecuzione, con forbice. properties è la feature completa servita dall'API.
CREATE TABLE estimate (
    run_id       bigint NOT NULL REFERENCES run (id) ON DELETE CASCADE,
    osm_id       text   NOT NULL REFERENCES site (osm_id),
    it_mw_low    double precision NOT NULL, it_mw_central double precision NOT NULL, it_mw_high double precision NOT NULL,
    mwh_low      double precision NOT NULL, mwh_central   double precision NOT NULL, mwh_high   double precision NOT NULL,
    tco2_low     double precision NOT NULL, tco2_central  double precision NOT NULL, tco2_high  double precision NOT NULL,
    confidence   text   NOT NULL,
    properties   jsonb  NOT NULL,
    PRIMARY KEY (run_id, osm_id)
);
CREATE INDEX estimate_site ON estimate (osm_id);

-- Esito della verifica satellitare di un sito in un'esecuzione.
CREATE TABLE verification (
    run_id    bigint NOT NULL REFERENCES run (id) ON DELETE CASCADE,
    osm_id    text   NOT NULL REFERENCES site (osm_id),
    status    text   NOT NULL,
    building  jsonb  NOT NULL,
    no2       jsonb  NOT NULL,
    note      text,
    PRIMARY KEY (run_id, osm_id)
);

-- Serie mensili lette da Copernicus. observation_period dice quali periodi sono già stati letti per intero:
-- una riesecuzione sullo stesso periodo non riscarica la serie.
CREATE TABLE observation (
    osm_id   text   NOT NULL,
    sensor   text   NOT NULL CHECK (sensor IN ('ndvi', 'no2')),
    month    char(7) NOT NULL CHECK (month ~ '^[0-9]{4}-[0-9]{2}$'),
    value    double precision,
    extra    jsonb  NOT NULL DEFAULT '{}',
    PRIMARY KEY (osm_id, sensor, month)
);
CREATE TABLE observation_period (
    osm_id      text NOT NULL,
    sensor      text NOT NULL CHECK (sensor IN ('ndvi', 'no2')),
    date_from   date NOT NULL,
    date_to     date NOT NULL,
    fetched_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (osm_id, sensor, date_from, date_to)
);

-- Registro delle esecuzioni pianificate.
CREATE TABLE run_log (
    id           bigserial PRIMARY KEY,
    started_at   timestamptz NOT NULL,
    finished_at  timestamptz,
    countries    text[]      NOT NULL,
    outcome      text        NOT NULL CHECK (outcome IN ('in corso', 'ok', 'parziale', 'errore')),
    message      text        NOT NULL DEFAULT ''
);
