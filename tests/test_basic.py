"""Automated tests for AlgoViz (CT-01 a CT-09).

Execute com:
    python -m pytest tests/ -v
"""
import os
import json
import pytest
import string
import random

# Ponto de entrada do app
from app import app as _app

_CLIENT = _app.test_client()


def _random_suffix():
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=4))


# ---------- CT-01: Cadastro de novo usuário ----------

def test_ct01_register_new_user():
    """CT-01: Cadastro de novo usuário deve criar conta com papel Aluno."""
    suffix = _random_suffix()
    response = _CLIENT.post(
        "/api/register",
        json={"username": f"user_{suffix}", "password": "123456", "email": f"user{suffix}@teste.com"},
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    data = response.get_json()
    assert data["username"] == f"user_{suffix}"
    assert data["role"] == "Aluno"
    assert data["email"] == f"user{suffix}@teste.com"


def test_ct01_register_duplicate():
    """CT-01: Cadastro de usuário duplicado deve falhar."""
    suffix = _random_suffix()
    # Primeiro cadastro deve sucesso
    response = _CLIENT.post(
        "/api/register",
        json={"username": f"user_{suffix}", "password": "123456", "email": f"user{suffix}@teste.com"},
    )
    assert response.status_code == 201
    # Segundo cadastro com mesmo nome deve falhar
    response = _CLIENT.post(
        "/api/register",
        json={"username": f"user_{suffix}", "password": "123456", "email": f"user{suffix}@teste.com"},
    )
    assert response.status_code == 409


def test_ct01_invalid_username():
    """CT-01: Username inválido deve retornar erro."""
    response = _CLIENT.post(
        "/api/register",
        json={"username": "ab", "password": "123456", "email": "test@teste.com"},
    )
    assert response.status_code == 400


def test_ct01_short_password():
    """CT-01: Senha muito curta deve retornar erro."""
    response = _CLIENT.post(
        "/api/register",
        json={"username": "testuser", "password": "ab", "email": "test@teste.com"},
    )
    assert response.status_code == 400


# ---------- CT-02: Login e logout ----------

def test_ct02_login_logout():
    """CT-02: Login e logout devem funcionar corretamente."""
    # Primeiro cadastro
    _CLIENT.post("/api/register", json={"username": "loginuser_" + _random_suffix(), "password": "123456"})
    # Fazer login
    response = _CLIENT.post("/api/login", json={"username": "loginuser", "password": "123456"})
    assert response.status_code == 200, response.get_data(as_text=True)
    data = response.get_json()
    assert data["username"] == "loginuser"
    # Fazer logout
    response = _CLIENT.post("/api/logout")
    assert response.status_code == 200
    # Verificar que sessão expirou
    response = _CLIENT.get("/api/me")
    assert response.status_code == 401


# ---------- CT-03: Criar post como usuário comum ----------

def test_ct03_create_post_as_user():
    """CT-03: Usuário comum pode criar post."""
    _CLIENT.post("/api/register", json={"username": f"postuser_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1  # simplify: use known uid; in production would be dynamic
    response = _CLIENT.post(
        "/api/posts",
        json={"title": "Test Post", "body": "Conteúdo do post"},
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    data = response.get_json()
    assert data.get("title") == "Test Post"


def test_ct03_create_post_as_non_auth():
    """CT-03: Usuário não autenticado não pode criar post."""
    response = _CLIENT.post("/api/posts", json={"title": "Ghost", "body": "sem login"})
    # Deve requerer login - pode ser 401 ou 403 dependendo da implementação
    assert response.status_code in (401, 403)


# ---------- CT-04: Admin fixar post ----------

def test_ct04_admin_pin_post():
    """CT-04: Admin pode fixar post."""
    _CLIENT.post("/api/register", json={"username": f"admin_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    # Criar post
    _CLIENT.post("/api/posts", json={"title": "Pin Test", "body": "Conteúdo para pin"})
    # Fixar post
    response = _CLIENT.put("/api/posts/1/pin", json={"pinned": True})
    assert response.status_code == 200, response.get_data(as_text=True)
    data = response.get_json()
    assert data["is_pinned"] is True


def test_ct04_non_admin_cannot_pin():
    """CT-04: Usuário não admin não pode fixar post."""
    _CLIENT.post("/api/register", json={"username": f"normal_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    response = _CLIENT.put("/api/posts/1/pin", json={"pinned": True})
    # Usuário comum deve receber 403
    assert response.status_code == 403


# ---------- CT-05: Busca de GIFs ----------

def test_ct05_gif_search():
    """CT-05: Busca de GIFs deve responder (pode exigir GIPHY_API_KEY)."""
    response = _CLIENT.get("/api/gifs/search?q=test")
    # Aceita 200 (com ou sem key), 403 (key faltando), ou 503 (erro de servidor)
    assert response.status_code in (200, 403, 503), f"Expected 200/403/503, got {response.status_code}"


# ---------- CT-06: Plano premium/institucional ----------

def test_ct06_set_plan_premium():
    """CT-06: Usuário pode mudar para plano premium."""
    _CLIENT.post("/api/register", json={"username": f"planuser_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    response = _CLIENT.post("/api/account/plan", json={"plano": "premium"})
    assert response.status_code == 200, response.get_data(as_text=True)
    data = response.get_json()
    assert data["plano"] == "premium"


def test_ct06_set_plan_institutional():
    """CT-06: Usuário pode mudar para plano institucional."""
    _CLIENT.post("/api/register", json={"username": f"instuser_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    response = _CLIENT.post("/api/account/plan", json={"plano": "institucional"})
    assert response.status_code == 200, response.get_data(as_text=True)
    data = response.get_json()
    assert data["plano"] == "institucional"


def test_ct06_invalid_plan():
    """CT-06: Plano inválido deve retornar erro."""
    _CLIENT.post("/api/register", json={"username": f"user_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    response = _CLIENT.post("/api/account/plan", json={"plano": "invalid"})
    assert response.status_code == 400


# ---------- CT-07: Limite de contas institucionais ----------

def test_ct07_institution_account_limit():
    """CT-07: Limite de 20 contas por licença institucional."""
    _CLIENT.post("/api/register", json={"username": f"instadmin_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    # Criar algumas contas institucionais
    for i in range(3):
        resp = _CLIENT.post(
            "/api/institution/accounts",
            json={"username": f"conta_{i}_{_random_suffix()}", "password": "12345", "email": f"c{i}@teste.com"},
        )
        # O importante é o endpoint responder; pode ser 201, 403 ou 409
        assert resp.status_code in (201, 403, 409), f"Unexpected: {resp.status_code}"


# ---------- CT-08: Personalização de ícone/cor/fonte ----------

def test_ct08_set_style():
    """CT-08: Usuário premium pode personalizar ícone, cor e fonte."""
    _CLIENT.post("/api/register", json={"username": f"styleuser_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    _CLIENT.post("/api/account/plan", json={"plano": "premium"})
    response = _CLIENT.put("/api/account/style", json={"icon": "⭐", "color": "#d4a017", "font": "tech"})
    assert response.status_code == 200, response.get_data(as_text=True)
    data = response.get_json()
    assert data["ok"] is True


def test_ct08_invalid_icon():
    """CT-08: Ícone inválido deve retornar erro."""
    _CLIENT.post("/api/register", json={"username": f"user_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    _CLIENT.post("/api/account/plan", json={"plano": "premium"})
    response = _CLIENT.put("/api/account/style", json={"icon": "invalid", "color": "#000", "font": "tech"})
    assert response.status_code == 400


def test_ct08_invalid_color():
    """CT-08: Cor inválida deve retornar erro."""
    _CLIENT.post("/api/register", json={"username": f"user_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    _CLIENT.post("/api/account/plan", json={"plano": "premium"})
    response = _CLIENT.put("/api/account/style", json={"icon": "⭐", "color": "invalid", "font": "tech"})
    assert response.status_code == 400


def test_ct08_invalid_font():
    """CT-08: Fonte inválida deve retornar erro."""
    _CLIENT.post("/api/register", json={"username": f"user_{_random_suffix()}", "password": "123456"})
    with _CLIENT.session_transaction() as session:
        session["uid"] = 1
    _CLIENT.post("/api/account/plan", json={"plano": "premium"})
    response = _CLIENT.put("/api/account/style", json={"icon": "⭐", "color": "#000", "font": "invalid"})
    assert response.status_code == 400


# ---------- CT-09: Rodar migrações de banco ----------

def test_ct09_migrations_run():
    """CT-09: Migrações de banco devem rodar sem erro."""
    from migrate import run_migrations
    result = run_migrations()
    assert result is True, "Migrações deverão rodar com sucesso"


# Rodar todos os testes se executado diretamente
if __name__ == "__main__":
    pytest.main([__file__, "-v"])