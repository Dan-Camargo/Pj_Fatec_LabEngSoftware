import os
import re
import psycopg2
from flask import Blueprint, request, jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

auth_bp = Blueprint("tela_login", __name__)

USERNAME_RE = re.compile(r"[A-Za-z0-9_]{3,30}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")

# Modelo B2C Freemium (pacote final, doc 2.1.7/2.3.1): todas as contas nascem
# 'free'; 'premium' e 'institucional' têm os mesmos benefícios. A "transação"
# é simulada — nenhum gateway de pagamento real está envolvido.
PLANOS = ("free", "premium", "institucional")
PLANOS_PAGOS = ("premium", "institucional")
ICONES = ("✨", "👑", "⭐", "🚀", "🐠", "💎", "🔥", "🌟", "🎓", "🧠", "🦈", "🐙")
FONTES = ("arredondada", "classica", "tech")
MAX_SEATS = 20  # contas vinculadas por licença institucional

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
            "SELECT id, username, email, role, plan, institution_owner_id,"
            " display_icon, display_color, display_font"
            " FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
    if not row:
        return None
    return {"id": row[0], "username": row[1], "email": row[2], "role": row[3],
            "plan": row[4], "inst_owner": row[5],
            "icon": row[6], "color": row[7], "font": row[8]}


@auth_bp.post("/api/login")
def api_login():
    data = request.get_json(force=True, silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return jsonify(error="Informe usuário e senha."), 400
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, email, password_hash, role, plan"
            " FROM users WHERE username = %s",
            (username,))
        row = cur.fetchone()
    if row is None or not check_password_hash(row[3], password):
        return jsonify(error="Usuário ou senha incorretos."), 401
    session.clear()
    session["uid"] = row[0]
    return jsonify(id=row[0], username=row[1], email=row[2], role=row[4],
                   plan=row[5])


@auth_bp.post("/api/register")
def api_register():
    """RF-09: criação de conta. Toda conta nasce no plano 'free' e já
    autentica a sessão ao final (CT-06)."""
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
                " RETURNING id, username, email, role, plan",
                (username, generate_password_hash(password), email or None),
            )
            row = cur.fetchone()
    except psycopg2.errors.UniqueViolation:
        return jsonify(error="Nome de usuário ou e-mail já cadastrados."), 409
    session.clear()
    session["uid"] = row[0]
    return jsonify(id=row[0], username=row[1], email=row[2], role=row[3],
                   plan=row[4]), 201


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


# --------------------- plano (freemium simulado) ---------------------------

@auth_bp.post("/api/account/plan")
def api_set_plan():
    """'Transação' simulada: muda o plano do próprio usuário.

    Aceita 'premium'/'institucional' (contratação) ou 'free' (cancelamento).
    Contas vinculadas a uma licença institucional não se autogeren — quem
    gerencia é o titular. Cancelar a licença libera também as contas-afilhadas.
    """
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    data = request.get_json(force=True, silent=True) or {}
    plano = str(data.get("plano", "")).strip()
    if plano not in PLANOS:
        return jsonify(error="Plano inválido."), 400
    with get_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT plan, institution_owner_id FROM users WHERE id = %s",
                    (uid,))
        row = cur.fetchone()
        if row is None:
            return jsonify(error="Conta não encontrada."), 404
        atual, dono = row
        if dono is not None and plano != atual:
            return jsonify(error="Esta conta pertence a uma licença institucional;"
                                 " apenas o titular pode gerenciá-la."), 403
        if atual == plano:
            return jsonify(error=f"Você já está no plano {plano}."), 409
        if atual == "institucional" and dono is None and plano == "free":
            # cancelamento do titular: contas-afilhadas voltam a 'free'
            cur.execute(
                "UPDATE users SET plan='free', plan_since=NULL,"
                " display_icon=NULL, display_color=NULL, display_font=NULL"
                " WHERE institution_owner_id = %s", (uid,))
        if plano == "free":
            cur.execute(
                "UPDATE users SET plan='free', plan_since=NULL,"
                " display_icon=NULL, display_color=NULL, display_font=NULL"
                " WHERE id = %s", (uid,))
        else:
            cur.execute(
                "UPDATE users SET plan=%s, plan_since=now() WHERE id = %s",
                (plano, uid))
    return jsonify(ok=True, plano=plano)


@auth_bp.route("/api/account/style", methods=["PUT"])
def api_set_style():
    """Personalização Premium: ícone, cor e fonte exibidos com o nome."""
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
    with get_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT plan FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
        if row is None:
            return jsonify(error="Conta não encontrada."), 404
        if row[0] not in PLANOS_PAGOS:
            return jsonify(error="A personalização é exclusiva do plano Premium."), 403
        cur.execute(
            "UPDATE users SET display_icon=%s, display_color=%s,"
            " display_font=%s WHERE id = %s",
            (icon or None, color or None, font or None, uid))
    return jsonify(ok=True)


# ----------------- licença institucional (contas afilhadas) ----------------

def _inst_owner_id(cur, uid):
    """Devolve o id do usuário se ele é TITULAR de licença institucional."""
    cur.execute("SELECT plan, institution_owner_id FROM users WHERE id = %s",
                (uid,))
    row = cur.fetchone()
    if row is None or row[0] != "institucional" or row[1] is not None:
        return None
    return uid


@auth_bp.get("/api/institution/accounts")
def api_inst_list():
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    with get_db() as conn, conn.cursor() as cur:
        if _inst_owner_id(cur, uid) is None:
            return jsonify(error="Apenas o titular da licença institucional"
                                 " pode gerenciar as contas."), 403
        cur.execute(
            "SELECT id, username, email, created_at FROM users"
            " WHERE institution_owner_id = %s ORDER BY id", (uid,))
        rows = cur.fetchall()
    return jsonify(contas=[{"id": r[0], "username": r[1], "email": r[2],
                            "created_at": r[3].isoformat()} for r in rows])


@auth_bp.post("/api/institution/accounts")
def api_inst_create():
    """Titular cria conta-afilhada já no plano 'institucional'."""
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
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
    with get_db() as conn, conn.cursor() as cur:
        if _inst_owner_id(cur, uid) is None:
            return jsonify(error="Apenas o titular da licença institucional"
                                 " pode criar contas."), 403
        cur.execute("SELECT count(*) FROM users WHERE institution_owner_id = %s",
                    (uid,))
        if cur.fetchone()[0] >= MAX_SEATS:
            return jsonify(error=f"Limite de {MAX_SEATS} contas da licença"
                                 " foi atingido."), 409
        try:
            cur.execute(
                "INSERT INTO users (username, password_hash, email, role,"
                " plan, institution_owner_id)"
                " VALUES (%s,%s,%s,'Aluno','institucional',%s) RETURNING id",
                (username, generate_password_hash(password), email or None, uid))
            nid = cur.fetchone()[0]
        except psycopg2.errors.UniqueViolation:
            return jsonify(error="Nome de usuário ou e-mail já cadastrados."), 409
    return jsonify(id=nid, username=username, plan="institucional"), 201


@auth_bp.route("/api/institution/accounts/<int:acc_id>", methods=["DELETE"])
def api_inst_delete(acc_id):
    """Titular remove conta-afilhada da própria licença."""
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Faça login para continuar."), 401
    with get_db() as conn, conn.cursor() as cur:
        if _inst_owner_id(cur, uid) is None:
            return jsonify(error="Apenas o titular da licença institucional"
                                 " pode remover contas."), 403
        cur.execute("UPDATE runs SET user_id = NULL WHERE user_id = %s", (acc_id,))
        cur.execute("DELETE FROM datasets WHERE user_id = %s", (acc_id,))
        cur.execute("UPDATE professor SET login_id = NULL WHERE login_id = %s",
                    (acc_id,))
        cur.execute("DELETE FROM users WHERE id = %s AND institution_owner_id = %s",
                    (acc_id, uid))
        if cur.rowcount == 0:
            return jsonify(error="Conta não encontrada nesta licença."), 404
    return jsonify(ok=True)
