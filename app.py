"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from pwdlib import PasswordHash
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from db_create import initialize_database
import secrets

HERE = Path(__file__).resolve().parent
password_hash = PasswordHash.recommended()


@contextmanager
def connect(request):
    """Use with connect(request) as db to save changes and close the connection."""
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_app(database_path="social.db"):
    # Initialization waits until the server or TestClient starts this app.
    # Importing this module does not open the normal database.
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)

        with sqlite3.connect(app.state.database_path) as db:
            columns = db.execute("PRAGMA table_info(messages)").fetchall()

            if 'edited' not in [column[1] for column in columns]:
                db.execute("""
                    ALTER TABLE messages
                    ADD COLUMN edited INTEGER DEFAULT 0
                """)

            columns = db.execute("PRAGMA table_info(users)").fetchall()

            if 'bio' not in [column[1] for column in columns]:
                db.execute("""
                    ALTER TABLE users
                    ADD COLUMN bio TEXT DEFAULT ''
                """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS replies (
                    id INTEGER PRIMARY KEY,
                    message_id INTEGER NOT NULL REFERENCES messages(id),
                    sender_id INTEGER NOT NULL REFERENCES users(id),
                    reply TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL DEFAULT current_timestamp
                )
            """)
        yield

    app = FastAPI(lifespan=lifespan)
    sessions = {}
    app.state.database_path = Path(database_path).resolve()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")

    @app.get("/health")
    def health():
        return {"status": "ready"}

    # Add the five HTML routes here, before return app.
    # Use connect(request) whenever a route needs the database.
    # Use templates.TemplateResponse to render your HTML files.

    @app.get('/login', response_class=HTMLResponse)
    def login(request: Request):
        return templates.TemplateResponse(
            request=request, name='login.html', context={})

    @app.post('/login', response_class=HTMLResponse)
    def login_post(request: Request, username: str = Form(...),
                   password: str = Form(...)):

        with connect(request) as db:
            user = db.execute(
                'SELECT id, password FROM users WHERE username = ?',
                [username]
            ).fetchone()

        if (user is None or
                not user['password'].startswith('$argon2') or
                not password_hash.verify(password, user['password'])):
            return templates.TemplateResponse(
                request=request, name='login.html',
                context={'error': 'Incorrect username or password.'})

        session_id = secrets.token_urlsafe(32)
        sessions[session_id] = user['id']

        response = RedirectResponse(url='/', status_code=303)
        response.set_cookie('session_id', session_id, httponly=True,
                            samesite='lax')
        return response

    @app.get('/logout')
    def logout(request: Request):
        session_id = request.cookies.get('session_id')
        sessions.pop(session_id, None)

        response = RedirectResponse(url='/', status_code=303)
        response.delete_cookie('session_id')
        return response

    @app.get('/create_message', response_class=HTMLResponse)
    def create_message(request: Request):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        if user_id is None:
            return RedirectResponse(url='/login', status_code=303)

        return templates.TemplateResponse(
            request=request, name='create_message.html',
            context={'user_id': user_id})

    @app.post('/create_message')
    def create_message_post(request: Request, message: str = Form(...)):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        if user_id is None:
            return RedirectResponse(url='/login', status_code=303)

        if not message.strip():
            return templates.TemplateResponse(
                request=request, name='create_message.html',
                context={'error': 'Please enter a message.',
                         'user_id': user_id})

        with connect(request) as db:
            db.execute(
                'INSERT INTO messages (sender_id, message) VALUES (?, ?)',
                [user_id, message]
            )

        return RedirectResponse(url='/', status_code=303)

    @app.get('/create_user', response_class=HTMLResponse)
    def create_user(request: Request):
        return templates.TemplateResponse(
            request=request, name='create_user.html', context={})

    @app.post('/create_user', response_class=HTMLResponse)
    def create_user_post(request: Request, username: str = Form(...),
                         password: str = Form(...),
                         confirm: str = Form(...)):

        username = username.strip()

        if not username or not password.strip():
            return templates.TemplateResponse(
                request=request, name='create_user.html',
                context={'error': 'Enter a username and password.'})

        if password != confirm:
            return templates.TemplateResponse(
                request=request, name='create_user.html',
                context={'error': 'Passwords do not match.'})

        with connect(request) as db:
            result = db.execute("""
                INSERT INTO users (username, password)
                VALUES (?, ?)
                ON CONFLICT(username) DO NOTHING
            """, [username, password_hash.hash(password)])

            if result.rowcount == 0:
                return templates.TemplateResponse(
                    request=request, name='create_user.html',
                    context={'error': 'Username is already taken.'})

        return RedirectResponse(url='/login', status_code=303)

    @app.get('/', response_class=HTMLResponse)
    def home(request: Request):
        with connect(request) as db:
            posts = db.execute("""
                SELECT messages.id, messages.message,
                       messages.created_at, messages.sender_id,
                       messages.edited, users.username
                FROM messages
                JOIN users ON messages.sender_id = users.id
                ORDER BY messages.created_at DESC, messages.id DESC
            """).fetchall()

            replies = db.execute("""
                SELECT replies.message_id, replies.reply,
                       replies.created_at, replies.sender_id,
                       users.username
                FROM replies
                JOIN users ON replies.sender_id = users.id
                ORDER BY replies.created_at, replies.id
            """).fetchall()

        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        return templates.TemplateResponse(
            request=request, name='home.html',
            context={'posts': posts, 'user_id': user_id,
                     'replies': replies})

    @app.get('/search', response_class=HTMLResponse)
    def search(request: Request, q: str = ''):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        with connect(request) as db:
            posts = db.execute("""
                SELECT messages.id, messages.message,
                       messages.created_at, messages.edited,
                       users.username
                FROM messages
                JOIN users ON messages.sender_id = users.id
                WHERE messages.message LIKE ?
                ORDER BY messages.created_at DESC, messages.id DESC
            """, ['%' + q + '%']).fetchall()

        return templates.TemplateResponse(
            request=request, name='search.html',
            context={'posts': posts, 'q': q, 'user_id': user_id})

    @app.get('/edit/{message_id}', response_class=HTMLResponse)
    def edit_message(request: Request, message_id: int):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        if user_id is None:
            return RedirectResponse(url='/login', status_code=303)

        with connect(request) as db:
            post = db.execute("""
                SELECT id, message FROM messages
                WHERE id = ? AND sender_id = ?
            """, [message_id, user_id]).fetchone()

        if post is None:
            return RedirectResponse(url='/', status_code=303)

        return templates.TemplateResponse(
            request=request, name='edit_message.html',
            context={'post': post, 'user_id': user_id})

    @app.post('/edit/{message_id}')
    def save_edit(request: Request, message_id: int,
                  message: str = Form(...)):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        if user_id is None:
            return RedirectResponse(url='/login', status_code=303)

        if message.strip():
            with connect(request) as db:
                db.execute("""
                    UPDATE messages
                    SET message = ?, edited = 1
                    WHERE id = ? AND sender_id = ?
                """, [message, message_id, user_id])

        return RedirectResponse(url='/', status_code=303)

    @app.post('/delete/{message_id}')
    def delete_message(request: Request, message_id: int):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        if user_id is None:
            return RedirectResponse(url='/login', status_code=303)
        with connect(request) as db:
            db.execute("""
                DELETE FROM replies
                WHERE message_id IN (
                    SELECT id FROM messages
                    WHERE id = ? AND sender_id = ?
                )
            """, [message_id, user_id])

            db.execute("""
                DELETE FROM messages
                WHERE id = ? AND sender_id = ?
            """, [message_id, user_id])

        return RedirectResponse(url='/', status_code=303)

    @app.get('/profile/{profile_id}', response_class=HTMLResponse)
    def profile(request: Request, profile_id: int):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        with connect(request) as db:
            user = db.execute("""
                SELECT id, username, bio FROM users
                WHERE id = ?
            """, [profile_id]).fetchone()

            if user is None:
                return RedirectResponse(url='/', status_code=303)

            posts = db.execute("""
                SELECT id, message, created_at, edited
                FROM messages
                WHERE sender_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 10
            """, [profile_id]).fetchall()

        return templates.TemplateResponse(
            request=request, name='profile.html',
            context={'user': user, 'posts': posts,
                     'user_id': user_id})

    @app.post('/profile/{profile_id}')
    def update_profile(request: Request, profile_id: int,
                       bio: str = Form('')):
        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        if user_id != profile_id:
            return RedirectResponse(url='/', status_code=303)

        with connect(request) as db:
            db.execute("""
                UPDATE users SET bio = ?
                WHERE id = ?
            """, [bio[:250], user_id])

        return RedirectResponse(
            url=f'/profile/{profile_id}', status_code=303)

    @app.post('/reply/{message_id}')
    def reply(request: Request, message_id: int,
              reply: str = Form(...)):

        session_id = request.cookies.get('session_id')
        user_id = sessions.get(session_id)

        if user_id is None:
            return RedirectResponse(url='/login', status_code=303)

        if reply.strip():
            with connect(request) as db:
                post = db.execute(
                    'SELECT id FROM messages WHERE id = ?',
                    [message_id]
                ).fetchone()

                if post is not None:
                    db.execute("""
                        INSERT INTO replies (message_id, sender_id, reply)
                        VALUES (?, ?, ?)
                    """, [message_id, user_id, reply])

        return RedirectResponse(url='/', status_code=303)
    
    return app


app = create_app()
