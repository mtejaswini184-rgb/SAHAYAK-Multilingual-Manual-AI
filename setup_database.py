import os
from pathlib import Path
import hashlib
import secrets
import urllib.parse
import pyodbc

ROOT = Path(__file__).resolve().parent
DB_NAME = "MultilingualManualAI"
DEFAULT_SERVER = r"localhost\SQLEXPRESS"


def pick_driver():
    drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
    for preferred in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server"):
        if preferred in drivers:
            return preferred
    if drivers:
        return drivers[-1]
    raise RuntimeError("No Microsoft SQL Server ODBC driver was found. Install ODBC Driver 18 for SQL Server.")


def try_connection(server, driver):
    conn_str = (
        f"DRIVER={{{driver}}};SERVER={server};DATABASE=master;"
        "Trusted_Connection=yes;TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str, timeout=5)


def choose_server(driver):
    env_server = os.getenv("SAHAYAK_SQL_SERVER", "").strip()
    candidates = [env_server] if env_server else []
    for s in [DEFAULT_SERVER, r".\SQLEXPRESS", "localhost", r"(localdb)\MSSQLLocalDB"]:
        if s not in candidates:
            candidates.append(s)
    for server in candidates:
        if not server:
            continue
        try:
            conn = try_connection(server, driver)
            conn.close()
            return server
        except Exception:
            pass
    print("\nCould not automatically connect to SQL Server.")
    print("Common examples: localhost\\SQLEXPRESS, .\\SQLEXPRESS, localhost")
    server = input("Enter your SQL Server instance name: ").strip()
    if not server:
        raise RuntimeError("SQL Server instance name was not provided.")
    conn = try_connection(server, driver)
    conn.close()
    return server


def ensure_database(server, driver):
    master = try_connection(server, driver)
    master.autocommit = True
    cur = master.cursor()
    cur.execute(f"IF DB_ID(N'{DB_NAME}') IS NULL CREATE DATABASE [{DB_NAME}]")
    cur.close()
    master.close()

    db = pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={DB_NAME};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;",
        timeout=10,
    )
    db.autocommit = True
    cur = db.cursor()
    cur.execute("""
    IF OBJECT_ID('dbo.Users','U') IS NULL
    CREATE TABLE dbo.Users(
        id INT IDENTITY(1,1) PRIMARY KEY,
        email NVARCHAR(255) NOT NULL UNIQUE,
        password_hash NVARCHAR(500) NOT NULL,
        display_name NVARCHAR(150) NULL,
        role NVARCHAR(80) NOT NULL DEFAULT 'Operator',
        created_at DATETIME2 DEFAULT SYSUTCDATETIME()
    )
    IF OBJECT_ID('dbo.Manuals','U') IS NULL
    CREATE TABLE dbo.Manuals(
        id INT IDENTITY(1,1) PRIMARY KEY,
        title NVARCHAR(255) NOT NULL,
        filename NVARCHAR(255) NOT NULL,
        path NVARCHAR(1000) NOT NULL,
        user_id INT NULL,
        uploaded_at DATETIME2 DEFAULT SYSUTCDATETIME()
    )
    IF OBJECT_ID('dbo.Conversations','U') IS NULL
    CREATE TABLE dbo.Conversations(
        id INT IDENTITY(1,1) PRIMARY KEY,
        manual_id INT NOT NULL,
        user_id INT NULL,
        language NVARCHAR(50) NOT NULL,
        question NVARCHAR(MAX) NOT NULL,
        answer NVARCHAR(MAX) NOT NULL,
        source_page INT NULL,
        created_at DATETIME2 DEFAULT SYSUTCDATETIME()
    )
    IF COL_LENGTH('dbo.Manuals','user_id') IS NULL ALTER TABLE dbo.Manuals ADD user_id INT NULL
    IF COL_LENGTH('dbo.Conversations','user_id') IS NULL ALTER TABLE dbo.Conversations ADD user_id INT NULL
    IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name='FK_Manuals_Users')
        ALTER TABLE dbo.Manuals ADD CONSTRAINT FK_Manuals_Users FOREIGN KEY(user_id) REFERENCES dbo.Users(id)
    IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name='FK_Conversations_Manuals')
        ALTER TABLE dbo.Conversations ADD CONSTRAINT FK_Conversations_Manuals FOREIGN KEY(manual_id) REFERENCES dbo.Manuals(id)
    IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name='FK_Conversations_Users')
        ALTER TABLE dbo.Conversations ADD CONSTRAINT FK_Conversations_Users FOREIGN KEY(user_id) REFERENCES dbo.Users(id)
    """)

    # Seed a demo account so a fresh installation can be demonstrated immediately.
    email = "admin@sahayak.com"
    password = "Admin@123"
    row = cur.execute("SELECT id FROM dbo.Users WHERE email=?", email).fetchone()
    if not row:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000).hex()
        stored = f"{salt.hex()}${digest}"
        cur.execute(
            "INSERT INTO dbo.Users(email,password_hash,display_name,role) VALUES(?,?,?,?)",
            email, stored, "Sahayak Admin", "Operator"
        )

    manual = ROOT / "data" / "manuals" / "DEMO_MACHINE_MANUAL.txt"
    manual_path = str(manual.resolve())
    row = cur.execute("SELECT id FROM dbo.Manuals WHERE filename=?", manual.name).fetchone()
    if not row:
        cur.execute(
            "INSERT INTO dbo.Manuals(title,filename,path,user_id) VALUES(?,?,?,NULL)",
            manual.stem, manual.name, manual_path
        )
    cur.close()
    db.close()

    encoded = urllib.parse.quote_plus(
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={DB_NAME};Trusted_Connection=yes;TrustServerCertificate=yes;"
    )
    env = ROOT / ".env"
    env.write_text(
        f"DATABASE_URL=mssql+pyodbc:///?odbc_connect={encoded}\n"
        "OLLAMA_BASE_URL=http://127.0.0.1:11434\n"
        "OLLAMA_MODEL=llama3.2:1b\n"
        "WHISPER_MODEL=base\n",
        encoding="utf-8",
    )
    print(f"SQL Server: {server}")
    print(f"Database: {DB_NAME}")
    print("Demo account: admin@sahayak.com / Admin@123")
    print("Demo manual seeded.")


if __name__ == "__main__":
    driver = pick_driver()
    print(f"Using ODBC driver: {driver}")
    server = choose_server(driver)
    ensure_database(server, driver)
    print("Database setup completed successfully.")
