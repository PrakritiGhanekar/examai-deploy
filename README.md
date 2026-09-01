# ExamAI

An online examination platform with AI-assisted grading and browser-based proctoring.
The authoritative specification is `document.docx` (8 weeks, 4 modules).

## Layout

| Path       | Stack                              | Purpose                                              |
| ---------- | ---------------------------------- | ---------------------------------------------------- |
| `backend/` | FastAPI, SQLAlchemy, Alembic       | REST API, auth, question bank, exams, paper generation |
| `examai/`  | Next.js (App Router), React        | Admin, examiner and student dashboards                |

## Running the backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed          # demo admin / examiner / student accounts
uvicorn app.main:app --reload
```

The API listens on `http://localhost:8000`; interactive docs at `/docs`.

## Running the frontend

```bash
cd examai
npm install
npm run dev
```

The app listens on `http://localhost:3000` and reads the API location from
`NEXT_PUBLIC_API_BASE_URL` in `.env.local`.

## Configuration

All settings are environment variables with development-only defaults:

| Variable                    | Default                     | Notes                                  |
| --------------------------- | --------------------------- | -------------------------------------- |
| `DATABASE_URL`              | `sqlite:///./examai.db`     | Any SQLAlchemy URL; Postgres supported |
| `JWT_SECRET_KEY`            | `dev-only-secret-change-me` | Must be overridden outside development |
| `EXAM_TOKEN_EXPIRE_MINUTES` | `15`                        | Lifetime of exam-scoped access tokens  |

## Tests

```bash
cd backend && source .venv/bin/activate && pytest
```

## Database migrations

Schema changes go through Alembic — never edit tables by hand:

```bash
cd backend
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

The SQLite database file is intentionally untracked; recreate it with
`alembic upgrade head` followed by `python -m app.seed`.
