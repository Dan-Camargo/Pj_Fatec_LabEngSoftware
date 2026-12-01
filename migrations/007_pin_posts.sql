-- Permite que administradores fixem posts no topo da comunidade.
ALTER TABLE posts
    ADD COLUMN IF NOT EXISTS is_pinned BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_posts_pinned_order
    ON posts (is_pinned DESC, id DESC);
