-- =====================================================================
-- Migração 006 - modelo de monetização B2C Freemium (simulado).
--   plan: 'free' | 'premium' | 'institucional' (mesmos benefícios)
--   plan_since: quando o plano pago foi contratado
--   institution_owner_id: liga contas criadas sob uma licença
--     institucional ao titular que a contratou
--     (o titular é plan='institucional' com esta coluna NULL).
-- Personalização Premium (RF/pacote final - recursos avançados):
--   display_icon / display_color / display_font para o nome do usuário.
-- =====================================================================

ALTER TABLE users ADD COLUMN IF NOT EXISTS plan VARCHAR(20) NOT NULL DEFAULT 'free';
ALTER TABLE users ADD COLUMN IF NOT EXISTS plan_since TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS institution_owner_id INT REFERENCES users(id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS display_icon VARCHAR(16);
ALTER TABLE users ADD COLUMN IF NOT EXISTS display_color VARCHAR(9);
ALTER TABLE users ADD COLUMN IF NOT EXISTS display_font VARCHAR(20);
