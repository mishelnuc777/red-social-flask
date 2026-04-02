print("APP INICIANDO...")

import html
import os
import re
import sqlite3
import random

from datetime import datetime, timedelta

from flask import Flask, render_template, request, redirect, flash, session, abort, jsonify
from flask_wtf.csrf import CSRFProtect

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)

@app.context_processor
def inject_globals():
    if "user_id" not in session:
        return {"notif_count": 0}

    db = get_db()

    notif_count = db.execute("""
        SELECT COUNT(*) as total
        FROM notifications
        WHERE user_id=? AND seen=0
    """, (session["user_id"],)).fetchone()["total"]

    return {"notif_count": notif_count}


@app.after_request
def secure_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    return response
app.secret_key = "clave_secreta_enfermeria_123"
app.permanent_session_lifetime = timedelta(minutes=30)

csrf = CSRFProtect(app)

limiter = Limiter(
    get_remote_address,
    app=app,
    storage_uri="memory://",
    default_limits=["200 per day", "50 per hour"]
)

MAX_ATTEMPTS = 5
LOCK_MINUTES = 10

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS



# Configuración de carpetas y seguridad
UPLOAD_FOLDER = 'static/uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.secret_key = "clave_secreta_enfermeria_123"

# --- UTILIDADES ---

def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row  # Permite acceder por nombre de columna
    return conn

def tiempo_relativo(fecha_str):
    try:
        fecha = datetime.strptime(fecha_str, "%Y-%m-%d %H:%M:%S")
        ahora = datetime.now()
        diferencia = ahora - fecha
        seg = diferencia.total_seconds()
        if seg < 60: return f"hace {int(seg)} seg"
        elif seg < 3600: return f"hace {int(seg/60)} min"
        elif seg < 86400: return f"hace {int(seg/3600)} h"
        else: return f"hace {int(seg/86400)} d"
    except:
        return "recientemente"

def generar_datos_anonimos():
    adjetivos = ["Resiliente", "Empático", "Tenaz", "Sereno", "Valiente", "Solidario"]
    sustantivos = ["Enfermero", "Estudiante", "Cuidador", "Sanitario", "Héroe"]
    nombre = f"{random.choice(sustantivos)} {random.choice(adjetivos)} {random.randint(100,999)}"
    avatar = f"https://api.dicebear.com/7.x/identicon/svg?seed={nombre}"
    return nombre, avatar

def obtener_trending():
    db = get_db()
    return db.execute("""
        SELECT tag, COUNT(*) as total
        FROM hashtags
        GROUP BY tag
        ORDER BY total DESC
        LIMIT 5
    """).fetchall()

# --- BASE DE DATOS ---

def crear_tablas():
    db = get_db()

    # =========================
    # HASHTAGS
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS hashtags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tag TEXT UNIQUE
    )
    """)

    # 🔥 RELACIÓN POSTS - HASHTAGS (TE FALTABA)
    db.execute("""
    CREATE TABLE IF NOT EXISTS post_hashtags (
        post_id INTEGER,
        hashtag_id INTEGER
    )
    """)

    # =========================
    # USERS
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        email TEXT UNIQUE,
        password TEXT,
        security_answer TEXT,
        anon_name TEXT,
        avatar_url TEXT,
        bio TEXT DEFAULT 'Estudiante de enfermería listo para ayudar.',
        cover_url TEXT DEFAULT 'https://images.unsplash.com/photo-1505751172107-129334842da2?q=80&w=1000',
        login_attempts INTEGER DEFAULT 0,
        lock_until TEXT
    )
    """)

    # =========================
    # POSTS
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS posts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT,
        user_id INTEGER,
        image_url TEXT,
        fecha TIMESTAMP DEFAULT (datetime('now','localtime'))
    )
    """)

    # =========================
    # LIKES
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS likes(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER,
        user_id INTEGER,
        UNIQUE(post_id, user_id)
    )
    """)

    # =========================
    # COMMENTS
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS comments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT,
        post_id INTEGER,
        user_id INTEGER,
        anon_name TEXT,
        avatar_url TEXT,
        fecha TIMESTAMP DEFAULT (datetime('now','localtime'))
    )
    """)

    # =========================
    # SAVED POSTS
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS saved_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        post_id INTEGER NOT NULL,
        UNIQUE(user_id, post_id)
    )
    """)

    # =========================
    # FOLLOWERS
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS followers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        follower_id INTEGER,
        following_id INTEGER,
        UNIQUE(follower_id, following_id)
    )
    """)

    # =========================
    # NOTIFICATIONS
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS notifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        message TEXT,
        seen INTEGER DEFAULT 0
    )
    """)

    # =========================
    # MESSAGES (CHAT)
    # =========================
    db.execute("""
    CREATE TABLE IF NOT EXISTS messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_id INTEGER,
        receiver_id INTEGER,
        content TEXT,
        fecha TIMESTAMP DEFAULT (datetime('now','localtime')),
        seen INTEGER DEFAULT 0
    )
    """)

    db.commit()



# --- RUTAS PRINCIPALES ---

@app.route("/")
def home():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()

    # =========================
    # POSTS
    # =========================
    posts_raw = db.execute("""
        SELECT posts.*, users.anon_name, users.avatar_url,
        (SELECT COUNT(*) FROM likes WHERE likes.post_id = posts.id) as likes_count,
        (SELECT COUNT(*) FROM comments WHERE comments.post_id = posts.id) as comments_count
        FROM posts
        JOIN users ON posts.user_id = users.id
        ORDER BY posts.fecha DESC
    """).fetchall()

    posts = []
    for row in posts_raw:
        p = dict(row)
        p["fecha_relativa"] = tiempo_relativo(p["fecha"])
        posts.append(p)

    # =========================
    # COMMENTS AGRUPADOS
    # =========================
    comments_raw = db.execute("""
        SELECT * FROM comments
        ORDER BY fecha ASC
    """).fetchall()

    comments_by_post = {}

    for c in comments_raw:
        pid = c["post_id"]
        if pid not in comments_by_post:
            comments_by_post[pid] = []
        comments_by_post[pid].append(c)

    print("COMMENTS RAW:", comments_raw)
    print("COMMENTS BY POST:", comments_by_post)


    # =========================
    # NOTIFICACIONES
    # =========================
    notifications = db.execute("""
        SELECT *
        FROM notifications
        WHERE user_id=?
        ORDER BY id DESC
        LIMIT 5
    """, (session["user_id"],)).fetchall()

    notif_count = db.execute("""
        SELECT COUNT(*) as c
        FROM notifications
        WHERE user_id=? AND seen=0
    """, (session["user_id"],)).fetchone()["c"]

    # =========================
    # EXTRAS
    # =========================
    trending = obtener_trending()

    sugerencias = db.execute("""
        SELECT id, anon_name, avatar_url
        FROM users
        WHERE id != ?
        ORDER BY RANDOM()
        LIMIT 5
    """, (session["user_id"],)).fetchall()

    return render_template(
        "home.html",
        posts=posts,
        comments_by_post=comments_by_post,
        trending=trending,
        sugerencias=sugerencias,
        notifications=notifications,
        notif_count=notif_count
    )



@app.route("/crear_post", methods=["POST"])
def crear_post():
    if 'user_id' not in session:
        return redirect('/login')

    content = html.escape(request.form['content'])
    image = request.files.get('image')
    image_url = None

    if image and image.filename != '' and allowed_file(image.filename):
        filename = secure_filename(f"{datetime.now().timestamp()}_{image.filename}")
        image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        image_url = "/static/uploads/" + filename

    db = get_db()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    db.execute(
        "INSERT INTO posts (user_id, content, image_url, fecha) VALUES (?, ?, ?, ?)",
        (session['user_id'], content, image_url, ahora)
    )

    post_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]

    # HASHTAGS (CORRECTO)
    tags = re.findall(r"#(\w+)", content)

    for tag in tags:
        tag = tag.lower()

        db.execute(
            "INSERT OR IGNORE INTO hashtags (tag) VALUES (?)",
            (tag,)
        )

        hashtag_id = db.execute(
            "SELECT id FROM hashtags WHERE tag=?",
            (tag,)
        ).fetchone()["id"]

        db.execute(
            "INSERT INTO post_hashtags (post_id, hashtag_id) VALUES (?,?)",
            (post_id, hashtag_id)
        )

    db.commit()
    return redirect("/")


# --- INTERACCIONES ---

@app.route("/like/<int:post_id>")
def like(post_id):
    if "user_id" in session:
        db = get_db()
        try:
            db.execute("INSERT INTO likes (post_id, user_id) VALUES (?,?)", (post_id, session["user_id"]))
        except:
            db.execute("DELETE FROM likes WHERE post_id=? AND user_id=?", (post_id, session["user_id"]))
        db.commit()
    return redirect("/")

@app.route("/comentar/<int:post_id>", methods=["POST"])
def comentar(post_id):
    try:
        if "user_id" not in session:
            return {"error": "no session"}, 401

        content = request.form.get("content")

        if not content:
            return {"error": "empty"}, 400

        db = get_db()

        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        db.execute("""
            INSERT INTO comments (content, post_id, user_id, anon_name, avatar_url, fecha) 
            VALUES (?,?,?,?,?,?)
        """, (
            content,
            post_id,
            session["user_id"],
            session.get("anon_name", "anon"),
            session.get("avatar", ""),
            ahora
        ))

        db.commit()

        return {
            "username": session.get("anon_name", "anon"),
            "content": content
        }

    except Exception as e:
        print("ERROR COMENTARIO:", e)
        return {"error": "server error"}, 500

@app.route("/chats")
def chats():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    user_id = session["user_id"]

    conversaciones = db.execute("""
        SELECT DISTINCT u.id, u.anon_name, u.avatar_url
        FROM users u
        JOIN messages m
        ON (u.id = m.sender_id OR u.id = m.receiver_id)
        WHERE (m.sender_id=? OR m.receiver_id=?)
        AND u.id != ?
    """, (user_id, user_id, user_id)).fetchall()

    return render_template(
        "chats.html",
        conversaciones=conversaciones,
    )





# --- PERFIL ---

@app.route("/perfil")
def perfil():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()

    notif_count = db.execute("""
        SELECT COUNT(*) as total
        FROM notifications
        WHERE user_id=? AND seen=0
    """, (session["user_id"],)).fetchone()["total"]

    user = db.execute(
        "SELECT * FROM users WHERE id=?",
        (session["user_id"],)
    ).fetchone()

    # Ver mis propios posts en el perfil
    mis_posts = db.execute(
        "SELECT * FROM posts WHERE user_id=? ORDER BY fecha DESC",
        (session["user_id"],)
    ).fetchall()

    return render_template(
        "perfil.html",
        user=user,
        posts=mis_posts,
        notif_count=notif_count
    )


@app.route("/usuario/<int:user_id>")
def usuario(user_id):
    db = get_db()

    user = db.execute(
        "SELECT * FROM users WHERE id=?",
        (user_id,)
    ).fetchone()

    posts = db.execute("""
        SELECT * FROM posts 
        WHERE user_id=? 
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    seguidores = db.execute("""
        SELECT COUNT(*) as total 
        FROM followers 
        WHERE following_id=?
    """, (user_id,)).fetchone()["total"]

    notif_count = 0
    if "user_id" in session:
        notif_count = db.execute("""
            SELECT COUNT(*) as total
            FROM notifications
            WHERE user_id=? AND seen=0
        """, (session["user_id"],)).fetchone()["total"]

    return render_template(
        "perfil_publico.html",
        user=user,
        posts=posts,
        seguidores=seguidores,
        notif_count=notif_count
    )


@app.route('/actualizar_perfil', methods=['POST'])
def actualizar_perfil():
    if 'user_id' not in session: return redirect('/login')
    bio = request.form.get('bio', '')
    avatar = request.files.get('avatar')
    cover = request.files.get('cover')
    db = get_db()
    if avatar and avatar.filename != '':
        fname = "av_" + secure_filename(f"{session['user_id']}_{avatar.filename}")
        avatar.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
        new_av = "/static/uploads/" + fname
        db.execute("UPDATE users SET avatar_url=? WHERE id=?", (new_av, session['user_id']))
        session['avatar'] = new_av
    if cover and cover.filename != '':
        fname = "cv_" + secure_filename(f"{session['user_id']}_{cover.filename}")
        cover.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
        db.execute("UPDATE users SET cover_url=? WHERE id=?", ("/static/uploads/" + fname, session['user_id']))
    db.execute("UPDATE users SET bio=? WHERE id=?", (bio, session['user_id']))
    db.commit()
    return redirect('/perfil')

# --- AUTENTICACIÓN ---

@limiter.limit("5 per minute")
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()

        # usuario no existe
        if not user:
            flash("Usuario o contraseña incorrectos")
            return redirect("/login")

        # cuenta bloqueada
        if user["lock_until"]:
            lock_time = datetime.strptime(user["lock_until"], "%Y-%m-%d %H:%M:%S")
            if datetime.now() < lock_time:
                flash("Cuenta bloqueada temporalmente")
                return redirect("/login")

        # password incorrecto
        if not check_password_hash(user["password"], password):
            attempts = (user["login_attempts"] or 0) + 1

            if attempts >= MAX_ATTEMPTS:
                lock_until = datetime.now() + datetime.timedelta(minutes=LOCK_MINUTES)

                db.execute("""
                    UPDATE users
                    SET login_attempts=0,
                        lock_until=?
                    WHERE id=?
                """, (lock_until.strftime("%Y-%m-%d %H:%M:%S"), user["id"]))

                db.commit()
                flash("Demasiados intentos. Cuenta bloqueada 10 min")
                return redirect("/login")

            else:
                db.execute("""
                    UPDATE users
                    SET login_attempts=?
                    WHERE id=?
                """, (attempts, user["id"]))

                db.commit()
                flash("Usuario o contraseña incorrectos")
                return redirect("/login")

        # LOGIN CORRECTO
        db.execute("""
            UPDATE users
            SET login_attempts=0,
                lock_until=NULL
            WHERE id=?
        """, (user["id"],))
        db.commit()

        session.permanent = True
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["avatar"] = user["avatar_url"]

        return redirect("/")

    return render_template("login.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"].lower().strip()
        password = request.form["password"]
        security = request.form["security"].lower().strip()

        db = get_db()

        user_exist = db.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()

        if user_exist:
            flash("El correo ya está registrado")
            return redirect("/register")

        hashed = generate_password_hash(password)

        anon_name, avatar = generar_datos_anonimos()

        db.execute("""
            INSERT INTO users 
            (username, email, password, security_answer, anon_name, avatar_url)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (username, email, hashed, security, anon_name, avatar))

        db.commit()

        flash("Cuenta creada correctamente")
        return redirect("/login")

    return render_template("register.html")



@app.route("/recover", methods=["GET","POST"])
def recover():
    if request.method == "POST":
        email = request.form["email"].lower().strip()
        answer = request.form["answer"].lower().strip()
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE lower(email)=?", (email,)).fetchone()
        if user and answer == user["security_answer"].lower().strip():
            return redirect(f"/reset/{user['id']}")
        flash("Datos incorrectos")
    return render_template("recover.html")

@app.route("/reset/<int:user_id>", methods=["GET","POST"])
def reset(user_id):
    if request.method == "POST":
        pw = request.form["password"]
        conf = request.form["confirm"]

        # VALIDACIONES
        if not pw or not conf:
            flash("Debes completar ambos campos")
            return redirect(request.url)

        if len(pw) < 6:
            flash("La contraseña debe tener al menos 6 caracteres")
            return redirect(request.url)

        if pw != conf:
            flash("Las contraseñas no coinciden")
            return redirect(request.url)

        # HASH
        hashed = generate_password_hash(pw)

        # UPDATE DB
        db = get_db()
        db.execute("""
            UPDATE users 
            SET password=?, login_attempts=0, lock_until=NULL 
            WHERE id=?
        """, (hashed, user_id))
        db.commit()

        flash("Contraseña actualizada")
        return redirect("/login")

    return render_template("reset.html")


@app.route("/seguir/<int:user_id>")
def seguir(user_id):
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()

    existe = db.execute("""
        SELECT * FROM followers 
        WHERE follower_id=? AND following_id=?
    """, (session["user_id"], user_id)).fetchone()

    if not existe:
        db.execute("""
            INSERT INTO followers (follower_id, following_id)
            VALUES (?,?)
        """, (session["user_id"], user_id))

        db.execute("""
            INSERT INTO notifications (user_id, message)
            VALUES (?,?)
        """, (user_id, "Alguien comenzó a seguirte"))

        db.commit()

    return redirect("/")

@app.route("/notificaciones")
def notificaciones():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    notifs = db.execute("""
        SELECT * FROM notifications 
        WHERE user_id=? 
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()

    db.execute(
        "UPDATE notifications SET seen=1 WHERE user_id=?",
        (session["user_id"],)
    )
    db.commit()

    return render_template("notificaciones.html", notifs=notifs)

@app.route("/chat/<int:user_id>")
def chat(user_id):
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()

    # marcar notificaciones de mensaje como vistas
    db.execute("""
        UPDATE notifications 
        SET seen=1 
        WHERE user_id=? 
        AND message LIKE 'Tienes un nuevo mensaje%'
    """, (session["user_id"],))

    mensajes = db.execute("""
        SELECT * FROM messages
        WHERE (sender_id=? AND receiver_id=?)
        OR (sender_id=? AND receiver_id=?)
        ORDER BY fecha ASC
    """, (
        session["user_id"], user_id,
        user_id, session["user_id"]
    )).fetchall()

    user = db.execute(
        "SELECT * FROM users WHERE id=?",
        (user_id,)
    ).fetchone()

    # contador notificaciones
    notif_count = db.execute("""
        SELECT COUNT(*) as total
        FROM notifications
        WHERE user_id=? AND seen=0
    """, (session["user_id"],)).fetchone()["total"]

    return render_template(
        "chat.html",
        mensajes=mensajes,
        user=user,
        notif_count=notif_count
    )


@app.route("/enviar_mensaje/<int:user_id>", methods=["POST"])
def enviar_mensaje(user_id):
    if "user_id" not in session:
        return redirect("/login")

    content = request.form.get("content")

    if content:
        db = get_db()

        db.execute("""
            INSERT INTO messages (sender_id, receiver_id, content)
            VALUES (?,?,?)
        """, (session["user_id"], user_id, content))

        # notificación
        db.execute("""
            INSERT INTO notifications (user_id, message)
            VALUES (?,?)
        """, (user_id, "Tienes un nuevo mensaje"))

        db.commit()

    return redirect(f"/chat/{user_id}")

@app.route("/hashtag/<tag>")
def hashtag(tag):
    db = get_db()

    posts = db.execute("""
        SELECT posts.*, users.anon_name, users.avatar_url
        FROM posts
        JOIN hashtags ON hashtags.post_id = posts.id
        JOIN users ON users.id = posts.user_id
        WHERE hashtags.tag=?
        ORDER BY posts.fecha DESC
    """, (tag,)).fetchall()

    return render_template(
        "hashtag.html",
        posts=posts,
        tag=tag
    )

@app.route("/buscar")
def buscar():
    q = request.args.get("q")

    db = get_db()

    usuarios = db.execute("""
        SELECT * FROM users
        WHERE anon_name LIKE ?
    """, (f"%{q}%",)).fetchall()

    posts = db.execute("""
        SELECT posts.*, users.anon_name, users.avatar_url
        FROM posts
        JOIN users ON users.id = posts.user_id
        WHERE posts.content LIKE ?
        ORDER BY posts.fecha DESC
    """, (f"%{q}%",)).fetchall()

    return render_template(
        "buscar.html",
        usuarios=usuarios,
        posts=posts,
        q=q
    )

@app.route("/guardar/<int:post_id>")
def guardar(post_id):
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()

    db.execute("""
        INSERT OR IGNORE INTO saved_posts (user_id, post_id)
        VALUES (?,?)
    """, (session["user_id"], post_id))

    db.commit()

    return redirect("/")


@app.route("/guardados")
def guardados():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()

    posts = db.execute("""
        SELECT posts.*, users.anon_name, users.avatar_url
        FROM saved_posts
        JOIN posts ON posts.id = saved_posts.post_id
        JOIN users ON users.id = posts.user_id
        WHERE saved_posts.user_id=?
        ORDER BY posts.fecha DESC
    """, (session["user_id"],)).fetchall()

    return render_template("guardados.html", posts=posts)

@app.route("/like_ajax/<int:post_id>")
def like_ajax(post_id):
    if "user_id" not in session:
        return {"error": "login"}

    db = get_db()

    # verificar si ya dio like
    like = db.execute("""
        SELECT * FROM likes
        WHERE user_id=? AND post_id=?
    """, (session["user_id"], post_id)).fetchone()

    if like:
        db.execute("""
            DELETE FROM likes
            WHERE user_id=? AND post_id=?
        """, (session["user_id"], post_id))
    else:
        db.execute("""
            INSERT INTO likes (user_id, post_id)
            VALUES (?,?)
        """, (session["user_id"], post_id))

    db.commit()

    count = db.execute("""
        SELECT COUNT(*) as total
        FROM likes
        WHERE post_id=?
    """, (post_id,)).fetchone()["total"]

    return {"likes": count}

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


if __name__ == "__main__":
    app.run(debug=True)

