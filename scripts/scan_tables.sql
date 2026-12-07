-- Scan tables for new_20_case (compatible with scripts/apply_scan_tables.py)
-- Uses CREATE TABLE IF NOT EXISTS and CREATE INDEX IF NOT EXISTS (idempotent).

CREATE TABLE IF NOT EXISTS vehicle_door_sensor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_ref TEXT NOT NULL,
    plate TEXT,
    trip_id TEXT,
    event_time DATETIME NOT NULL,
    door_position TEXT,
    action TEXT,
    duration_sec REAL,
    lat REAL,
    lon REAL,
    vehicle_speed_kmh REAL,
    source_ref TEXT
);
CREATE INDEX IF NOT EXISTS ix_vehicle_door_sensor_driver_time ON vehicle_door_sensor (driver_ref, event_time);
CREATE INDEX IF NOT EXISTS ix_vehicle_door_sensor_trip ON vehicle_door_sensor (trip_id);

CREATE TABLE IF NOT EXISTS cabin_occupancy_sensor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_ref TEXT NOT NULL,
    plate TEXT,
    trip_id TEXT,
    observed_at DATETIME NOT NULL,
    dome_light_on INTEGER,
    occupancy_detected INTEGER,
    passenger_count_est INTEGER,
    seat_sensor_json TEXT,
    lat REAL,
    lon REAL,
    source_ref TEXT
);
CREATE INDEX IF NOT EXISTS ix_cabin_occupancy_sensor_driver_time ON cabin_occupancy_sensor (driver_ref, observed_at);
CREATE INDEX IF NOT EXISTS ix_cabin_occupancy_sensor_trip ON cabin_occupancy_sensor (trip_id);

CREATE TABLE IF NOT EXISTS vehicle_telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_ref TEXT NOT NULL,
    plate TEXT,
    recorded_at DATETIME NOT NULL,
    lat REAL,
    lon REAL,
    speed_kmh REAL,
    ignition_on INTEGER,
    odometer_km REAL,
    source_ref TEXT
);
CREATE INDEX IF NOT EXISTS ix_vehicle_telemetry_driver_time ON vehicle_telemetry (driver_ref, recorded_at);

CREATE TABLE IF NOT EXISTS driver_incentive_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_ref TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    campaign_name TEXT,
    window_start DATETIME,
    window_end DATETIME,
    target_trips INTEGER,
    completed_trips INTEGER,
    bonus_amount REAL,
    achieved_at DATETIME,
    status TEXT,
    source_ref TEXT
);
CREATE INDEX IF NOT EXISTS ix_driver_incentive_progress_driver_time ON driver_incentive_progress (driver_ref, window_start);
CREATE INDEX IF NOT EXISTS ix_driver_incentive_progress_campaign ON driver_incentive_progress (campaign_id);

CREATE TABLE IF NOT EXISTS cod_settlement (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    trip_id TEXT,
    driver_ref TEXT NOT NULL,
    cod_expected_amount REAL,
    cod_collected_amount REAL,
    cod_remitted_amount REAL,
    remittance_status TEXT,
    collected_at DATETIME,
    remitted_at DATETIME,
    due_at DATETIME,
    source_ref TEXT
);
CREATE INDEX IF NOT EXISTS ix_cod_settlement_driver_time ON cod_settlement (driver_ref, collected_at);
CREATE INDEX IF NOT EXISTS ix_cod_settlement_order ON cod_settlement (order_id);
CREATE INDEX IF NOT EXISTS ix_cod_settlement_trip ON cod_settlement (trip_id);
