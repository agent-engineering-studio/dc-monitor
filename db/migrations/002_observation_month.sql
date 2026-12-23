-- Registro delle osservazioni per mese (issue #56). Al posto dei periodi letti per intero, i singoli mesi già
-- chiesti al servizio, compresi quelli rimasti senza osservazioni valide: una nuova esecuzione chiede solo i
-- mesi mancanti e gli ultimi da rileggere.
CREATE TABLE observation_month (
    osm_id      text    NOT NULL,
    sensor      text    NOT NULL CHECK (sensor IN ('ndvi', 'no2')),
    month       char(7) NOT NULL CHECK (month ~ '^[0-9]{4}-[0-9]{2}$'),
    fetched_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (osm_id, sensor, month)
);

-- I periodi già letti diventano mesi chiesti. date_to è esclusiva quando cade il primo del mese.
INSERT INTO observation_month (osm_id, sensor, month, fetched_at)
SELECT p.osm_id, p.sensor, to_char(m, 'YYYY-MM'), p.fetched_at
FROM observation_period p,
     generate_series(date_trunc('month', p.date_from),
                     date_trunc('month', p.date_to - 1),
                     interval '1 month') AS m
ON CONFLICT DO NOTHING;

DROP TABLE observation_period;
