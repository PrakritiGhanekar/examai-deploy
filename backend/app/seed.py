"""
Insert demo users + sample questions. Create the tables first with Alembic:
    alembic upgrade head
    python -m app.seed
"""
from .auth import hash_password
from .database import SessionLocal
from .models import Difficulty, Option, Question, QuestionType, Role, User

DEMO_USERS = [
    {"email": "admin@examai.io", "password": "admin123", "name": "Priya Nair", "role": Role.admin},
    {"email": "examiner@examai.io", "password": "examiner123", "name": "Daniel Cho", "role": Role.examiner},
    {"email": "student@examai.io", "password": "student123", "name": "Amara Obi", "role": Role.student},
]

db = SessionLocal()
try:
    for u in DEMO_USERS:
        if db.query(User).filter(User.email == u["email"]).first():
            print(f"Skipping {u['email']} (already exists)")
            continue
        db.add(
            User(
                email=u["email"],
                name=u["name"],
                role=u["role"],
                hashed_password=hash_password(u["password"]),
            )
        )
        print(f"Created {u['email']}")
    db.commit()

    admin = db.query(User).filter(User.email == "admin@examai.io").first()

    if not db.query(Question).first():
        q1 = Question(
            subject="Computer Science",
            topic="Data Structures",
            question_type=QuestionType.mcq,
            difficulty=Difficulty.easy,
            prompt="What is the time complexity of binary search on a sorted array?",
            max_marks=1,
            created_by=admin.id if admin else None,
        )
        db.add(q1)
        db.flush()
        db.add_all(
            [
                Option(question_id=q1.id, text="O(n)", is_correct=False),
                Option(question_id=q1.id, text="O(log n)", is_correct=True),
                Option(question_id=q1.id, text="O(n^2)", is_correct=False),
                Option(question_id=q1.id, text="O(1)", is_correct=False),
            ]
        )

        q2 = Question(
            subject="Computer Science",
            topic="Data Structures",
            question_type=QuestionType.multi_select,
            difficulty=Difficulty.medium,
            prompt="Which of the following are linear data structures? (select all that apply)",
            max_marks=2,
            created_by=admin.id if admin else None,
        )
        db.add(q2)
        db.flush()
        db.add_all(
            [
                Option(question_id=q2.id, text="Array", is_correct=True),
                Option(question_id=q2.id, text="Linked List", is_correct=True),
                Option(question_id=q2.id, text="Binary Tree", is_correct=False),
                Option(question_id=q2.id, text="Stack", is_correct=True),
            ]
        )

        q3 = Question(
            subject="History",
            topic="20th Century",
            question_type=QuestionType.short_answer,
            difficulty=Difficulty.easy,
            prompt="In which year did World War II end?",
            max_marks=1,
            created_by=admin.id if admin else None,
        )
        db.add(q3)

        q4 = Question(
            subject="History",
            topic="Economic History",
            question_type=QuestionType.long_answer,
            difficulty=Difficulty.hard,
            prompt="Explain the causes and consequences of the 1929 stock market crash.",
            max_marks=10,
            created_by=admin.id if admin else None,
        )
        db.add(q4)

        q5 = Question(
            subject="Chemistry",
            topic="Titration",
            question_type=QuestionType.image_upload,
            difficulty=Difficulty.medium,
            prompt="Show your handwritten titration workings and final calculation.",
            max_marks=5,
            created_by=admin.id if admin else None,
        )
        db.add(q5)

        db.commit()
        print("Created 5 sample questions across subjects/types.")
    else:
        print("Skipping sample questions (question bank already has data).")
finally:
    db.close()