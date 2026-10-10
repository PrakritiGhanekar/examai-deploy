"""Apply the bundled, offline-translated question bank to seeded questions."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import selectinload

from .database import SessionLocal
from .models import Question

LANGUAGES = ("hi", "mr", "kn", "gu")
DATA_PATH = Path(__file__).with_name("offline_question_translations.json")


def seed_offline_translations() -> tuple[int, int]:
    """Upsert bundled prompts/options by their English source text.

    Matching by prompt and option text avoids relying on database-generated IDs,
    so this works on both SQLite and the hosted Postgres database.
    """
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    db = SessionLocal()
    updated = 0
    unmatched = 0
    try:
        questions = db.query(Question).options(selectinload(Question.options)).all()
        for question in questions:
            record = data.get(question.prompt)
            if record is None:
                unmatched += 1
                continue

            merged = dict(question.translations or {})
            for language in LANGUAGES:
                translation = dict(merged.get(language) or {})
                translation["prompt"] = record["translations"][language]
                option_translations = dict(translation.get("options") or {})
                by_source_text = record.get("options", {})
                for option in question.options:
                    translated = by_source_text.get(option.text, {}).get(language)
                    if translated:
                        option_translations[str(option.id)] = translated
                if option_translations:
                    translation["options"] = option_translations
                merged[language] = translation

            if merged != (question.translations or {}):
                question.translations = merged
                updated += 1

        db.commit()
        return updated, unmatched
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    updated, unmatched = seed_offline_translations()
    print(
        f"Offline question translations applied: {updated} updated; "
        f"{unmatched} questions were not in the bundled seed bank."
    )
