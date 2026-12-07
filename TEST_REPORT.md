# SAHAYAK Distribution Update — Test Report

## Source manual used

The uploaded `DEMO_MACHINE_MANUAL(1).txt` was compared byte-for-byte with the bundled `data/manuals/DEMO_MACHINE_MANUAL.txt`. They are identical, so the tests below use the exact same manual content.

## Retrieval checks against the uploaded manual

| Question | Expected manual section | Result |
|---|---|---|
| How do I stop the machine? | STOPPING THE MACHINE | PASS |
| How do I shut down the machine? | STOPPING THE MACHINE | PASS |
| How do I stop it in an emergency? | STOPPING THE MACHINE | PASS |
| How do I start the machine? | STARTING THE MACHINE | PASS |
| What should I check daily? | DAILY CHECK | PASS |
| How do I reset after a fault? | RESET | PASS |
| How do I stay safe while operating? | SAFETY | PASS |
| What do I do if I hear an abnormal sound? | DAILY CHECK | PASS |
| What is the operating temperature? | Not stated; reject | PASS |
| What is the machine's maximum speed? | Not stated; reject | PASS |
| How do I clean the machine? | Not stated; reject | PASS |

## Automated test suite

**22 tests passed.**

Coverage includes:
- TXT, text-based PDF and DOCX extraction.
- Section-aware chunking and retrieval.
- Start, stop, shutdown synonym, emergency stop, daily check, reset and safety questions.
- Reporting abnormal sound to the supervisor.
- Rejecting unsupported operating temperature, speed and cleaning instructions.
- Detecting Hindi and Telugu question scripts independently of the selected answer language.
- Translation adapter routing, all six supported language codes and long-text chunking.
- Explicit translation failure instead of silently presenting English as translated output.
- Guarding against unsupported numeric values from generated answers.

## Checks not performed in this environment

- Live Google or MyMemory translation calls. Translation tests use mocked provider responses.
- Live Ollama inference on the recipient's machine.
- Live SQL Server Express connection, authentication and database writes.
- Scanned-PDF OCR with a local Tesseract installation.
- Windows execution of the `.bat` files.

The project source passed Python compilation and JavaScript syntax checks in this environment. The full Windows installation workflow still needs to be run on the target computer.

## Runtime dependencies and limitations

- Windows Python 3.11, SQL Server/SQL Server Express, Microsoft ODBC Driver 18 and Ollama.
- Internet access is needed for online translation providers; local Ollama is the fallback.
- `llama3.2:1b` is a compact model and may be less fluent than larger models.
- Tesseract OCR is optional and needed only for scanned/image-only PDFs.
- This is a demonstration assistant. Always verify safety-critical steps against the approved workplace procedure and supervisor.
