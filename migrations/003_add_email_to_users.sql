-- =====================================================================
-- Migração 003 — adiciona email à tabela users.
-- Login passou a ser feito por username, mas o email continua sendo
-- dado obrigatório de cadastro e é usado para contato/unicidade.
-- =====================================================================

ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(120) UNIQUE;

-- Copia o email do perfil de professor para o usuário de login vinculado.
UPDATE users u
   SET email = p.email
  FROM professor p
 WHERE p.login_id = u.id
   AND u.email IS NULL;

-- Garante email para a conta raiz.
UPDATE users
   SET email = 'algoviz@algoviz.com'
 WHERE username = 'algoviz'
   AND email IS NULL;
