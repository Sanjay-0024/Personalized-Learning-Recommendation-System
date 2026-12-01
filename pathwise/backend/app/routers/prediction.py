from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_student
from app.database import get_db
from app.ml import performance_model
from app.models import Enrollment, Lesson, LessonProgress, Student
from app.schemas import PredictionOut

router = APIRouter(prefix="/api/prediction", tags=["prediction"])


def _next_lessons(db: Session, student_id: int, topics):
    """topic -> first unfinished lesson in a course the student is enrolled in
    (falls back to any lesson of that topic), so each prediction can link to an action."""
    enrolled = {e.course_id for e in db.query(Enrollment).filter(Enrollment.student_id == student_id)}
    done = {
        lp.lesson_id
        for lp in db.query(LessonProgress).filter(LessonProgress.student_id == student_id, LessonProgress.completed == True)  # noqa: E712
    }
    out = {}
    lessons = db.query(Lesson).filter(Lesson.topic.in_(list(topics))).order_by(Lesson.course_id, Lesson.order_index).all()
    for l in lessons:
        if l.course_id in enrolled and l.id not in done and l.topic not in out:
            out[l.topic] = l
    for l in lessons:
        if l.topic not in out and l.course_id in enrolled:
            out[l.topic] = l
    return out


@router.get("", response_model=PredictionOut)
def my_prediction(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """Predicted next-quiz score per topic + overall, from the best-of-three
    performance model (see app/ml/performance_model.py)."""
    preds = performance_model.predict_topic_scores(db, student.id)
    summary = performance_model.summarise(preds)
    nxt = _next_lessons(db, student.id, [p["topic"] for p in preds])
    for p in preds:
        l = nxt.get(p["topic"])
        p["course_id"], p["lesson_id"], p["lesson_title"] = (l.course_id, l.id, l.title) if l else (None, None, None)
    preds.sort(key=lambda p: p["predicted_score"])
    return {"model": performance_model.model_info(), **summary, "topics": preds}
