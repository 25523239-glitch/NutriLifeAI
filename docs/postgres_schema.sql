-- NutriLife AI v2.0 - Production PostgreSQL Reference Schema
-- Menggunakan TIMESTAMPTZ (UTC), JSONB, Foreign Key ON DELETE CASCADE, dan Partial Unique Index.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(30) NOT NULL UNIQUE,
    display_name VARCHAR(120) NOT NULL,
    email VARCHAR(255),
    role VARCHAR(16) NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    hash_algo VARCHAR(20) NOT NULL DEFAULT 'scrypt',
    totp_secret TEXT,
    totp_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    recovery_hashes JSONB NOT NULL DEFAULT '[]'::jsonb,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    failed_count INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ,
    lockout_strikes INTEGER NOT NULL DEFAULT 0,
    consent_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ,
    password_changed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_pg_users_email ON users(email);

CREATE TABLE IF NOT EXISTS sessions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_pg_sessions_user ON sessions(user_id, expires_at);

CREATE TABLE IF NOT EXISTS password_resets (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS profiles (
    user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    data JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS profile_history (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    snapshot_json JSONB NOT NULL,
    changed_fields JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS target_history (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    effective_date DATE NOT NULL,
    targets_json JSONB NOT NULL,
    weight_used_kg DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, effective_date)
);

CREATE TABLE IF NOT EXISTS health_measurements (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date DATE NOT NULL,
    measured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    weight_kg DOUBLE PRECISION,
    height_cm DOUBLE PRECISION,
    systolic INTEGER,
    diastolic INTEGER,
    glucose DOUBLE PRECISION,
    glucose_context VARCHAR(20) DEFAULT 'puasa',
    cholesterol_total DOUBLE PRECISION,
    hdl DOUBLE PRECISION,
    ldl DOUBLE PRECISION,
    triglycerides DOUBLE PRECISION,
    heart_rate INTEGER,
    waist_cm DOUBLE PRECISION,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_pg_health_meas ON health_measurements(user_id, log_date);

CREATE TABLE IF NOT EXISTS food_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date DATE NOT NULL,
    meal VARCHAR(30) NOT NULL,
    food_id VARCHAR(100) NOT NULL,
    food_name TEXT NOT NULL,
    portion DOUBLE PRECISION NOT NULL DEFAULT 1,
    portion_g DOUBLE PRECISION,
    calories DOUBLE PRECISION,
    carbs DOUBLE PRECISION,
    protein DOUBLE PRECISION,
    fat DOUBLE PRECISION,
    sat_fat DOUBLE PRECISION,
    sugar DOUBLE PRECISION,
    sodium_mg DOUBLE PRECISION,
    fiber DOUBLE PRECISION,
    source VARCHAR(30) NOT NULL DEFAULT 'manual',
    data_source TEXT DEFAULT 'catalog',
    plan_item_id BIGINT,
    logged_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_pg_food_logs ON food_logs(user_id, log_date);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pg_food_logs_plan_idem
    ON food_logs(user_id, plan_item_id) WHERE plan_item_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS daily_metrics (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date DATE NOT NULL,
    water_ml INTEGER,
    sleep_hours DOUBLE PRECISION,
    weight_kg DOUBLE PRECISION,
    steps INTEGER,
    mood VARCHAR(30),
    energy_level INTEGER,
    habits_json JSONB DEFAULT '{}'::jsonb,
    notes TEXT DEFAULT '',
    PRIMARY KEY (user_id, log_date)
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date DATE NOT NULL,
    activity TEXT NOT NULL,
    minutes DOUBLE PRECISION NOT NULL,
    kcal_burned DOUBLE PRECISION NOT NULL,
    intensity VARCHAR(20) DEFAULT 'sedang',
    notes TEXT
);

CREATE TABLE IF NOT EXISTS planner_items (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_date DATE NOT NULL,
    category VARCHAR(30) NOT NULL,
    title TEXT NOT NULL,
    detail TEXT,
    plan_time VARCHAR(10),
    ref TEXT,
    done BOOLEAN NOT NULL DEFAULT FALSE,
    locked BOOLEAN NOT NULL DEFAULT FALSE,
    estimated_cost_idr INTEGER,
    logged_at TIMESTAMPTZ,
    profile_hash VARCHAR(32),
    source VARCHAR(20) NOT NULL DEFAULT 'auto'
);
CREATE INDEX IF NOT EXISTS idx_pg_planner ON planner_items(user_id, plan_date);

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    actor_role VARCHAR(16) NOT NULL DEFAULT 'user',
    action VARCHAR(64) NOT NULL,
    target_type VARCHAR(64) DEFAULT '',
    target_id TEXT DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'ok',
    metadata_json JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_pg_audit ON audit_logs(created_at, user_id);
