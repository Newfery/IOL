ALTER TABLE grupo_inversor
    ADD COLUMN IF NOT EXISTS participacion NUMERIC(18, 8);
