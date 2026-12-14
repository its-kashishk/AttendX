"""OPTIONAL fictitious demo data — never run automatically.

    cd backend
    python ..\\scripts\\seed_demo.py --confirm

* Refuses to run unless --confirm is given.
* Refuses to run if the database already contains any student or course
  (it never mixes fictitious data with real data).
* Creates one demo faculty account with a RANDOM password printed once,
  2 sections, 1 course, the assignment, and 10 fictitious students.
* Creates no attendance, sessions or face data.
"""
import os
import secrets
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, ROOT)


def main() -> int:
    if "--confirm" not in sys.argv:
        print("This creates FICTITIOUS demo students/accounts. Re-run with --confirm to proceed.")
        return 1
    from app.auth.passwords import hash_password
    from app.cli import HEAD_REVISION, current_revision
    from app.database.database import SessionLocal, engine
    from app.models import Course, FacultyAssignment, Section, Student, User
    if current_revision(engine) != HEAD_REVISION:
        print("Run  python -m app.cli migrate  first.")
        return 1
    db = SessionLocal()
    try:
        if db.query(Student).count() or db.query(Course).count():
            print("Refusing: the database already contains students or courses. Demo data is only for an empty database.")
            return 1
        pw = "Demo-" + secrets.token_urlsafe(9) + "1a!"
        fac = User(email="demo.faculty@example.invalid", full_name="Demo Faculty", role="faculty",
                   hashed_password=hash_password(pw), is_active=True)
        course = Course(code="DEMO101", name="Demo Course", branch="CSE", semester="5")
        a = Section(branch="CSE", semester="5", name="A")
        b = Section(branch="CSE", semester="5", name="B")
        db.add_all([fac, course, a, b])
        db.flush()
        db.add(FacultyAssignment(faculty_id=fac.id, course_id=course.id, section_id=a.id))
        for i in range(10):
            sec = a if i < 6 else b
            db.add(Student(college_id=f"DEMO{i + 1:03d}", full_name=f"Demo Student {i + 1}", branch="CSE", semester="5",
                           section=sec.name, section_id=sec.id, enrollment_status="active"))
        db.commit()
        print("Demo data created (fictitious).")
        print(f"  Faculty login: demo.faculty@example.invalid  password: {pw}   (shown once; change or deactivate later)")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
