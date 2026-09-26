# ExamAI

An online examination platform with AI-assisted marking and browser-based
proctoring. FastAPI and SQLAlchemy on the back, Next.js and Tailwind on the
front.

Three portals: an **admin** who issues registration codes, an **examiner** who
builds papers and marks them, and a **student** who sits them.

---

## Quickstart with Docker

This starts PostgreSQL, FastAPI, and Next.js together. Docker Desktop is the
only prerequisite; Python and Node do not need to be installed separately.

```powershell
cd backend
Copy-Item .env.example .env
docker compose up --build
```

On macOS or Linux, use `cp .env.example .env` instead. Wait until all three
services report healthy, then open <http://localhost:3000>. The first start
applies every database migration, creates the demo accounts, and seeds the
question bank. PostgreSQL rows and uploaded handwritten answers survive normal
container rebuilds in named Docker volumes.

| Role     | Email                | Password      |
| -------- | -------------------- | ------------- |
| Admin    | `admin@examai.io`    | `admin123`    |
| Examiner | `examiner@examai.io` | `examiner123` |
| Student  | `student@examai.io`  | `student123`  |

Useful commands, run inside `backend/`:

```powershell
docker compose ps                 # service and health status
docker compose logs -f api web    # application logs
docker compose down               # stop without deleting data
docker compose down --volumes     # full local reset; deletes DB and uploads
```

The final command is intentionally destructive. Change `JWT_SECRET_KEY` and
the PostgreSQL password in `backend/.env` before exposing this stack beyond
your own machine.

### Manual development setup

```bash
git clone https://github.com/dhruvh6/examai.git
cd examai
./setup.sh
```

That creates the backend virtualenv, applies the migrations, seeds the demo
accounts and the 240-question bank, and installs the frontend packages. Then,
in two terminals:

```bash
cd backend && .venv/bin/python -m uvicorn app.main:app --reload --port 8000
cd examai  && npm run dev
```

Open <http://localhost:3000> and use the demo accounts listed above.

`./setup.sh --reset` rebuilds the database from scratch. Without it, setup
leaves an existing question bank alone, because the usual reason to run it
twice is that something failed halfway.

Requires Python 3.10+ and Node 20+. Nothing else — no database server, no API
keys. SQLite and an offline grader are the defaults.

**Before anyone else can reach this, set `JWT_SECRET_KEY`.** The default is a
literal `dev-only-secret-change-me`, so anyone who has read this repository can
mint a token for any user. See `backend/.env.example`.

---

## Seeing it work

The screens render from fixture data at `/demo`, with no login and no backend
running — useful for a look around, or for screenshots:

| Route                 | Shows                                                    |
| --------------------- | -------------------------------------------------------- |
| `/demo/examiner`      | dashboard, exam list, grading queue, publish queue        |
| `/demo/exam-builder`  | question bank and the sticky exam builder                 |
| `/demo/student`       | student dashboard and the pre-exam camera check           |
| `/demo/exam`          | the locked proctored attempt view                         |

`?tab=` and `?answer=` address a tab and the grading drawer directly.
`/demo/exam?live=1` runs the real camera path instead of the placeholder.

---

## What it does

**Sitting an exam.** Admission issues a short-lived token bound to one student
and one exam. Fetching the paper starts the clock server-side; the countdown on
screen is anchored to the server's number on every save, so a tampered client
clock changes what the candidate sees and nothing the server will accept.
Answers save per question as they are given. An APScheduler job hands the paper
in when time runs out, with a sweep every minute so a process restart
mid-exam does not strand in-flight papers.

**Marking.** Option questions are settled against the key the moment the paper
is submitted, with negative marking and configurable partial credit. Written
answers go to an LLM, which returns a suggested score, a justification, and an
itemised list of the key concepts it found and missed. Handwritten uploads are
transcribed by OCR and shown beside the original image.

*An AI score is never a mark.* `final_score` is only ever written by an
examiner, publication is refused while any answer is still a suggestion, and
the student-facing response has no `ai_score` field at all — so the model's
opinion cannot reach a candidate however the rows are loaded.

**Proctoring.** MediaPipe runs in the browser at camera framerate; only
ten-second summaries leave the device — face count, gaze duration, tab-hidden
time. No video is uploaded. The server owns every threshold and the 0–100
suspicion score, because the client runs on the machine of the person being
invigilated. Repeated instances of one signal decay in weight, so a flapping
detector cannot bury the candidate who genuinely left the room. Two violations
warn; the third submits the paper automatically and marks it.

---

## Layout

```
backend/
  app/
    main.py                  app, auth routes, router wiring, scheduler lifespan
    models.py  schemas.py    SQLAlchemy tables and Pydantic contracts
    scoring.py               objective auto-evaluation and negative marking
    llm_grading.py           LLM suggestions behind a provider interface
    ocr.py  images.py        handwriting transcription, uploads, thumbnails
    proctoring.py            telemetry to suspicion score
    submission.py            the one path both manual and auto submit take
    scheduler.py             auto-submission jobs and the restart sweep
    paper.py                 per-student paper generation
    routers/                 exams, attempt, proctoring, grading, dashboards
    seed_question_bank.py    the 240-question bank
  alembic/versions/          migrations — the schema's source of truth
  tests/                     367 tests

examai/
  app/                       routes; /api/* proxies the backend
  components/                examiner, builder, student, proctored, ui
  lib/                       api client, design tokens, proctoring hook
```

---

## Configuration

Everything has a working default; copy `backend/.env.example` to
`backend/.env` to change any of it.

For the Vercel + Render + Supabase deployment, follow [DEPLOYMENT.md](DEPLOYMENT.md).

| Variable                   | Default                     | Effect                                               |
| -------------------------- | --------------------------- | ---------------------------------------------------- |
| `JWT_SECRET_KEY`           | a known dev string          | signs login and exam tokens — **change it**           |
| `DATABASE_URL`             | `sqlite:///./examai.db`     | PostgreSQL works; the suite runs against both         |
| `LLM_GRADER`               | `heuristic`                 | `openai` uses strict structured grading suggestions  |
| `LLM_GRADER_MODEL`         | `gpt-4o`                    | model used when `LLM_GRADER=openai`                  |
| `OPENAI_API_KEY`           | unset                       | required only for the OpenAI grader                  |
| `OCR_ENGINE`               | `stub` locally              | Docker defaults to local `tesseract` OCR             |
| `EXAMAI_DISABLE_SCHEDULER` | unset                       | `1` stops the auto-submit jobs                        |
| `API_BASE_URL` (frontend)  | `http://localhost:8000`     | where the Next server proxies to                      |
| `NEXT_PUBLIC_WS_BASE`      | current browser origin      | public FastAPI WebSocket address for proctor signals  |
| `COOKIE_SECURE`            | `true` in production        | Docker local sets `false`; leave unset on Vercel      |
| `EXAMAI_STRICT_CONFIG`     | `0`                         | validates signing key, DB, OCR, and AI settings       |

### Persistent answer images on a hosted FastAPI service

PostgreSQL stores the answer metadata, but uploaded handwriting is deliberately
kept out of the database. Any hosted FastAPI container therefore needs durable
file storage:

1. Add a persistent volume and mount it at `/var/lib/examai/uploads`.
2. Set `EXAMAI_UPLOAD_DIR=/var/lib/examai/uploads` on that service.
3. Redeploy. The startup process creates the `answers` and `thumbs` folders.

Without durable storage, uploads can be lost on a deploy or container
replacement. Docker Compose already supplies the required `uploads` volume.
The frontend streams `/uploads/...` through its same-origin `/api/media/...`
route, so no public backend hostname is stored in the database.

For production AI suggestions, set `LLM_GRADER=openai`,
`LLM_GRADER_MODEL=gpt-4o`, and add `OPENAI_API_KEY` as a secret environment
variable on the FastAPI host. The examiner still owns every final mark:
provider errors leave the answer in the manual queue, and the Docker image
performs handwritten OCR locally with Tesseract.

---

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q
```

367 tests, about three and a half minutes on SQLite. To run the same suite
against PostgreSQL — which is what catches dialect divergence:

```bash
TEST_DATABASE_URL=postgresql+psycopg://examai:examai_dev_password@localhost:5432/examai_test \
  .venv/bin/python -m pytest -q
```

Frontend lint:

```bash
cd examai && npx eslint components lib app
```

---

## Migrations

The schema belongs to Alembic, not to `create_all()`. After pulling changes:

```bash
cd backend && .venv/bin/python -m alembic upgrade head
```

After editing `models.py`:

```bash
.venv/bin/python -m alembic revision --autogenerate -m "what changed"
```

Read what it generated before applying it — autogenerate does not notice
renames, and it does not write the data migration a rename needs.

---

## A note on scope

Webcam frames and facial landmarks are biometric data under India's DPDP Act.
Consent is recorded per sitting and proctoring refuses to start without it, but
the retention and consent design has not been reviewed. Get that sign-off
before pointing this at real candidates.

Importing questions from PDF or DOCX is **not built** — the tab says so rather
than pretending. Questions come from the bank or are written in the builder.
