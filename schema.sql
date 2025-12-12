-- SQLite Database Schema
-- ProFix AI Academy SaaS - Database Schema Definition (schema.sql)
----------------------------------------------------------------------

-- NOTE: This file is for documentation and manual migration.
-- Tables are automatically created upon initial run by db_connect.py using Flask-SQLAlchemy.
-- Database: SQLite3

-- 1. USERS Table (Staff/Admin/Coach Login Credentials)
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name VARCHAR(100) NOT NULL,
    username VARCHAR(80) NOT NULL UNIQUE,
    password_hash VARCHAR(128) NOT NULL,
    role VARCHAR(50) NOT NULL, -- e.g., 'Admin', 'Coach', 'Grounds'
    is_active BOOLEAN NOT NULL DEFAULT 1
);

-- 2. ATHLETES Table (Registered Academy Players)
CREATE TABLE athletes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name VARCHAR(100) NOT NULL,
    sport VARCHAR(50) NOT NULL, -- 'Cricket', 'Hockey'
    membership_status VARCHAR(50) NOT NULL DEFAULT 'Active',
    contact_email VARCHAR(120) NOT NULL UNIQUE,
    date_joined DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 3. PERFORMANCE_METRICS Table (AI Data Input/Output)
CREATE TABLE performance_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    athlete_id INTEGER NOT NULL,
    metric_name VARCHAR(80) NOT NULL, -- e.g., 'BowlingSpeed', 'ShotAccuracy', 'InjuryRiskScore'
    value REAL NOT NULL,
    date_recorded DATETIME DEFAULT CURRENT_TIMESTAMP,
    session_id VARCHAR(36), -- Link to a specific training session
    FOREIGN KEY (athlete_id) REFERENCES athletes(id)
);

-- 4. SCHEDULES Table (Facility and Coach Bookings)
CREATE TABLE schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50) NOT NULL, -- 'Pitch', 'Rink', 'Coach', 'MeetingRoom'
    resource_id INTEGER, -- ID of the specific resource/coach
    start_time DATETIME NOT NULL,
    end_time DATETIME NOT NULL,
    is_maintenance BOOLEAN NOT NULL DEFAULT 0,
    ai_assigned BOOLEAN NOT NULL DEFAULT 0 -- Flag if AI dispatcher handled it
);

-- 5. INJURY_LOGS Table (Input for AI Risk Predictor)
CREATE TABLE injury_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    athlete_id INTEGER NOT NULL,
    injury_type VARCHAR(100) NOT NULL,
    severity INTEGER, -- 1-5 scale
    date_occurred DATETIME NOT NULL,
    recovery_time_days INTEGER,
    ai_risk_score_pre REAL, -- AI's predictive score just before the injury
    FOREIGN KEY (athlete_id) REFERENCES athletes(id)
);

-- 6. CONFIGURATIONS Table (Dynamic Settings from pricing_rules.json)
CREATE TABLE configurations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key VARCHAR(100) NOT NULL UNIQUE, -- e.g., 'membership_base_monthly', 'ai_pricing_sensitivity_factor'
    value VARCHAR(255),
    last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 7. EQUIPMENT_LOANS Table (Used by the local USB Tool)
CREATE TABLE equipment_loans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id VARCHAR(100) NOT NULL, -- Unique ID of the item
    athlete_id INTEGER NOT NULL,
    loan_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    return_time DATETIME,
    is_overdue BOOLEAN NOT NULL DEFAULT 0,
    FOREIGN KEY (athlete_id) REFERENCES athletes(id)
);

-- 8. TASKS Table (Asynchronous Queue for AI processing)
CREATE TABLE tasks (
    id VARCHAR(36) PRIMARY KEY, -- UUID
    task_type VARCHAR(100) NOT NULL, -- e.g., 'ai_analyze_skill'
    payload TEXT NOT NULL, -- JSON string of arguments
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    queued_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    started_at DATETIME,
    completed_at DATETIME,
    message TEXT
);