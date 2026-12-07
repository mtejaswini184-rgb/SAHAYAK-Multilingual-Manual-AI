from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from pydantic import BaseModel
import uuid
import re
import shutil
import os
import hashlib
import secrets
from typing import Optional
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from .services.documents import extract_document, SUPPORTED_EXTENSIONS
from .services.rag import answer_question, index_manual
from .services.translation import TranslationError
from .services.stt import transcribe_audio
from sqlalchemy import create_engine, text as sql_text
from sqlalchemy.orm import sessionmaker
from urllib.parse import quote_plus


# ============================================================
# PATHS
# ============================================================

BASE = Path(__file__).resolve().parents[2]

DATA = BASE / "data"
UPLOADS = DATA / "uploads"
VOICE_UPLOADS = DATA / "voice"
FRONTEND = BASE / "frontend"

UPLOADS.mkdir(parents=True, exist_ok=True)
VOICE_UPLOADS.mkdir(parents=True, exist_ok=True)
DATA.mkdir(exist_ok=True)


# ============================================================
# FASTAPI APP
# ============================================================

app = FastAPI(
    title="Sahayak — Multilingual Manual AI Assistant",
    version="2.0-demo",
)


# ============================================================
# CORS
# ============================================================
# Frontend runs on port 3000.
# Backend runs on port 8000.
# Browser requests between them require CORS permission.

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Backend can also serve the frontend when accessed directly.
app.mount(
    "/static",
    StaticFiles(directory=str(FRONTEND)),
    name="static",
)


# ============================================================
# DATABASE
# ============================================================

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mssql+pyodbc:///?odbc_connect="
    + quote_plus(
        "DRIVER={ODBC Driver 18 for SQL Server};"
        "SERVER=localhost\\SQLEXPRESS;"
        "DATABASE=MultilingualManualAI;"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    ),
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(bind=engine)


# ============================================================
# DEMO SESSIONS
# ============================================================

# Token -> user ID
#
# These sessions are intentionally kept in memory for the
# college/demo version of the project.

SESSIONS: dict[str, int] = {}


# ============================================================
# MODELS
# ============================================================

class AuthRequest(BaseModel):
    email: str
    password: str


# ============================================================
# PASSWORD HELPERS
# ============================================================

def hash_password(
    password: str,
    salt: Optional[bytes] = None,
) -> str:

    salt = salt or secrets.token_bytes(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        120_000,
    )

    return f"{salt.hex()}${digest.hex()}"


def verify_password(
    password: str,
    stored: str,
) -> bool:

    try:
        salt_hex, digest_hex = stored.split("$", 1)

        salt = bytes.fromhex(salt_hex)

        candidate = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            120_000,
        ).hex()

        return secrets.compare_digest(
            candidate,
            digest_hex,
        )

    except Exception:
        return False


# ============================================================
# AUTHENTICATION
# ============================================================

def get_current_user_id(
    authorization: Optional[str] = Header(default=None),
) -> int:

    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Please sign in first.",
        )

    if not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail="Please sign in first.",
        )

    session_token = authorization.split(
        " ",
        1,
    )[1].strip()

    user_id = SESSIONS.get(session_token)

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Your session has expired. Please sign in again.",
        )

    return user_id


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def init_db():

    with engine.begin() as c:

        c.execute(
            sql_text(
                """
                IF OBJECT_ID('dbo.Users','U') IS NULL
                CREATE TABLE dbo.Users(
                    id INT IDENTITY(1,1) PRIMARY KEY,
                    email NVARCHAR(255) NOT NULL UNIQUE,
                    password_hash NVARCHAR(500) NOT NULL,
                    display_name NVARCHAR(150) NULL,
                    role NVARCHAR(80) NOT NULL DEFAULT 'Operator',
                    created_at DATETIME2 DEFAULT SYSUTCDATETIME()
                );

                IF OBJECT_ID('dbo.Manuals','U') IS NULL
                CREATE TABLE dbo.Manuals(
                    id INT IDENTITY(1,1) PRIMARY KEY,
                    title NVARCHAR(255) NOT NULL,
                    filename NVARCHAR(255) NOT NULL,
                    path NVARCHAR(1000) NOT NULL,
                    user_id INT NULL,
                    uploaded_at DATETIME2 DEFAULT SYSUTCDATETIME()
                );

                IF OBJECT_ID('dbo.Conversations','U') IS NULL
                CREATE TABLE dbo.Conversations(
                    id INT IDENTITY(1,1) PRIMARY KEY,
                    manual_id INT NOT NULL,
                    user_id INT NULL,
                    language NVARCHAR(50) NOT NULL,
                    question NVARCHAR(MAX) NOT NULL,
                    answer NVARCHAR(MAX) NOT NULL,
                    source_page INT NULL,
                    created_at DATETIME2 DEFAULT SYSUTCDATETIME(),

                    CONSTRAINT FK_Conversations_Manuals
                        FOREIGN KEY(manual_id)
                        REFERENCES dbo.Manuals(id)
                );

                IF COL_LENGTH('dbo.Manuals','user_id') IS NULL
                    ALTER TABLE dbo.Manuals
                    ADD user_id INT NULL;

                IF COL_LENGTH('dbo.Conversations','user_id') IS NULL
                    ALTER TABLE dbo.Conversations
                    ADD user_id INT NULL;

                IF NOT EXISTS (
                    SELECT 1
                    FROM sys.foreign_keys
                    WHERE name = 'FK_Manuals_Users'
                )
                    ALTER TABLE dbo.Manuals
                    ADD CONSTRAINT FK_Manuals_Users
                    FOREIGN KEY(user_id)
                    REFERENCES dbo.Users(id);

                IF NOT EXISTS (
                    SELECT 1
                    FROM sys.foreign_keys
                    WHERE name = 'FK_Conversations_Users'
                )
                    ALTER TABLE dbo.Conversations
                    ADD CONSTRAINT FK_Conversations_Users
                    FOREIGN KEY(user_id)
                    REFERENCES dbo.Users(id);
                """
            )
        )


init_db()


# ============================================================
# BASIC PAGES
# ============================================================

@app.get("/")
def home():

    return FileResponse(
        FRONTEND / "index.html"
    )


@app.get("/login")
def login_page():

    return FileResponse(
        FRONTEND / "login.html"
    )


# Frontend assets are served directly by FastAPI so the demo can run
# with a single command on another Windows computer.
@app.get("/index.html")
def index_page():
    return FileResponse(FRONTEND / "index.html")


@app.get("/login.html")
def login_html_page():
    return FileResponse(FRONTEND / "login.html")


@app.get("/app.js")
def app_js():
    return FileResponse(FRONTEND / "app.js", media_type="application/javascript")


@app.get("/style.css")
def style_css():
    return FileResponse(FRONTEND / "style.css", media_type="text/css")


@app.get("/login.js")
def login_js():
    return FileResponse(FRONTEND / "login.js", media_type="application/javascript")


@app.get("/login.css")
def login_css():
    return FileResponse(FRONTEND / "login.css", media_type="text/css")


# ============================================================
# HEALTH
# ============================================================

@app.get("/api/health")
def health():

    return {
        "status": "online",
        "mode": "software",
        "hardware": False,
        "ollama": {
            "model": os.getenv("OLLAMA_MODEL", "llama3.2:1b"),
            "base_url": os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        },
    }


# ============================================================
# SYSTEM STATUS
# ============================================================

@app.get("/api/system/status")
def system_status():

    return {
        "status": "online",
        "mode": "software",
        "message": "SAHAYAK is running as a software-only application.",
    }


# ============================================================
# REGISTER
# ============================================================

@app.post("/api/auth/register")
def register(
    payload: AuthRequest,
):

    email = str(
        payload.email
    ).strip().lower()

    password = payload.password

    if not re.match(
        r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        email,
    ):
        raise HTTPException(
            status_code=400,
            detail="Enter a valid email address.",
        )

    if len(password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 6 characters.",
        )

    with engine.connect() as c:

        existing = c.execute(
            sql_text(
                """
                SELECT id
                FROM dbo.Users
                WHERE email=:email
                """
            ),
            {
                "email": email
            },
        ).first()

    if existing:

        raise HTTPException(
            status_code=409,
            detail=(
                "An account with this email already exists. "
                "Sign in instead."
            ),
        )

    display_name = re.sub(
        r"[._-]+",
        " ",
        email.split("@")[0],
    ).title()

    with engine.begin() as c:

        result = c.execute(
            sql_text(
                """
                INSERT INTO dbo.Users(
                    email,
                    password_hash,
                    display_name,
                    role
                )
                OUTPUT INSERTED.id
                VALUES(
                    :email,
                    :password_hash,
                    :display_name,
                    'Operator'
                )
                """
            ),
            {
                "email": email,
                "password_hash": hash_password(password),
                "display_name": display_name,
            },
        )

        user_id = int(
            result.scalar_one()
        )

    session_token = secrets.token_urlsafe(32)

    SESSIONS[session_token] = user_id

    return {
        "ok": True,
        "token": session_token,
        "user": {
            "id": user_id,
            "email": email,
            "name": display_name,
            "role": "Operator",
        },
    }


# ============================================================
# LOGIN
# ============================================================

@app.post("/api/auth/login")
def login(
    payload: AuthRequest,
):

    email = str(
        payload.email
    ).strip().lower()

    if not re.match(
        r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        email,
    ):
        raise HTTPException(
            status_code=400,
            detail="Enter a valid email address.",
        )

    with engine.connect() as c:

        row = c.execute(
            sql_text(
                """
                SELECT
                    id,
                    email,
                    password_hash,
                    display_name,
                    role
                FROM dbo.Users
                WHERE email=:email
                """
            ),
            {
                "email": email
            },
        ).mappings().first()

    if not row:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    if not verify_password(
        payload.password,
        row["password_hash"],
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    session_token = secrets.token_urlsafe(32)

    SESSIONS[session_token] = int(
        row["id"]
    )

    name = (
        row["display_name"]
        or email.split("@")[0].title()
    )

    return {
        "ok": True,
        "token": session_token,
        "user": {
            "id": int(row["id"]),
            "email": row["email"],
            "name": name,
            "role": row["role"],
        },
    }


# ============================================================
# LOGOUT
# ============================================================

@app.post("/api/auth/logout")
def logout(
    authorization: Optional[str] = Header(
        default=None
    ),
):

    if (
        authorization
        and authorization.lower().startswith("bearer ")
    ):

        token = authorization.split(
            " ",
            1,
        )[1].strip()

        SESSIONS.pop(
            token,
            None,
        )

    return {
        "ok": True
    }


# ============================================================
# LIST MANUALS
# ============================================================

@app.get("/api/manuals")
def manuals(
    user_id: int = None,
    authorization: Optional[str] = Header(
        default=None
    ),
):

    current_user = get_current_user_id(
        authorization
    )

    with engine.connect() as c:

        rows = c.execute(
            sql_text(
                """
                SELECT
                    id,
                    title,
                    filename,
                    path,
                    uploaded_at
                FROM dbo.Manuals
                WHERE
                    user_id IS NULL
                    OR user_id=:user_id
                ORDER BY id DESC
                """
            ),
            {
                "user_id": current_user
            },
        ).mappings().all()

    return [
        dict(row)
        for row in rows
    ]


# ============================================================
# UPLOAD MANUAL
# ============================================================

@app.post("/api/manuals/upload")
async def upload_manual(
    file: UploadFile = File(...),
    authorization: Optional[str] = Header(
        default=None
    ),
):

    current_user = get_current_user_id(
        authorization
    )

    original_name = Path(
        file.filename or "manual"
    ).name

    extension = Path(
        original_name
    ).suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:

        return {
            "ok": False,
            "error": (
                "Unsupported file type. "
                "SAHAYAK accepts PDF, DOC, DOCX, and TXT files."
            ),
        }

    manual_uuid = str(
        uuid.uuid4()
    )

    path = (
        UPLOADS
        / f"{manual_uuid}{extension}"
    )

    with path.open("wb") as f:

        shutil.copyfileobj(
            file.file,
            f,
        )

    try:

        pages = extract_document(
            path
        )

    except Exception as exc:

        path.unlink(
            missing_ok=True
        )

        return {
            "ok": False,
            "error": (
                f"Could not read the "
                f"{extension[1:].upper()} file: {exc}"
            ),
        }

    if not pages:

        path.unlink(
            missing_ok=True
        )

        return {
            "ok": False,
            "error": (
                "No readable text was found "
                "in the uploaded file."
            ),
        }

    try:

        with engine.begin() as c:

            result = c.execute(
                sql_text(
                    """
                    INSERT INTO dbo.Manuals(
                        title,
                        filename,
                        path,
                        user_id
                    )
                    OUTPUT INSERTED.id
                    VALUES(
                        :title,
                        :filename,
                        :path,
                        :user_id
                    )
                    """
                ),
                {
                    "title": Path(
                        original_name
                    ).stem,
                    "filename": original_name,
                    "path": str(path),
                    "user_id": current_user,
                },
            )

            sql_id = int(
                result.scalar_one()
            )

        index_manual(
            sql_id,
            pages,
        )

    except Exception as exc:

        # Roll back the metadata row as well as the uploaded file. This avoids
        # leaving a manual in the user's list when indexing did not complete.
        try:
            if "sql_id" in locals():
                with engine.begin() as c:
                    c.execute(sql_text("DELETE FROM dbo.Manuals WHERE id=:id AND user_id=:user_id"),
                              {"id": sql_id, "user_id": current_user})
        except Exception as cleanup_error:
            print(f"[UPLOAD] Could not remove failed manual row: {cleanup_error}")
        path.unlink(missing_ok=True)

        return {
            "ok": False,
            "error": f"Manual indexing failed: {exc}",
        }

    return {
        "ok": True,
        "id": sql_id,
        "filename": original_name,
        "pages": len(pages),
    }


# ============================================================
# CHAT / RAG
# ============================================================

@app.post("/api/chat")
def chat(
    manual_id: int = Form(...),
    question: str = Form(...),
    language: str = Form("English"),
    authorization: Optional[str] = Header(
        default=None
    ),
):

    current_user = get_current_user_id(
        authorization
    )

    question = question.strip()

    if not question:

        return {
            "ok": False,
            "error": "Please enter a question.",
        }

    with engine.connect() as c:

        row = c.execute(
            sql_text(
                """
                SELECT
                    id,
                    filename,
                    path
                FROM dbo.Manuals
                WHERE
                    id=:id
                    AND (
                        user_id IS NULL
                        OR user_id=:user_id
                    )
                """
            ),
            {
                "id": manual_id,
                "user_id": current_user,
            },
        ).mappings().first()

    if not row:

        return {
            "ok": False,
            "error": (
                "Manual not found or not available "
                "to this account."
            ),
        }

    try:

        result = answer_question(
            manual_id,
            question,
            language,
        )

    except (
        TranslationError,
        RuntimeError,
    ) as exc:

        return {
            "ok": False,
            "error": str(exc),
        }

    except Exception as exc:

        return {
            "ok": False,
            "error": (
                f"Could not generate answer: {exc}"
            ),
        }

    try:

        with engine.begin() as c:

            c.execute(
                sql_text(
                    """
                    INSERT INTO dbo.Conversations(
                        manual_id,
                        user_id,
                        language,
                        question,
                        answer,
                        source_page
                    )
                    VALUES(
                        :manual_id,
                        :user_id,
                        :language,
                        :question,
                        :answer,
                        :source_page
                    )
                    """
                ),
                {
                    "manual_id": manual_id,
                    "user_id": current_user,
                    "language": language,
                    "question": question,
                    "answer": result["answer"],
                    "source_page": result.get(
                        "source_page"
                    ),
                },
            )

    except Exception as exc:

        return {
            "ok": False,
            "error": (
                f"Could not save conversation: {exc}"
            ),
        }

    return {
        "ok": True,
        **result,
    }


# ============================================================
# VOICE TRANSCRIPTION
# ============================================================

@app.post("/api/transcribe")
async def transcribe_voice(
    audio: UploadFile = File(...),
    language: str = Form("English"),
    authorization: Optional[str] = Header(
        default=None
    ),
):

    get_current_user_id(
        authorization
    )

    suffix = (
        Path(
            audio.filename or "voice.webm"
        ).suffix
        or ".webm"
    )

    path = (
        VOICE_UPLOADS
        / f"{uuid.uuid4()}{suffix}"
    )

    try:

        with path.open("wb") as f:

            shutil.copyfileobj(
                audio.file,
                f,
            )

        result = transcribe_audio(
            path,
            language,
        )

        return {
            "ok": True,
            **result,
        }

    except Exception as exc:

        return {
            "ok": False,
            "error": (
                f"Voice transcription failed: {exc}"
            ),
        }

    finally:

        path.unlink(
            missing_ok=True
        )


# ============================================================
# CONVERSATION HISTORY
# ============================================================

@app.get("/api/history")
def history(
    authorization: Optional[str] = Header(
        default=None
    ),
):

    current_user = get_current_user_id(
        authorization
    )

    with engine.connect() as c:

        rows = c.execute(
            sql_text(
                """
                SELECT TOP 50
                    cv.*,
                    m.filename
                FROM dbo.Conversations cv
                JOIN dbo.Manuals m
                    ON m.id = cv.manual_id
                WHERE cv.user_id=:user_id
                ORDER BY cv.id DESC
                """
            ),
            {
                "user_id": current_user
            },
        ).mappings().all()

    return [
        dict(row)
        for row in rows
    ]


# ============================================================
# CLEAR HISTORY
# ============================================================

@app.delete("/api/history")
def clear_history(
    authorization: Optional[str] = Header(
        default=None
    ),
):

    current_user = get_current_user_id(
        authorization
    )

    with engine.begin() as c:

        result = c.execute(
            sql_text(
                """
                DELETE FROM dbo.Conversations
                WHERE user_id=:user_id
                """
            ),
            {
                "user_id": current_user
            },
        )

    return {
        "ok": True,
        "deleted": result.rowcount,
    }


# ============================================================
# SHUTDOWN
# ============================================================

@app.on_event("shutdown")
def shutdown_application():
    pass