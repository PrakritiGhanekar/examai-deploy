# ExamAI free-tier deployment

The hosted topology is Vercel (Next.js), Render (FastAPI), and one Supabase
project (PostgreSQL plus private Storage). Secrets belong only in provider
dashboards; never commit them to this repository.

## 1. Create Supabase resources

1. Create a free Supabase project and keep its database password.
2. Open **SQL Editor**, paste `backend/supabase/storage_setup.sql`, and run it.
3. Open **Project Settings > Database > Connect** and copy the **Session
   pooler** connection string. Replace the password placeholder. This is the
   `DATABASE_URL` used on Render.
4. Open **Project Settings > API Keys** and create/copy a backend secret key
   (`sb_secret_...`). Do not use or expose the publishable key for the backend.
5. Copy the project URL, such as `https://abc.supabase.co`.

## 2. Deploy FastAPI on Render

1. In Render, choose **New > Blueprint** and connect the private
   `examai-deploy` repository.
2. Render reads the root `render.yaml` and creates the free `examai-api`
   service.
3. Supply the prompted values:

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | Supabase Session pooler connection string |
   | `SUPABASE_URL` | Supabase project URL |
   | `SUPABASE_SECRET_KEY` | Backend-only `sb_secret_...` key |
   | `CORS_ORIGINS` | Final Vercel URL, initially leave as the expected URL |
   | `BOOTSTRAP_ADMIN_EMAIL` | First administrator email |
   | `BOOTSTRAP_ADMIN_PASSWORD` | Unique password of at least 12 characters |

4. Deploy and wait for `/health` to return `{"status":"ok"}`.
5. Copy the service URL, for example `https://examai-api.onrender.com`.

The container validates configuration, applies Alembic migrations, creates the
first administrator idempotently, and seeds the question bank on startup.

## 3. Deploy Next.js on Vercel

1. Import the same private GitHub repository in Vercel.
2. Set **Root Directory** to `examai` and keep the detected Next.js settings.
3. Add these Production and Preview environment variables:

   | Variable | Value |
   | --- | --- |
   | `API_BASE_URL` | Render URL, with no trailing slash |
   | `NEXT_PUBLIC_WS_BASE` | The same host using `wss://` |

4. Deploy and copy the final Vercel URL.
5. Return to Render, set `CORS_ORIGINS` to that exact Vercel origin, and
   redeploy. Multiple origins can be comma-separated.

Do not set `COOKIE_SECURE=false` on Vercel. Its production default keeps login
and exam cookies HTTPS-only.

## 4. Acceptance test

1. Open the Render `/health` URL first to wake the free service.
2. Sign in as the bootstrap administrator.
3. Create registration codes and register one examiner and two students.
4. Build, publish, and sit a short test exam from separate browser profiles.
5. Confirm camera warnings and proctor events reach the examiner.
6. Upload a handwritten answer, submit, grade the complete paper, publish the
   result, and confirm the student can open feedback.
7. Redeploy Render and confirm the database rows and Supabase images remain.

Render Free sleeps after idle time, so the first request can be slow. Active
proctor WebSocket messages keep the service awake; the backend's startup sweep
finalises any exam whose deadline passed while the service was asleep.
