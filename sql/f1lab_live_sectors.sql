-- SQL Script for creating Live Sector Tracker tables

-- 1. Create table for frontend rendering (Live Leaders)
CREATE TABLE IF NOT EXISTS f1lab_live_sectors (
    sector_id INT PRIMARY KEY,
    driver_code VARCHAR(3),
    driver_name VARCHAR(100),
    team_name VARCHAR(100),
    team_color VARCHAR(10),
    best_time FLOAT,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Mock initial data so the dashboard is not empty
INSERT INTO f1lab_live_sectors (sector_id, driver_code, driver_name, team_name, team_color, best_time)
VALUES 
    (1, '-', 'Waiting...', '-', '#cccccc', 0.0),
    (2, '-', 'Waiting...', '-', '#cccccc', 0.0),
    (3, '-', 'Waiting...', '-', '#cccccc', 0.0)
ON CONFLICT (sector_id) DO NOTHING;

-- 3. Staging table schema (Populated by NiFi)
CREATE TABLE IF NOT EXISTS f1lab_telemetry_staging (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(50),
    driver_code VARCHAR(3),
    driver_name VARCHAR(100),
    team_name VARCHAR(100),
    team_color VARCHAR(10),
    sector_number INT,
    sector_time FLOAT,
    inserted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
