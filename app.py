import secrets
from datetime import timedelta
from functools import wraps
from getpass import getpass

from flask import (
    Flask, abort, flash, redirect, render_template_string,
    request, session, url_for,
)
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import (
    Boolean, Column, Integer, Text, URL,
    create_engine, select, text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, declarative_base
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
    MAX_CONTENT_LENGTH=64 * 1024,
)
CSRFProtect(app)

engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username="hc_admin",
        host="localhost",
        port=5432,
        database="hivecheck",
    ),
    pool_pre_ping=True,
)

Base = declarative_base()

class Subject(Base):
    __tablename__ = "subjects"

    subject_id = Column(Integer, primary_key=True)
    name = Column(Text, nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, nullable=False, default=True)

ACCOUNTS = {
    "student1": {"role": "hc_student1", "kind": "student"},
    "mentor1": {"role": "hc_mentor1", "kind": "mentor"},
    "admin": {"role": "hc_admin", "kind": "admin"},
}

VIEWS = {
    "student_tasks": "Мои задания",
    "student_history": "История моих решений",
    "mentor_tasks": "Решения для проверки",
    "mentor_history": "История моих проверок",
}

ACCESS = {
    "student": ("student_tasks", "student_history"),
    "mentor": ("mentor_tasks", "mentor_history"),
    "admin": ("subjects", "main_log"),
}

PAGE = """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HiveCheck — {{ title }}</title>
<style>
body { margin:0; background:#f5f6f8; color:#202632;
       font:16px Arial,sans-serif; }
main { max-width:1400px; margin:35px auto; padding:0 24px; }
header { display:flex; align-items:center; justify-content:space-between;
         gap:20px; flex-wrap:wrap; }
h1 { margin:0; } h2 { margin-top:30px; }
.card { background:white; border:1px solid #e1e4e8;
        border-radius:14px; padding:24px; margin-top:20px; }
nav { display:flex; gap:12px; flex-wrap:wrap; margin:24px 0; }
a { color:#775000; }
nav a,button { padding:10px 16px; background:#ffd66b; color:#242424;
              border:0; border-radius:8px; text-decoration:none;
              cursor:pointer; font:inherit; }
input,textarea { box-sizing:border-box; display:block; width:100%;
                 padding:11px; margin:8px 0 16px; border:1px solid #bbb;
                 border-radius:7px; font:inherit; }
.login { max-width:420px; margin:60px auto; }
.scroll { overflow-x:auto; }
table { border-collapse:collapse; width:100%; font-size:14px; }
th,td { border:1px solid #ddd; padding:10px; text-align:left;
        vertical-align:top; max-width:400px; overflow-wrap:anywhere; }
th { background:#fff3cf; }
.message { padding:14px; background:#fff0bf; border-radius:8px;
           margin:12px 0; }
.muted { color:#667085; }
.actions { display:flex; gap:10px; align-items:center; }
.actions form { margin:0; }
.danger { background:#ffe0df; }
</style>
</head>
<body><main>
<header>
<h1>HiveCheck</h1>
{% if account %}
<div class="actions">
<span>{{ session['login'] }} · {{ account['role'] }}</span>
<form method="post" action="{{ url_for('logout') }}">
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
<button>Выйти</button>
</form>
</div>
{% endif %}
</header>

{% for message in get_flashed_messages() %}
<div class="message">{{ message }}</div>
{% endfor %}

{% if not account %}
<div class="card login">
<h2>Вход в систему</h2>
<form method="post" action="{{ url_for('login') }}">
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
<label>Логин</label>
<input name="login" required autocomplete="username">
<label>Пароль</label>
<input name="password" type="password" required
       autocomplete="current-password">
<button>Войти</button>
</form>
</div>
{% else %}
<nav>
{% for name in allowed %}
<a href="{{ url_for('table_page', name=name) }}">
{{ labels.get(name, name) }}
</a>
{% endfor %}
</nav>
<h2>{{ title }}</h2>
{% if name == 'subjects' %}
<div class="card">
<h3>{{ 'Изменение предмета' if edit else 'Добавление предмета' }}</h3>
<form method="post" action="{{ url_for('save_subject') }}">
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
{% if edit %}
<input type="hidden" name="subject_id" value="{{ edit.subject_id }}">
{% endif %}
<label>Название</label>
<input name="name" maxlength="200" required
       value="{{ edit.name if edit else '' }}">
<label>Описание</label>
<textarea name="description" maxlength="2000">{{ edit.description or '' if edit else '' }}</textarea>
<button>Сохранить</button>
</form>
</div>
{% endif %}
<div class="card scroll">
{% if rows %}
<table>
<thead><tr>
{% for column in columns %}<th>{{ column }}</th>{% endfor %}
{% if name == 'subjects' %}<th>Действия</th>{% endif %}
</tr></thead>
<tbody>
{% for row in rows %}
<tr>
{% for column in columns %}
<td>{{ row[column] if row[column] is not none else '—' }}</td>
{% endfor %}
{% if name == 'subjects' %}
<td><div class="actions">
<a href="{{ url_for('table_page', name='subjects', edit=row.subject_id) }}">
Изменить</a>
<form method="post"
      action="{{ url_for('delete_subject', subject_id=row.subject_id) }}">
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
<button class="danger">Удалить</button>
</form>
</div></td>
{% endif %}
</tr>
{% endfor %}
</tbody></table>
{% else %}
<p>Нет доступных записей.</p>
{% endif %}
</div>
<p class="muted">Показано записей: {{ rows|length }}.
Максимум на странице — 200.</p>
{% endif %}
</main></body></html>
"""

def current_account():
    return ACCOUNTS.get(session.get("login"))

def require_login(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if current_account() is None:
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper

def require_admin():
    account = current_account()
    if account is None or account["kind"] != "admin":
        abort(403)

def apply_role(conn, account):
    # Роль берём только из серверного списка, не из формы.
    role = account["role"]
    if role not in {item["role"] for item in ACCOUNTS.values()}:
        abort(403)
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))

def render_page(title, **kwargs):
    account = current_account()
    labels = {
        **VIEWS,
        "subjects": "Учебные предметы",
        "main_log": "Журнал операций",
    }
    return render_template_string(
        PAGE,
        title=title,
        account=account,
        allowed=ACCESS[account["kind"]] if account else (),
        labels=labels,
        **kwargs,
    )

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        account = ACCOUNTS.get(username)

        # Проверяем хеш и для неизвестного логина.
        stored_hash = account["password_hash"] if account else DUMMY_HASH
        valid = check_password_hash(stored_hash, password)

        if account and valid:
            session.clear()
            session["login"] = username
            session.permanent = True
            return redirect(url_for("home"))

        flash("Неверный логин или пароль.")

    return render_page("Вход")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.get("/")
@require_login
def home():
    account = current_account()
    return redirect(
        url_for("table_page", name=ACCESS[account["kind"]][0])
    )

@app.get("/table/<name>")
@require_login
def table_page(name):
    account = current_account()

    if name not in ACCESS[account["kind"]]:
        abort(403)

    edit = None
    with engine.begin() as conn:
        apply_role(conn, account)

        if name == "subjects":
            result = conn.execute(
                select(Subject).order_by(Subject.subject_id).limit(200)
            )
        elif name == "main_log":
            result = conn.execute(text(
                "SELECT * FROM public.main_log "
                "ORDER BY log_id DESC LIMIT 200"
            ))
        else:
            # Имя прошло проверку по ACCESS и VIEWS.
            if name not in VIEWS:
                abort(403)
            result = conn.execute(text(
                f'SELECT * FROM public."{name}" LIMIT 200'
            ))

        columns = list(result.keys())
        rows = [dict(row) for row in result.mappings()]

        if name == "subjects" and request.args.get("edit"):
            subject_id = request.args.get("edit", type=int)
            if subject_id is None:
                abort(400)
            edit = conn.execute(
                select(Subject).where(Subject.subject_id == subject_id)
            ).mappings().first()
            if edit is None:
                abort(404)

    return render_page(
        VIEWS.get(name, {
            "subjects": "Учебные предметы",
            "main_log": "Журнал операций",
        }.get(name)),
        name=name, rows=rows, columns=columns, edit=edit,
    )

@app.post("/subjects/save")
@require_login
def save_subject():
    require_admin()
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()

    if not name or len(name) > 200 or len(description) > 2000:
        flash("Проверь название и длину описания.")
        return redirect(url_for("table_page", name="subjects"))

    raw_id = request.form.get("subject_id")
    subject_id = request.form.get("subject_id", type=int)
    if raw_id is not None and subject_id is None:
        abort(400)

    with engine.begin() as conn:
        apply_role(conn, current_account())
        with Session(bind=conn) as db:
            if subject_id is None:
                subject = Subject(name=name, description=description)
                db.add(subject)
            else:
                subject = db.get(Subject, subject_id)
                if subject is None:
                    abort(404)
                subject.name = name
                subject.description = description
            db.flush()

    flash("Предмет сохранён. Операция записана триггером в журнал.")
    return redirect(url_for("table_page", name="subjects"))

@app.post("/subjects/<int:subject_id>/delete")
@require_login
def delete_subject(subject_id):
    require_admin()
    with engine.begin() as conn:
        apply_role(conn, current_account())
        with Session(bind=conn) as db:
            subject = db.get(Subject, subject_id)
            if subject is None:
                abort(404)
            db.delete(subject)
            db.flush()

    flash("Предмет удалён. Операция записана триггером в журнал.")
    return redirect(url_for("table_page", name="subjects"))

@app.errorhandler(SQLAlchemyError)
def database_error(error):
    app.logger.error("Ошибка БД: %s", type(error).__name__)
    return (
        "Операция не выполнена. Возможные причины: недостаточно прав, "
        "повторяющееся название предмета, связи с другими записями "
        "или недоступность базы. Изменения отменены. "
        '<a href="/">Вернуться</a>',
        400,
    )

@app.errorhandler(403)
def forbidden(error):
    return 'Доступ запрещён. <a href="/">Вернуться</a>', 403

DUMMY_HASH = generate_password_hash(secrets.token_hex(24))

if __name__ == "__main__":
    print("Задай пароли для входа в учебное приложение.")
    print("Ввод пароля в терминале не отображается.")
    for username, account in ACCOUNTS.items():
        while True:
            password = getpass(f"Новый пароль для {username} (от 8 символов): ")
            if len(password) >= 8:
                account["password_hash"] = generate_password_hash(password)
                break
            print("Нужно минимум 8 символов.")

    app.run(host="127.0.0.1", port=5001, debug=False)
