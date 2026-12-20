# Receipt API (إذن القبض)

Backend service for recording paid hospital reception cases and issuing sequential receipt vouchers for **مستشفى راضى التخصصى**.

## Tech Stack

- **Framework:** FastAPI + Uvicorn
- **ORM / Database:** SQLAlchemy 2.x + SQLite
- **Configuration:** pydantic-settings
- **Auth:** PyJWT + PBKDF2-HMAC-SHA256 (`hashlib`)
- **Testing:** pytest + httpx

## Setup & Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -m app.seed
uvicorn app.main:app --reload
```

Verify the server is running:

```powershell
curl http://127.0.0.1:8000/health
```

## Running Tests

```powershell
pytest -q
```

## Roadmap

- **Phase 2:** Authentication, user/patient/service management, and transactional sequential case registration (`POST /cases`)
- **Phase 3:** Receipt payload (`GET /cases/{id}/receipt`), Arabic amount-in-words (`tafqeet`), daily/monthly reports, and voucher voiding
- **Phase 4:** Repository polish, CI workflow, demo seed data, request logging, and screenshots
