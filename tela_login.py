import os
import re
import psycopg2
from flask import Blueprint, request, jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

auth_bp = Blueprint("tela_login", __name__)

USERNAME_RE = re.compile(r"[A-Za-z0-9_]{3,30}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

_db_handler = None


def set_db_handler(fn):
    global _db_handler
    _db_handler = fn


def get_db():
    if _db_handler is not None:
        return _db_handler()
    return psycopg2.connect(
        host=os.environ.get("PGHOST", "127.0.0.1"),
        port=int(os.environ.get("PGPORT", "5432")),
        dbname=os.environ.get("PGDATABASE", "algoviz"),
        user=os.environ.get("PGUSER", "algoviz"),
        password=os.environ.get("PGPASSWORD", "algoviz"),
    )


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, email, role FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
    return {"id": row[0], "username": row[1], "email": row[2],
            "role": row[3]} if row else None


@auth_bp.post("/api/login")
def api_login():
    data = request.get_json(force=True, silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return jsonify(error="Informe usuário e senha."), 400
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, email, password_hash, role FROM users WHERE username = %s",
            (username,))
        row = cur.fetchone()
    if row is None or not check_password_hash(row[3], password):
        return jsonify(error="Usuário ou senha incorretos."), 401
    session.clear()
    session["uid"] = row[0]
    return jsonify(id=row[0], username=row[1], email=row[2], role=row[4])


@auth_bp.post("/api/register")
def api_register():
    """RF-09: criação de conta. Já autentica a sessão ao final (CT-06)."""
    data = request.get_json(force=True, silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    email = str(data.get("email", "")).strip()
    if not USERNAME_RE.fullmatch(username):
        return jsonify(error="Usuário: 3 a 30 caracteres (letras, números e _)."), 400
    if not 4 <= len(password) <= 100:
        return jsonify(error="A senha deve ter entre 4 e 100 caracteres."), 400
    if email and not EMAIL_RE.fullmatch(email):
        return jsonify(error="E-mail inválido."), 400
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (username, password_hash, email, role)"
                " VALUES (%s,%s,%s,'Aluno')"
                " RETURNING id, username, email, role",
                (username, generate_password_hash(password), email or None),
            )
            row = cur.fetchone()
    except psycopg2.errors.UniqueViolation:
        return jsonify(error="Nome de usuário ou e-mail já cadastrados."), 409
    session.clear()
    session["uid"] = row[0]
    return jsonify(id=row[0], username=row[1], email=row[2], role=row[3]), 201


@auth_bp.post("/api/logout")
def api_logout():
    session.clear()
    return jsonify(ok=True)


@auth_bp.get("/api/me")
def api_me():
    return jsonify(user=current_user())


@auth_bp.post("/api/account/password")
def api_account_password():
    """Configuração de conta: troca a senha do usuário logado."""
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    senha_atual = str(data.get("senha_atual", ""))
    nova_senha = str(data.get("nova_senha", ""))
    if len(nova_senha) < 4:
        return jsonify(error="A nova senha deve ter pelo menos 4 caracteres."), 400
    with get_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT password_hash FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
        if row is None or not check_password_hash(row[0], senha_atual):
            return jsonify(error="Senha atual incorreta."), 400
        cur.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s",
            (generate_password_hash(nova_senha), uid))
    return jsonify(ok=True)


@auth_bp.route("/api/account", methods=["DELETE"])
def api_delete_account():
    """Configuração de conta: o usuário exclui a própria conta.

    A senha atual é exigida como prova de identidade. Publicações,
    comentários e curtidas são removidos em cascata (FK ON DELETE CASCADE);
    as execuções viram anônimas (preserva as estatísticas globais de RF-11);
    os conjuntos salvos são apagados. A sessão é encerrada ao final.
    """
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    senha = str(data.get("senha", ""))
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT username, password_hash, role FROM users WHERE id = %s",
            (uid,))
        row = cur.fetchone()
        if row is None:
            return jsonify(error="Conta não encontrada."), 404
        username, password_hash, role = row
        if username == "algoviz":
            return jsonify(
                error="A conta raiz 'algoviz' não pode ser excluída."), 403
        if not check_password_hash(password_hash, senha):
            return jsonify(error="Senha incorreta — exclusão cancelada."), 400
        if role == "Admin":
            cur.execute("SELECT count(*) FROM users WHERE role = 'Admin'")
            if cur.fetchone()[0] <= 1:
                return jsonify(
                    error="Promova outro administrador antes de excluir a última conta de admin."), 400
        cur.execute("UPDATE runs SET user_id = NULL WHERE user_id = %s", (uid,))
        cur.execute("DELETE FROM datasets WHERE user_id = %s", (uid,))
        cur.execute(
            "UPDATE professor SET login_id = NULL WHERE login_id = %s", (uid,))
        cur.execute("DELETE FROM users WHERE id = %s", (uid,))
    session.clear()
    return jsonify(ok=True)
