-- =====================================================================
-- Migração 008 - perfil persistente (JSONB) + RBAC institucional.
--
-- 1) user_profiles: preferências visuais do usuário em JSONB
--    ({"icon": "🐠", "name_color": "#6b4fd8", "name_font": "classica"}),
--    persistidas no banco — outros membros as veem nos posts/comentários
--    via JOIN na API.
--
-- 2) RBAC institucional (hierarquia B2B2C):
--    institutions                     : a organização contratante
--      owner_id                       : o usuário que contratou (gestor)
--      has_active_institutional_plan  : plano institucional ativo?
--    users.institution_id             : vínculo organizacional
--    users.role_institution           : 'INSTITUTION_ADMIN' (gestor, cria
--                                       subcontas e gere o plano) ou
--                                       'INSTITUTION_MEMBER' (membro criado
--                                       pelo gestor, sem poderes de gestão)
--
-- Migra os dados legados (plan='institucional' + institution_owner_id e
-- colunas display_*) e remove as colunas antigas.
-- =====================================================================

-- ------------------------- 1. perfil (JSONB) ---------------------------
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id       INT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    customization JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at    TIMESTAMPTZ DEFAULT now()
);

-- ------------------------ 2. instituições ------------------------------
CREATE TABLE IF NOT EXISTS institutions (
    id                            SERIAL PRIMARY KEY,
    nome                          VARCHAR(120) NOT NULL,
    owner_id                      INT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    has_active_institutional_plan BOOLEAN NOT NULL DEFAULT TRUE,
    criada_em                     TIMESTAMPTZ DEFAULT now()
);

ALTER TABLE users ADD COLUMN IF NOT EXISTS institution_id INT
    REFERENCES institutions(id) ON DELETE SET NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS role_institution VARCHAR(30);

-- -------------------- 3. migração dos dados legados --------------------
-- Titulares (plan='institucional' e sem dono) tornam-se INSTITUTION_ADMIN
-- e ganham sua organização:
INSERT INTO institutions (nome, owner_id, has_active_institutional_plan)
SELECT 'Instituição de ' || u.username, u.id, TRUE
FROM users u
WHERE u.plan = 'institucional' AND u.institution_owner_id IS NULL;

UPDATE users u
SET institution_id = i.id, role_institution = 'INSTITUTION_ADMIN'
FROM institutions i
WHERE i.owner_id = u.id;

-- Contas-afilhadas tornam-se INSTITUTION_MEMBER vinculadas à organização
-- do titular que as criou:
UPDATE users m
SET institution_id = i.id, role_institution = 'INSTITUTION_MEMBER'
FROM users o
JOIN institutions i ON i.owner_id = o.id
WHERE m.institution_owner_id = o.id;

-- Perfis legados (colunas display_*) vão para o JSONB:
INSERT INTO user_profiles (user_id, customization)
SELECT id,
       jsonb_strip_nulls(jsonb_build_object(
           'icon', display_icon,
           'name_color', display_color,
           'name_font', display_font))
FROM users
WHERE display_icon IS NOT NULL
   OR display_color IS NOT NULL
   OR display_font IS NOT NULL
ON CONFLICT (user_id) DO NOTHING;

-- ------------------------- 4. limpeza ----------------------------------
ALTER TABLE users DROP COLUMN IF EXISTS institution_owner_id;
ALTER TABLE users DROP COLUMN IF EXISTS display_icon;
ALTER TABLE users DROP COLUMN IF EXISTS display_color;
ALTER TABLE users DROP COLUMN IF EXISTS display_font;
