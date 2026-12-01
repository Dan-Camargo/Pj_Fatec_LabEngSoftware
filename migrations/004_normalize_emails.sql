-- =====================================================================
-- Migração 004 — normaliza emails para lowercase e garante comparacao
-- case-insensitive no banco de dados.
-- =====================================================================

-- Version 003 used to create the community tables. Existing databases may
-- already have recorded that version, so make this migration self-healing.
ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(120) UNIQUE;

UPDATE users u
   SET email = p.email
  FROM professor p
 WHERE p.login_id = u.id
   AND u.email IS NULL;

UPDATE users
   SET email = 'algoviz@algoviz.com'
 WHERE username = 'algoviz'
   AND email IS NULL;

-- Normaliza todos os emails da tabela users para lowercase
UPDATE users
   SET email = lower(email)
 WHERE email IS NOT NULL
   AND email != lower(email);

-- Normaliza emails da tabela professor para lowercase
UPDATE professor
   SET email = lower(email)
 WHERE email IS NOT NULL
   AND email != lower(email);

-- Normaliza emails da tabela aluno para lowercase
UPDATE aluno
   SET email = lower(email)
 WHERE email IS NOT NULL
   AND email != lower(email);

-- Garante que o campo email da tabela users nao seja NULL
-- (define como NULL para usuarios sem email definido)
-- NOTA: usuarios sem email nao poderao fazer login por email

-- Cria um index para acelerar comparacoes case-insensitive de email
CREATE INDEX IF NOT EXISTS idx_users_email_lower
    ON users (lower(email))
    WHERE email IS NOT NULL;

-- Cria index unico case-insensitive para evitar duplicatas de email
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower_unique
    ON users (lower(email))
    WHERE email IS NOT NULL;

-- Cria index similar para professor e aluno
CREATE INDEX IF NOT EXISTS idx_professor_email_lower
    ON professor (lower(email))
    WHERE email IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_aluno_email_lower
    ON aluno (lower(email))
    WHERE email IS NOT NULL;
