CREATE TABLE IF NOT EXISTS pending_registration (
    email VARCHAR(255) PRIMARY KEY,
    nombre VARCHAR NOT NULL,
    cuit VARCHAR(11) NOT NULL,
    perfil_riesgo VARCHAR NOT NULL
        CHECK (perfil_riesgo IN ('conservador', 'moderado', 'agresivo')),
    password_hash VARCHAR NOT NULL,
    password_fingerprint VARCHAR(64) NOT NULL,
    verification_code_hash VARCHAR(64) NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);
