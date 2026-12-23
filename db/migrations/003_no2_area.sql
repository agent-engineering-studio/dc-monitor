-- NO2 dell'aria attorno al sito per la criticità «aria già carica» (issue #82): un terzo tipo di serie nel registro.
-- I vincoli senza nome di 001 e 002 hanno i nomi generati da PostgreSQL: <tabella>_sensor_check.
ALTER TABLE observation DROP CONSTRAINT IF EXISTS observation_sensor_check;
ALTER TABLE observation ADD CONSTRAINT observation_sensor_check CHECK (sensor IN ('ndvi', 'no2', 'no2_area'));
ALTER TABLE observation_month DROP CONSTRAINT IF EXISTS observation_month_sensor_check;
ALTER TABLE observation_month ADD CONSTRAINT observation_month_sensor_check CHECK (sensor IN ('ndvi', 'no2', 'no2_area'));
