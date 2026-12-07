# SAHAYAK — Multilingual Manual AI Assistant (Software-Only)

SAHAYAK is a software-only, multilingual AI assistant that helps workplace operators understand long technical manuals without requiring them to read the original manual language. A user uploads a PDF, DOC, DOCX, or TXT manual, selects a response language, asks a question by text, and receives a manual-grounded answer generated with a local Ollama model.

This version intentionally contains **no Raspberry Pi, GPIO, LED, or other dedicated-hardware dependency**. It is designed to run entirely as a software application on a Windows/Linux development machine with SQL Server and Ollama.

## Core Technologies

- **Frontend:** HTML, CSS, JavaScript
- **Backend:** Python + FastAPI
- **Database:** Microsoft SQL Server / SQL Server Express
- **Database access:** SQLAlchemy + pyodbc
- **AI:** Ollama with `llama3.2:1b` by default
- **RAG:** section-aware TF-IDF retrieval with word, character, key-term coverage and heading alignment
- **Document processing:** PyMuPDF and python-docx
- **Speech:** Optional local speech-to-text using Faster-Whisper / browser recording
- **Translation:** English retrieval normalization plus translated answers in six languages; Google/MyMemory online fallback and local Ollama fallback
- **Authentication:** Application-level login and registration with SQL Server persistence

## Main Features

1. User registration and login
2. Secure session token handling in the web client
3. Upload PDF, DOC, DOCX, and TXT manuals
4. Automatic document extraction and indexing
5. Retrieval-Augmented Generation (RAG)
6. Manual-grounded answers using local Ollama
7. English, Hindi, Telugu, Tamil, Kannada, and Malayalam response languages
8. Conversation history stored in SQL Server
9. Clear conversation history
10. Manual library and current-manual selection
11. Follow-up questions
12. Stop/cancel an active request
13. Optional voice transcription through the software stack
14. Source page information and retrieval confidence
15. Fully local AI inference through Ollama
16. Software-only operation with no Raspberry Pi/GPIO requirement

## Architecture

```text
                    SAHAYAK Web Interface
                            │
                            ▼
                    FastAPI Application
                            │
          ┌─────────────────┼─────────────────┐
          │                 │                 │
          ▼                 ▼                 ▼
     SQL Server          RAG Engine       Speech/Translation
     Users/Manuals/      TF-IDF Retrieval      Services
     Conversations            │
                              ▼
                       Ollama / Llama 3.2
                              │
                              ▼
                     Grounded Multilingual
                           Answer
```

## RAG Pipeline

When a manual is uploaded:

1. The backend receives the file.
2. The document extractor reads its text and page structure.
3. The manual metadata is saved in SQL Server.
4. The extracted content is indexed for retrieval.
5. A non-English question is translated into English for retrieval (Google/MyMemory first, local Ollama fallback).
6. Section-aware retrieval ranks chunks using word similarity, character similarity, key-term coverage and heading alignment. Questions missing important manual terms are rejected.
7. The selected manual excerpts are supplied to Ollama. The model is instructed to answer in English using only those excerpts, or return NOT_FOUND.
8. The supported answer is translated into the selected language. The app never silently labels untranslated English as a translated answer.
9. The answer and source page are stored in conversation history.

The system is designed to avoid answering from unrelated outside knowledge when the manual does not contain sufficient information.

## Project Structure

```text
SAHAYAK/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   └── services/
│   │       ├── documents.py
│   │       ├── rag.py
│   │       ├── stt.py
│   │       └── translation.py
│   └── requirements.txt
├── database/
│   └── schema.sql
├── frontend/
│   ├── index.html
│   ├── app.js
│   ├── style.css
│   ├── login.html
│   ├── login.js
│   └── login.css
├── data/
│   └── manuals/
│       └── DEMO_MACHINE_MANUAL.txt
├── .env
├── .env.example
└── README.md
```

## Requirements

The receiving computer needs these system components:

- Windows 10/11
- Python 3.11
- Microsoft SQL Server Express/SQL Server
- ODBC Driver 18 for SQL Server
- Ollama
- A modern web browser

The ZIP now includes helper scripts so the friend does not need to manually start two web servers. SAHAYAK itself runs on one local FastAPI server and serves its frontend directly.

## Easiest Setup For Another Computer

### First time only

1. Install Python 3.11.
2. Install SQL Server Express (or use an existing SQL Server instance).
3. Install ODBC Driver 18 for SQL Server.
4. Install Ollama.
5. Extract the SAHAYAK ZIP.
6. Double-click `SETUP_SAHAYAK.bat`.

The setup script will:

- create the Python virtual environment;
- install all Python packages;
- detect a common SQL Server instance;
- create the `MultilingualManualAI` database and tables;
- create the demo account;
- add the included demo manual;
- check/download `llama3.2:1b` when Ollama is available;
- check optional Tesseract OCR availability;
- generate the local `.env` using the detected SQL Server instance.

If SQL Server is installed under a non-standard instance name, the setup script asks for the instance name.

### Every time after setup

Double-click:

```text
RUN_SAHAYAK.bat
```

Other included Windows helpers:
- `PULL_MODEL.bat` downloads the local Ollama model.
- `CHECK_SAHAYAK.bat` checks Python, ODBC, Ollama, OCR and source syntax.
- `STOP_SAHAYAK.bat` stops the FastAPI server listening on port 8000.

The script starts the FastAPI server and opens:

```text
http://127.0.0.1:8000/login.html
```

There is **no separate frontend server** to start.

### Demo login

```text
Email:    admin@sahayak.com
Password: Admin@123
```

The user can also create another account from the registration screen.

## Manual command-line startup

If you prefer CMD instead of the batch file:

```cmd
cd /d "SAHAYAK"
.venv\Scripts\activate
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000/login.html`.

## Why the old two-server setup was changed

The earlier version required:

- FastAPI on port 8000; and
- a separate Python HTTP server for the frontend on port 3000.

That made sharing the project harder because the receiving user had to remember two commands and could get browser/API connection errors. The distribution version now serves HTML/CSS/JavaScript from FastAPI and uses same-origin API requests. This removes the separate frontend server and avoids the common `Failed to fetch`/CORS problem during a local demo.

## Core Technologies

- Frontend: HTML, CSS, JavaScript
- Backend: Python + FastAPI
- Database: Microsoft SQL Server / SQL Server Express
- Database access: SQLAlchemy + pyodbc
- AI: Ollama with `llama3.2:1b`
- RAG: TF-IDF based retrieval
- Documents: PDF, DOC, DOCX, TXT
- Speech: optional local software-based speech-to-text
- Languages: English, Hindi, Telugu, Tamil, Kannada, Malayalam
- Hardware: **none**; no Raspberry Pi, GPIO, LEDs, or embedded board

## Project Structure

```text
SAHAYAK/
├── backend/
├── database/
├── frontend/
├── data/
├── .env
├── .env.example
├── setup_database.py
├── SETUP_SAHAYAK.bat
├── RUN_SAHAYAK.bat
├── CHECK_SAHAYAK.bat
└── README.md
```

## Multilingual translation behavior

The six answer languages are English, Hindi, Telugu, Tamil, Kannada and Malayalam. SAHAYAK detects Hindi, Telugu, Tamil, Kannada and Malayalam source scripts independently of the selected answer language, translates those questions to English before searching the English manual, generates a manual-grounded English answer, and then translates that answer into the selected language. English questions can also request an answer in any of the five Indian languages. Translation order is Google public translation endpoint, MyMemory public endpoint, then local Ollama. The online services need internet access and may be rate-limited; Ollama needs the `llama3.2:1b` model installed. If every translator is unavailable, SAHAYAK shows a clear error instead of pretending that English text is translated.

For a stronger translation model, configure a suitable Ollama model in `.env`; the default `llama3.2:1b` is selected for modest hardware and may be less fluent than larger models.

## Scanned PDF / OCR

Text-based PDFs work without OCR. Scanned/image-only PDFs need the Tesseract OCR Windows installer and the relevant language data. Install Tesseract from the UB Mannheim Windows build, ensure `tesseract.exe` is on PATH, then restart SAHAYAK. `TESSERACT_LANG=eng` is the default; install and configure additional Tesseract language packs if the scanned manual itself is not in English. OCR quality depends on scan resolution and image clarity.

## Run the automated checks

After setup, run this from CMD in the project folder:

```cmd
.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
```

The included tests validate section retrieval, stop/start/daily-check/reset and safety questions, abnormal-sound reporting, rejection of missing operating-temperature and other unsupported answers, source-script detection independently of answer language, and translation fallback behavior. They do not replace testing against each real manual or a live Ollama/SQL Server installation.

## Troubleshooting

### `python` or Python 3.11 is not found

Install Python 3.11 and ensure the Python launcher is installed. Then rerun `SETUP_SAHAYAK.bat`.

### SQL Server connection fails

Make sure SQL Server is running. Run `SETUP_SAHAYAK.bat` again; it will ask for the SQL Server instance name if it cannot find a common instance.

### Non-English answer is not translated

Check that the PC has internet access so Google/MyMemory translation can be used, or verify that Ollama is running and `llama3.2:1b` is installed. Run `PULL_MODEL.bat` if needed. SAHAYAK will display an explicit translation error rather than presenting English as a translated answer.

### Scanned PDF has no readable text

Install Tesseract OCR, ensure `tesseract.exe` is available on PATH, and retry the upload.

### `ollama` is not recognized

Install Ollama and open it once. Then rerun `SETUP_SAHAYAK.bat`.

### Ollama is installed but the model is unavailable

Run:

```cmd
ollama pull llama3.2:1b
```

### Browser says `Failed to fetch`

Use `RUN_SAHAYAK.bat` and open the URL it launches. Do not open the HTML file with `file:///` and do not start the old port-3000 frontend server.

### AI answers are slow

The local 1B model is normally the slowest part of the pipeline. This is expected on a CPU-only computer.

## College Demo Flow

```text
Login
  ↓
Select/upload manual
  ↓
Ask question in text or voice
  ↓
TF-IDF retrieval
  ↓
Relevant manual context
  ↓
Local Ollama / Llama 3.2
  ↓
Answer in selected language
  ↓
Conversation saved in SQL Server
```
