"""Autenticação e papéis — passo 2 da modularização.

Tudo que é "quem entra / quem é admin", movido do app.py monolito sem
mudar 1 comportamento: mesmos paths, métodos, mensagens e status.
Plugado no app fino com app.register_blueprint(auth_bp).
"""

import re

import psycopg2
from psycopg2.extras import Json
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from algoviz.db import current_user, db

auth_bp = Blueprint("auth", __name__)


class ApiError(Exception):
    """Erro de API com status HTTP próprio (401, 403, 404, ...)."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


USERNAME_RE = re.compile(r"[A-Za-z0-9_]{3,30}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")

PLANOS = ("free", "premium", "institucional")
PLANOS_PAGOS = ("premium", "institucional")
ICONES = ("✨", "👑", "⭐", "🚀", "🐠", "💎", "🔥", "🌟", "🎓", "🧠", "🦈", "🐙")
FONTES = ("arredondada", "classica", "tech")
MAX_SEATS = 20


def _validate_credentials(username, password):
    """Valida usuário/senha; levanta ValueError com mensagem amigável."""
    if not USERNAME_RE.fullmatch(username):
        raise ValueError(
            "Usuário: 3 a 30 caracteres (letras, números e _).")
    if not 4 <= len(password) <= 100:
        raise ValueError("A senha deve ter entre 4 e 100 caracteres.")


def _insert_user(username, password, role="Aluno"):
    """Valida credenciais e insere usuário com o papel informado.

    Devolve o id criado e NÃO mexe na sessão — quem decide logar é a rota.
    """
    _validate_credentials(username, password)
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (%s,%s,%s)"
            " RETURNING id",
            (username, generate_password_hash(password), role),
        )
        return cur.fetchone()[0]


def require_login():
    user = current_user()
    if user is None:
        raise ApiError("Faça login para continuar.", 401)
    return user


def require_admin():
    user = require_login()
    if user["role"] != "Admin":
        raise ApiError("Acesso restrito aos administradores.", 403)
    return user


def require_institution_admin():
    """RBAC: apenas o gestor da instituição (plano institucional ativo)."""
    user = require_login()
    if (user.get("role_institution") != "INSTITUTION_ADMIN"
            or not user.get("inst_active")):
        raise ApiError("Acesso restrito ao gestor institucional"
                       " (requer plano institucional ativo).", 403)
    return user


@auth_bp.post("/api/register")
def api_register():
    data = request.get_json(force=True, silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    email = str(data.get("email", "")).strip().lower()
    if email and not EMAIL_RE.fullmatch(email):
        return jsonify(error="E-mail inválido."), 400
    try:
        _validate_credentials(username, password)
        with db() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (username, password_hash, email, role)"
                " VALUES (%s,%s,%s,'Aluno')"
                " RETURNING id, plan",
                (username, generate_password_hash(password), email or None),
            )
            uid, plan = cur.fetchone()
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except psycopg2.errors.UniqueViolation:
        return jsonify(error="Nome de usuário ou e-mail já cadastrados."), 409
    session.clear()
    session["uid"] = uid
    return jsonify(id=uid, username=username, email=email or None,
                   role="Aluno", plan=plan or "free"), 201


@auth_bp.post("/api/login")
def api_login():
    data = request.get_json(force=True, silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return jsonify(error="Informe usuário e senha."), 400
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, email, password_hash, role, plan"
            " FROM users WHERE username=%s", (username,))
        row = cur.fetchone()
    # Mensagem genérica: não revelamos se o usuário existe ou se a senha falhou
    if row is None or not check_password_hash(row[3], password):
        return jsonify(error="Usuário ou senha incorretos."), 401
    session.clear()
    session["uid"] = row[0]
    user = current_user()
    return jsonify(id=user["id"], username=user["username"],
                   email=user["email"], role=user["role"],
                   plan=user["plan"], role_institution=user["role_institution"],
                   institution=user["institution"])


@auth_bp.post("/api/logout")
def api_logout():
    session.clear()
    return jsonify(ok=True)


@auth_bp.get("/api/me")
def api_me():
    return jsonify(user=current_user())


@auth_bp.post("/api/account/plan")
def api_set_plan():
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    plan = str(data.get("plano", "")).strip()
    if plan not in PLANOS:
        return jsonify(error="Plano inválido."), 400
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT plan, role_institution, username FROM users WHERE id = %s",
            (uid,))
        row = cur.fetchone()
        if row is None:
            return jsonify(error="Conta não encontrada."), 404
        current_plan, role_inst, username = row
        current_plan = current_plan or "free"
        if role_inst == "INSTITUTION_MEMBER" and plan != current_plan:
            return jsonify(error="Esta conta pertence a uma instituição;"
                                 " apenas o gestor pode gerenciá-la."), 403
        if current_plan == plan:
            return jsonify(error=f"Você já está no plano {plan}."), 409
        if plan == "free":
            if current_plan == "institucional":
                # encerra a organização e libera os membros (RBAC)
                cur.execute(
                    "UPDATE users SET plan='free', plan_since=NULL,"
                    " role_institution=NULL, institution_id=NULL"
                    " WHERE institution_id = (SELECT institution_id"
                    " FROM users WHERE id = %s)", (uid,))
                cur.execute("DELETE FROM institutions WHERE owner_id = %s",
                            (uid,))
            cur.execute("DELETE FROM user_profiles WHERE user_id = %s", (uid,))
            cur.execute(
                "UPDATE users SET plan='free', plan_since=NULL WHERE id = %s",
                (uid,))
        elif plan == "institucional":
            nome = str(data.get("nome", "")).strip()[:120] \
                or f"Instituição de {username}"
            try:
                cur.execute(
                    "INSERT INTO institutions (nome, owner_id)"
                    " VALUES (%s, %s) RETURNING id", (nome, uid))
                inst_id = cur.fetchone()[0]
            except psycopg2.errors.UniqueViolation:
                return jsonify(error="Você já possui uma instituição."), 409
            cur.execute(
                "UPDATE users SET plan=%s, plan_since=now(),"
                " role_institution='INSTITUTION_ADMIN', institution_id=%s"
                " WHERE id = %s", (plan, inst_id, uid))
        else:
            cur.execute(
                "UPDATE users SET plan=%s, plan_since=now() WHERE id = %s",
                (plan, uid))
    return jsonify(ok=True, plano=plan)


@auth_bp.put("/api/account/style")
def api_set_style():
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    icon = str(data.get("icon", "") or "").strip()
    color = str(data.get("color", "") or "").strip()
    font = str(data.get("font", "") or "").strip()
    if icon and icon not in ICONES:
        return jsonify(error="Ícone não permitido."), 400
    if color and not COLOR_RE.fullmatch(color):
        return jsonify(error="Cor inválida (use #RRGGBB)."), 400
    if font and font not in FONTES:
        return jsonify(error="Fonte inválida."), 400
    with db() as conn, conn.cursor() as cur:
        cur.execute("SELECT plan FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
        if row is None:
            return jsonify(error="Conta não encontrada."), 404
        if (row[0] or "free") not in PLANOS_PAGOS:
            return jsonify(error="A personalização é exclusiva do plano Premium."), 403
        customization = {}
        if icon:
            customization["icon"] = icon
        if color:
            customization["name_color"] = color
        if font:
            customization["name_font"] = font
        cur.execute(
            "INSERT INTO user_profiles (user_id, customization)"
            " VALUES (%s, %s)"
            " ON CONFLICT (user_id) DO UPDATE SET"
            " customization = EXCLUDED.customization, updated_at = now()",
            (uid, Json(customization)))
    return jsonify(ok=True)


@auth_bp.get("/api/institution/accounts")
def api_institution_list():
    admin = require_institution_admin()
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, email, created_at FROM users"
            " WHERE institution_id = %s"
            " AND role_institution = 'INSTITUTION_MEMBER' ORDER BY id",
            (admin["institution_id"],))
        rows = cur.fetchall()
    return jsonify(contas=[{"id": row[0], "username": row[1],
                            "email": row[2], "created_at": row[3].isoformat()}
                           for row in rows],
                   limite=MAX_SEATS,
                   instituicao=admin.get("institution"))


@auth_bp.post("/api/institution/accounts")
def api_institution_create():
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    email = str(data.get("email", "")).strip().lower()
    try:
        _validate_credentials(username, password)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    if email and not EMAIL_RE.fullmatch(email):
        return jsonify(error="E-mail inválido."), 400

    admin = require_institution_admin()
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM users"
                " WHERE institution_id = %s"
                " AND role_institution = 'INSTITUTION_MEMBER'",
                (admin["institution_id"],))
            if cur.fetchone()[0] >= MAX_SEATS:
                return jsonify(error=f"Limite de {MAX_SEATS} contas da licença"
                                     " foi atingido."), 409
            cur.execute(
                "INSERT INTO users (username, password_hash, email, role,"
                " plan, institution_id, role_institution)"
                " VALUES (%s,%s,%s,'Aluno','institucional',%s,'INSTITUTION_MEMBER')"
                " RETURNING id",
                (username, generate_password_hash(password), email or None,
                 admin["institution_id"]))
            account_id = cur.fetchone()[0]
    except psycopg2.errors.UniqueViolation:
        return jsonify(error="Nome de usuário ou e-mail já cadastrados."), 409
    return jsonify(id=account_id, username=username,
                   role_institution="INSTITUTION_MEMBER"), 201


@auth_bp.delete("/api/institution/accounts/<int:account_id>")
def api_institution_delete(account_id):
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    admin = require_institution_admin()
    with db() as conn, conn.cursor() as cur:
        cur.execute("UPDATE runs SET user_id = NULL WHERE user_id = %s",
                    (account_id,))
        cur.execute("DELETE FROM datasets WHERE user_id = %s", (account_id,))
        cur.execute("UPDATE professor SET login_id = NULL WHERE login_id = %s",
                    (account_id,))
        cur.execute(
            "DELETE FROM users WHERE id = %s AND institution_id = %s"
            " AND role_institution = 'INSTITUTION_MEMBER'",
            (account_id, admin["institution_id"]))
        if cur.rowcount == 0:
            return jsonify(error="Conta não encontrada nesta instituição."), 404
    return jsonify(ok=True)


@auth_bp.post("/api/account/password")
def api_account_password():
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    current_password = str(data.get("senha_atual", ""))
    new_password = str(data.get("nova_senha", ""))
    if len(new_password) < 4:
        return jsonify(error="A nova senha deve ter pelo menos 4 caracteres."), 400
    with db() as conn, conn.cursor() as cur:
        cur.execute("SELECT password_hash FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
        if row is None or not check_password_hash(row[0], current_password):
            return jsonify(error="Senha atual incorreta."), 400
        cur.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s",
            (generate_password_hash(new_password), uid))
    return jsonify(ok=True)


@auth_bp.delete("/api/account")
def api_delete_account():
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    password = str(data.get("senha", ""))
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT username, password_hash, role, institution_id,"
            " role_institution FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
        if row is None:
            return jsonify(error="Conta não encontrada."), 404
        username, password_hash, role, inst_id, role_inst = row
        if username == "algoviz":
            return jsonify(
                error="A conta raiz 'algoviz' não pode ser excluída."), 403
        if not check_password_hash(password_hash, password):
            return jsonify(error="Senha incorreta — exclusão cancelada."), 400
        if role == "Admin":
            cur.execute("SELECT count(*) FROM users WHERE role = 'Admin'")
            if cur.fetchone()[0] <= 1:
                return jsonify(
                    error="Promova outro administrador antes de excluir a última conta de admin."), 400
        if role_inst == "INSTITUTION_ADMIN" and inst_id is not None:
            # libera os membros antes de encerrar a organização (cascade)
            cur.execute(
                "UPDATE users SET plan='free', plan_since=NULL,"
                " role_institution=NULL, institution_id=NULL"
                " WHERE institution_id = %s", (inst_id,))
        cur.execute("UPDATE runs SET user_id = NULL WHERE user_id = %s", (uid,))
        cur.execute("DELETE FROM datasets WHERE user_id = %s", (uid,))
        cur.execute(
            "UPDATE professor SET login_id = NULL WHERE login_id = %s", (uid,))
        cur.execute("DELETE FROM users WHERE id = %s", (uid,))
    session.clear()
    return jsonify(ok=True)


# ------------------------------ gestão de admins -------------------------
# São regras sobre papéis, não sobre posts — por isso moram aqui, e não
# na comunidade.


@auth_bp.get("/api/admins")
def api_list_admins():
    require_admin()
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, created_at FROM users"
            " WHERE role = 'Admin' ORDER BY username")
        rows = cur.fetchall()
    return jsonify(admins=[
        {"id": r[0], "username": r[1], "created_at": r[2].isoformat()}
        for r in rows])


@auth_bp.get("/api/users")
def api_search_users():
    require_admin()
    q = str(request.args.get("q", "")).strip()
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, role FROM users"
            " WHERE username ILIKE %s ORDER BY username LIMIT 20",
            ("%" + q + "%",),
        )
        rows = cur.fetchall()
    return jsonify(users=[
        {"id": r[0], "username": r[1], "role": r[2] or "Aluno"} for r in rows])


@auth_bp.post("/api/admins")
def api_create_admin():
    require_admin()
    data = request.get_json(force=True, silent=True) or {}

    user_id = data.get("user_id")
    if user_id is not None:
        # Promove um usuário já existente a Admin.
        if isinstance(user_id, bool):
            raise ValueError("user_id inválido.")
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            raise ValueError("user_id inválido.")
        with db() as conn, conn.cursor() as cur:
            cur.execute("SELECT username, role FROM users WHERE id=%s", (uid,))
            row = cur.fetchone()
            if row is None:
                raise ApiError("Usuário não encontrado.", 404)
            if row[1] == "Admin":
                return jsonify(error="%s já é administrador." % row[0]), 409
            cur.execute("UPDATE users SET role='Admin' WHERE id=%s", (uid,))
        return jsonify(id=uid, username=row[0], role="Admin"), 201

    # Cria uma conta nova de administrador do zero.
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    try:
        uid = _insert_user(username, password, "Admin")
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except psycopg2.errors.UniqueViolation:
        return jsonify(error="Esse nome de usuário já está em uso."), 409
    return jsonify(id=uid, username=username, role="Admin"), 201


@auth_bp.delete("/api/admins/<int:uid>")
def api_demote_admin(uid):
    admin = require_admin()
    with db() as conn, conn.cursor() as cur:
        cur.execute("SELECT username FROM users WHERE id=%s AND role='Admin'",
                    (uid,))
        row = cur.fetchone()
        if row is None:
            raise ApiError("Administrador não encontrado.", 404)
        if uid == admin["id"]:
            raise ApiError("Você não pode remover seu próprio acesso de admin.", 400)
        if row[0] == "algoviz":
            raise ApiError("O admin raiz 'algoviz' não pode ser rebaixado.", 400)
        cur.execute("SELECT count(*) FROM users WHERE role='Admin'")
        if cur.fetchone()[0] <= 1:
            raise ApiError("Não é possível remover o último administrador.", 400)
        cur.execute("UPDATE users SET role='Aluno' WHERE id=%s", (uid,))
    return jsonify(ok=True)
