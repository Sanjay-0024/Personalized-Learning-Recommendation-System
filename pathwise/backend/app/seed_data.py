"""
Populates the database with a course catalogue and (optionally) a demo
student that already has quiz history, so the ML pipeline has something to
work with the first time you open the app.

`seed_course_catalogue()` runs automatically on every app startup (see
app/main.py) so a brand new database always has real courses to browse and
enroll in - no manual step required.

To additionally create a demo account with pre-existing activity (useful for
showing weak-spot detection and recommendations working immediately), run:
    python -m app.seed_data
"""
import random
from datetime import datetime, timedelta

from app.database import Base, engine, SessionLocal
from app.models import (
    Student, Course, Lesson, Quiz, Question, QuizAttempt, Enrollment,
    LessonProgress, VideoWatchProgress, DifficultyEnum, ResourceTypeEnum,
)
from app.content_data import COURSES, build_options, video_info
from app.auth import hash_password
from app.ml.weak_spot_detection import refresh_topic_performance
from app.ml.recommendation_engine import generate_recommendations

Base.metadata.create_all(bind=engine)


def _set_questions(db, quiz, spec_questions):
    """Make `quiz` contain exactly the topic-specific questions in the catalogue.
    Returns True if anything changed."""
    wanted = [(q["text"], *build_options(q)) for q in spec_questions]
    existing = db.query(Question).filter(Question.quiz_id == quiz.id).all()
    if sorted(q.text for q in existing) == sorted(w[0] for w in wanted):
        return False
    db.query(Question).filter(Question.quiz_id == quiz.id).delete()
    for text, options, correct in wanted:
        db.add(Question(quiz_id=quiz.id, text=text, options=options, correct_option_index=correct))
    return True


def _apply_lesson_spec(db, lesson, course, spec):
    url, duration = video_info(spec["slug"])
    lesson.video_url = url
    lesson.video_duration_seconds = duration
    old_notes = f"Study material and examples for {spec['title']}."
    if not lesson.content_notes or lesson.content_notes == old_notes:
        lesson.content_notes = spec["notes"]

    quiz = lesson.quiz
    if not quiz:
        quiz = Quiz(lesson_id=lesson.id, course_id=course.id, title=spec.get("quiz_title", f"{spec['topic']} Quiz"),
                    topic=spec["topic"], difficulty=spec["difficulty"])
        db.add(quiz)
        db.flush()
    elif quiz.title == f"{spec['topic']} Quiz" and spec.get("quiz_title"):
        quiz.title = spec["quiz_title"]
    _set_questions(db, quiz, spec["questions"])


def seed_course_catalogue(db):
    """Idempotently creates the course catalogue (courses, lessons, quizzes,
    topic-specific questions, lesson videos). A no-op once courses exist - use
    `sync_course_content` to upgrade an existing database."""
    if db.query(Course).count() > 0:
        return 0

    for c in COURSES:
        course = Course(
            title=c["title"], subject=c["subject"], category=c["category"],
            difficulty=c["difficulty"], estimated_hours=c["estimated_hours"],
            rating=c["rating"], description=c["description"],
        )
        db.add(course)
        db.flush()
        for idx, spec in enumerate(c["lessons"]):
            lesson = Lesson(
                course_id=course.id, title=spec["title"], topic=spec["topic"], order_index=idx,
                resource_type=spec["type"], difficulty=spec["difficulty"],
                content_notes=spec["notes"], estimated_minutes=spec["minutes"],
            )
            db.add(lesson)
            db.flush()
            _apply_lesson_spec(db, lesson, course, spec)
    db.commit()
    return len(COURSES)


def sync_course_content(db):
    """Upgrades an EXISTING database to the current catalogue content:
    attaches lesson videos, replaces the old generic quiz questions with
    topic-specific ones, and grandfathers students who had already finished a
    lesson / attempted its quiz so they are not locked out. Safe to run on
    every startup - it only writes when something differs."""
    changed = 0
    for c in COURSES:
        course = db.query(Course).filter(Course.title == c["title"]).first()
        if not course:
            continue
        by_title = {l.title: l for l in course.lessons}
        for spec in c["lessons"]:
            lesson = by_title.get(spec["title"])
            if lesson:
                _apply_lesson_spec(db, lesson, course, spec)
                changed += 1
    db.commit()
    _backfill_video_progress(db)
    return changed


def _backfill_video_progress(db):
    """Students who completed a lesson (or attempted its quiz) before videos
    existed keep access: mark that lesson's video as watched for them."""
    from app.config import settings
    if not settings.BACKFILL_VIDEO_FOR_COMPLETED_LESSONS:
        return 0
    have = {(v.student_id, v.lesson_id) for v in db.query(VideoWatchProgress).all()}
    candidates = set()
    for lp in db.query(LessonProgress).filter(LessonProgress.completed == True):  # noqa: E712
        candidates.add((lp.student_id, lp.lesson_id))
    for att, quiz in db.query(QuizAttempt, Quiz).join(Quiz, QuizAttempt.quiz_id == Quiz.id):
        if quiz.lesson_id:
            candidates.add((att.student_id, quiz.lesson_id))
    added = 0
    for student_id, lesson_id in candidates - have:
        lesson = db.query(Lesson).filter(Lesson.id == lesson_id).first()
        if not lesson or not lesson.video_url:
            continue
        dur = lesson.video_duration_seconds or 0
        db.add(VideoWatchProgress(
            student_id=student_id, lesson_id=lesson_id, watched_seconds=dur, duration_seconds=dur,
            completed=True, completed_at=datetime.utcnow(),
        ))
        added += 1
    if added:
        db.commit()
    return added


def run():
    """Full seed used for local/demo setup: course catalogue + a demo student
    with pre-existing activity, so the ML pipeline has something to show
    immediately. Run with `python -m app.seed_data`.
    """
    db = SessionLocal()
    try:
        seeded = seed_course_catalogue(db)
        if seeded:
            print(f"Seeded {seeded} courses.")
        else:
            print("Database already seeded - syncing videos & quiz content.")
            sync_course_content(db)

        demo = db.query(Student).filter(Student.email == "demo@pathwise.app").first()
        if demo:
            print("Demo student already exists, skipping.")
        else:
            demo = Student(
                full_name="Asha Rao", email="demo@pathwise.app",
                hashed_password=hash_password("password123"),
                learning_goal="Finish the Python Programming Fundamentals course this week",
                current_streak_days=12, last_active_date=datetime.utcnow(),
            )
            db.add(demo)
            db.commit()
            db.refresh(demo)
            _generate_demo_activity(db, demo)
            print("Demo student created: demo@pathwise.app / password123")
    finally:
        db.close()


def _generate_demo_activity(db, student):
    python_course = db.query(Course).filter(Course.subject == "Python").first()
    ds_course = db.query(Course).filter(Course.subject == "Data Structures").first()

    for course, target_progress in [(python_course, 0.85), (ds_course, 0.3)]:
        db.add(Enrollment(student_id=student.id, course_id=course.id, progress_percent=0))
        db.flush()

        lessons = course.lessons
        num_complete = int(len(lessons) * target_progress)
        for i, lesson in enumerate(lessons):
            completed = i < num_complete
            progress = LessonProgress(
                student_id=student.id, lesson_id=lesson.id,
                opened_at=datetime.utcnow() - timedelta(days=len(lessons) - i),
                time_spent_seconds=random.randint(300, 1200),
                completed=completed,
                completed_at=datetime.utcnow() - timedelta(days=len(lessons) - i) if completed else None,
            )
            db.add(progress)
            if completed and lesson.video_url:
                dur = lesson.video_duration_seconds or 0
                db.add(VideoWatchProgress(
                    student_id=student.id, lesson_id=lesson.id, watched_seconds=dur, duration_seconds=dur,
                    completed=True, completed_at=datetime.utcnow() - timedelta(days=len(lessons) - i),
                ))

            if lesson.quiz and completed:
                # Deliberately make "Loops" weak and everything else strong/average,
                # matching the worked example in the project brief.
                base_score = 45 if lesson.topic == "Loops" else random.randint(75, 95)
                for attempt_num in range(random.randint(1, 2)):
                    db.add(QuizAttempt(
                        student_id=student.id, quiz_id=lesson.quiz.id,
                        score_percent=base_score + random.randint(-5, 5),
                        correct_count=2, incorrect_count=1,
                        answers=[], time_spent_seconds=random.randint(60, 300),
                        attempted_at=datetime.utcnow() - timedelta(days=len(lessons) - i, hours=attempt_num),
                    ))
        db.commit()
        enr = db.query(Enrollment).filter(
            Enrollment.student_id == student.id, Enrollment.course_id == course.id
        ).first()
        enr.progress_percent = round(100 * num_complete / len(lessons), 1)
        db.commit()

    refresh_topic_performance(db, student.id)
    generate_recommendations(db, student.id)


if __name__ == "__main__":
    run()
