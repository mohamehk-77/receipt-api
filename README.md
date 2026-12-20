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

## API

Every endpoint except `/health` and `/auth/login` needs `Authorization: Bearer <token>`.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/login` | public | Username + password for a bearer token |
| GET | `/auth/me` | any staff | The signed-in account |
| POST | `/users` | admin | Create a staff account |
| GET | `/users` | admin | List staff accounts |
| GET | `/users/{id}` | admin | One staff account |
| POST | `/patients` | any staff | Register a patient |
| GET | `/patients?q=&page=&size=` | any staff | Search patients by partial name |
| GET | `/services` | any staff | Active services only |
| POST | `/services` | admin | Add a service |
| PATCH | `/services/{id}` | admin | Partial update, including `is_active` |
| POST | `/cases` | any staff | Register a paid case and issue the next voucher |
| GET | `/cases?date=&status=&q=&page=&size=` | any staff | Cases, newest first |
| GET | `/cases/{id}` | any staff | One case with its voucher number |

Example, after `python -m app.seed`:

```powershell
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/auth/login `
  -Body @{ username = "admin"; password = "admin1234" }).access_token

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/cases `
  -Headers @{ Authorization = "Bearer $token" } -ContentType "application/json" `
  -Body '{"patient_id": 1, "service_id": 1, "amount": "150.50", "payment_method": "cash"}'
```

### Voucher numbering

`settings.next_voucher_no` starts at 13, because the paper book is at 0012. `app/services/numbering.py`
takes a write lock (`BEGIN IMMEDIATE` on SQLite), reads and increments the counter, and the case row is
inserted in that same transaction. Two receptionists registering at the same moment therefore always get
different numbers, and a failed insert returns the number to the counter instead of burning it.

### Day and night periods

`app/services/periods.py` reads Cairo local time: 08:00-19:59 is `day` and 20:00-07:59 is `night`. On
Windows, `pip install tzdata` gives exact DST handling; without it the machine's own time zone is used
and a warning is logged.

## Roadmap

- **Phase 2 (complete):** Authentication, staff, patient and service management, and transactional case
  registration with sequential voucher numbers
- **Phase 3:** Receipt payload (`GET /cases/{id}/receipt`), Arabic amount-in-words (`tafqeet`), daily and
  monthly reports, and voucher voiding
- **Phase 4:** Repository polish, CI workflow, demo seed data, request logging, and screenshots
