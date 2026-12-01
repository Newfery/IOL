CREATE TABLE IF NOT EXISTS password_reset_challenge (
    email VARCHAR(255) PRIMARY KEY,
    verification_code_hash VARCHAR(64),
    reset_token_hash VARCHAR(64),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    verified_at TIMESTAMP WITH TIME ZONE
);
