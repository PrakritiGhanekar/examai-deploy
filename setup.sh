#!/usr/bin/env bash
#
# One-shot setup for a fresh clone: backend virtualenv, database, question
# bank, demo accounts, and frontend packages.
#
#     ./setup.sh
#
# Safe to re-run. It will not overwrite an existing database unless you pass
# --reset, because the usual reason to run it twice is that something failed
# halfway, and silently discarding an examiner's work is the wrong recovery.

set -euo pipefail

RESET=0
[ "${1:-}" = "--reset" ] && RESET=1

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

say() { printf "\n\033[1m==> %s\033[0m\n" "$1"; }
die() { printf "\n\033[31mERROR: %s\033[0m\n" "$1" >&2; exit 1; }

# --- prerequisites ----------------------------------------------------------
# Checked up front rather than failing three minutes in.
say "Checking prerequisites"
command -v python3 >/dev/null || die "python3 not found. Install Python 3.10 or newer."
command -v node >/dev/null    || die "node not found. Install Node 20 or newer."
command -v npm >/dev/null     || die "npm not found. It ships with Node."

PY_OK=$(python3 -c 'import sys; print(1 if sys.version_info >= (3, 10) else 0)')
[ "$PY_OK" = "1" ] || die "Python 3.10 or newer is required; found $(python3 -V)."
NODE_MAJOR=$(node -p "process.versions.node.split('.')[0]")
[ "$NODE_MAJOR" -ge 20 ] || die "Node 20 or newer is required; found $(node -v)."
printf "  python %s, node %s\n" "$(python3 -V 2>&1 | cut -d' ' -f2)" "$(node -v)"

# --- backend ----------------------------------------------------------------
say "Installing backend dependencies"
cd "$ROOT/backend"
[ -d .venv ] || python3 -m venv .venv
./.venv/bin/pip install --quiet --upgrade pip
./.venv/bin/pip install --quiet -r requirements.txt
printf "  installed into backend/.venv\n"

if [ "$RESET" = "1" ] && [ -f examai.db ]; then
  say "Removing the existing database (--reset)"
  rm -f examai.db
fi

say "Creating the database schema"
./.venv/bin/python -m alembic upgrade head >/dev/null
printf "  at revision %s\n" "$(./.venv/bin/python -m alembic current 2>/dev/null | grep -v INFO | tail -1)"

# Seeding is skipped when data already exists, so re-running setup after a
# failure cannot wipe a bank someone has since edited.
EXISTING=$(./.venv/bin/python -c "
from app.database import SessionLocal
from app.models import Question
db = SessionLocal()
print(db.query(Question).count())
db.close()" 2>/dev/null || echo 0)

if [ "$EXISTING" = "0" ]; then
  say "Seeding demo accounts and the question bank"
  ./.venv/bin/python -m app.seed >/dev/null 2>&1 || true
  ./.venv/bin/python -m app.seed_question_bank --reset
else
  say "Question bank already has $EXISTING questions — leaving it alone"
  printf "  re-run with --reset to replace it\n"
fi

# --- frontend ---------------------------------------------------------------
say "Installing frontend dependencies"
cd "$ROOT/examai"
npm install --no-audit --no-fund --silent
printf "  installed into examai/node_modules\n"

# --- done -------------------------------------------------------------------
cat <<'DONE'

==> Setup complete. Start both servers in separate terminals:

    cd backend && .venv/bin/python -m uvicorn app.main:app --reload --port 8000
    cd examai  && npm run dev

Then open http://localhost:3000 and sign in:

    Admin      admin@examai.io     / admin123
    Examiner   examiner@examai.io  / examiner123
    Student    student@examai.io   / student123

Change JWT_SECRET_KEY before this is reachable by anyone else — see
backend/.env.example.
DONE
