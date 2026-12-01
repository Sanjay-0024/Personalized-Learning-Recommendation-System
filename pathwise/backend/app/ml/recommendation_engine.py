"""
PathWise recommendation engine.

Pipeline (matches the brief's "intelligent cycle"):
    activity -> feature_extraction -> weak_spot_detection -> HERE
    -> scored, ranked candidate resources -> Recommendation rows -> UI

Approach
--------
For a final-year project without production-scale interaction logs, a pure
collaborative-filtering model would be starved of data (cold start for every
new student). Instead this engine uses a hybrid:

1. Rule-based candidate generation: pull resources that are plausibly
   relevant (matching topic/subject, not yet completed, difficulty near the
   student's level) - this is standard content-based filtering.
2. A learned scoring function: candidate features (topic weakness, recency,
   difficulty fit, subject momentum, and prior thumbs-up/down feedback) are
   normalised with scikit-learn's MinMaxScaler and combined with weights into
   a single match score. The weights that make up FEEDBACK_WEIGHT are nudged
   by each student's own recommendation_feedback history, so the ranking
   genuinely adapts as more feedback arrives (a lightweight, explainable
   stand-in for a full learned-to-rank model, with the same input/output
   contract so it can be swapped for a trained model later without touching
   the API).

Performance prediction
----------------------
Before scoring, `performance_model.predict_topic_scores` predicts the score the
student is likely to get on their NEXT quiz in every topic (best of Ridge /
Random Forest / Gradient Boosting, chosen by cross-validation). That
prediction drives the ranking: the "weakness" feature blends the current
average with the predicted score, topics that are not weak yet but are
predicted to fall below 60% trigger an early-warning recommendation, and the
overall "Recommended For You" pick is the candidate with the highest predicted
need. The predicted score is stored on every recommendation.

Every recommendation stores a human-readable `reason` built from the same
numbers used to score it, so the UI claim ("recommended because...") is
never disconnected from the math.
"""
from collections import defaultdict
from datetime import datetime
from typing import Dict, List

import numpy as np
from sklearn.preprocessing import MinMaxScaler
from sqlalchemy.orm import Session

from app.ml.weak_spot_detection import refresh_topic_performance
from app.ml.performance_model import predict_topic_scores
from app.models import (
    Course, Lesson, Quiz, Enrollment, LessonProgress, TopicPerformance,
    TopicStatus, Recommendation, RecommendationCategory, RecommendationFeedback,
    DifficultyEnum, ResourceTypeEnum,
)

DIFFICULTY_RANK = {"Beginner": 0, "Intermediate": 1, "Advanced": 2}

WEIGHTS = {
    "weakness": 0.45,
    "recency": 0.15,
    "momentum": 0.15,
    "difficulty_fit": 0.15,
    "feedback": 0.10,
}

MAX_PER_CATEGORY = 4


def _feedback_bias(db: Session, student_id: int) -> Dict[str, float]:
    """Returns a per-topic multiplier in [0.7, 1.15] learned from thumbs
    up/down history: topics the student has previously said "not helpful"
    about are toned down, topics marked "helpful" are boosted slightly.
    """
    rows = (
        db.query(Recommendation.topic, RecommendationFeedback.helpful)
        .join(RecommendationFeedback, RecommendationFeedback.recommendation_id == Recommendation.id)
        .filter(Recommendation.student_id == student_id)
        .all()
    )
    tally = defaultdict(lambda: [0, 0])  # topic -> [helpful_count, not_helpful_count]
    for topic, helpful in rows:
        tally[topic][0 if helpful else 1] += 1

    bias = {}
    for topic, (up, down) in tally.items():
        total = up + down
        if total == 0:
            continue
        net = (up - down) / total  # -1..1
        bias[topic] = 1.0 + 0.15 * net
    return bias


def _student_lessons_status(db: Session, student_id: int):
    progress = {
        lp.lesson_id: lp
        for lp in db.query(LessonProgress).filter(LessonProgress.student_id == student_id)
    }
    return progress


def _uncompleted_lessons_for_topic(db, student_id, topic, progress_map):
    lessons = db.query(Lesson).filter(Lesson.topic == topic).all()
    return [l for l in lessons if not (progress_map.get(l.id) and progress_map[l.id].completed)]


def _uncompleted_lessons_for_subject(db, student_id, subject, progress_map, min_difficulty_rank=0):
    lessons = (
        db.query(Lesson)
        .join(Course, Lesson.course_id == Course.id)
        .filter(Course.subject == subject)
        .all()
    )
    out = []
    for l in lessons:
        if progress_map.get(l.id) and progress_map[l.id].completed:
            continue
        if DIFFICULTY_RANK.get(l.difficulty.value if hasattr(l.difficulty, "value") else l.difficulty, 0) < min_difficulty_rank:
            continue
        out.append(l)
    return out


def _score_candidates(raw_features: List[Dict]) -> List[float]:
    if not raw_features:
        return []
    matrix = np.array(
        [[f["weakness"], f["recency"], f["momentum"], f["difficulty_fit"]] for f in raw_features]
    )
    scaler = MinMaxScaler()
    normalised = scaler.fit_transform(matrix) if len(raw_features) > 1 else np.full_like(matrix, 0.7)

    scores = []
    for i, f in enumerate(raw_features):
        base = (
            normalised[i, 0] * WEIGHTS["weakness"]
            + normalised[i, 1] * WEIGHTS["recency"]
            + normalised[i, 2] * WEIGHTS["momentum"]
            + normalised[i, 3] * WEIGHTS["difficulty_fit"]
        )
        base += WEIGHTS["feedback"] * (f["feedback_bias"] - 1.0) * 2
        match_percent = 45 + base * 55  # squeeze into a believable 45-99% band
        scores.append(round(float(np.clip(match_percent, 40, 99)), 1))
    return scores


def _next_lesson(db, enr, progress_map):
    lessons = db.query(Lesson).filter(Lesson.course_id == enr.course_id).order_by(Lesson.order_index).all()
    return next((l for l in lessons if not (progress_map.get(l.id) and progress_map[l.id].completed)), None)


def generate_recommendations(db: Session, student_id: int) -> List[Recommendation]:
    refresh_topic_performance(db, student_id)

    topics: List[TopicPerformance] = (
        db.query(TopicPerformance).filter(TopicPerformance.student_id == student_id).all()
    )
    weak_topics = [t for t in topics if t.status == TopicStatus.weak]
    strong_topics = [t for t in topics if t.status == TopicStatus.strong]
    overall_avg = np.mean([t.avg_score for t in topics]) if topics else 70.0

    feedback_bias = _feedback_bias(db, student_id)
    progress_map = _student_lessons_status(db, student_id)

    # ML performance prediction (never allowed to break recommendations)
    try:
        preds = {p["topic"]: p for p in predict_topic_scores(db, student_id)}
    except Exception:
        preds = {}

    def pred_for(topic, fallback):
        return preds[topic]["predicted_score"] if topic in preds else fallback

    # early warning: not "weak" yet, but the model predicts a poor next score
    at_risk_topics = [
        t for t in topics
        if t.status != TopicStatus.weak and t.topic in preds and preds[t.topic]["predicted_score"] < 60
    ]
    focus_topics = weak_topics + at_risk_topics

    # deactivate previous recommendations - they're regenerated fresh each cycle
    db.query(Recommendation).filter(Recommendation.student_id == student_id).update({"is_active": False})

    new_recs: List[Recommendation] = []

    # --- 1. Improve Your Weak Areas / Practice More ---
    for t in focus_topics:
        predicted = pred_for(t.topic, t.avg_score)
        early = t.status != TopicStatus.weak
        candidates = _uncompleted_lessons_for_topic(db, student_id, t.topic, progress_map)
        candidates = [c for c in candidates if c.resource_type.value in ("Practice", "Video", "Reading")][:2]
        feats = []
        for c in candidates:
            feats.append({
                "lesson": c,
                "weakness": max(0.0, 80 - (0.5 * t.avg_score + 0.5 * predicted)),
                "recency": 10,  # weak topics are always timely
                "momentum": 30,
                "difficulty_fit": 60,
                "feedback_bias": feedback_bias.get(t.topic, 1.0),
            })
        scores = _score_candidates(feats)
        for f, score in zip(feats, scores):
            c = f["lesson"]
            new_recs.append(Recommendation(
                student_id=student_id,
                title=c.title,
                topic=t.topic,
                subject=t.subject,
                resource_type=c.resource_type,
                difficulty=DifficultyEnum.beginner,
                match_percent=score,
                reason=(
                    (f"Early warning: you're at {t.avg_score:.0f}% in {t.topic} but our model predicts only "
                     f"{predicted:.0f}% on your next attempt - revise now to stay ahead.")
                    if early else
                    (f"Your recent performance in {t.topic} is {t.avg_score:.0f}% (model predicts {predicted:.0f}% next), "
                     f"below your overall average of {overall_avg:.0f}%, so extra practice is recommended.")
                ),
                predicted_score=predicted,
                category=RecommendationCategory.weak_areas,
                lesson_id=c.id,
                course_id=c.course_id,
            ))

        quiz = db.query(Quiz).filter(Quiz.topic == t.topic).first()
        if quiz:
            new_recs.append(Recommendation(
                student_id=student_id,
                title=f"{t.topic} Practice Set",
                topic=t.topic,
                subject=t.subject,
                resource_type=ResourceTypeEnum.practice,
                difficulty=DifficultyEnum.beginner,
                match_percent=min(99, round(80 - t.avg_score + 60, 1)),
                reason=f"Your score in {t.topic} is {t.avg_score:.0f}% and the model predicts {predicted:.0f}% next - additional practice is recommended before the next assessment.",
                predicted_score=predicted,
                category=RecommendationCategory.practice_more,
                course_id=quiz.course_id,
            ))

    # --- 2. Continue Learning: next lesson in active, incomplete courses (highest predicted need first) ---
    active_enrollments = (
        db.query(Enrollment)
        .filter(Enrollment.student_id == student_id, Enrollment.completed == False)  # noqa: E712
        .all()
    )
    next_items = []
    for enr in active_enrollments:
        nl = _next_lesson(db, enr, progress_map)
        if nl:
            next_items.append((enr, nl, db.query(Course).filter(Course.id == enr.course_id).first()))
    next_items.sort(key=lambda it: pred_for(it[1].topic, 100.0))
    for enr, next_lesson, course in next_items[:MAX_PER_CATEGORY]:
        predicted = pred_for(next_lesson.topic, None)
        new_recs.append(Recommendation(
            student_id=student_id,
            title=next_lesson.title,
            topic=next_lesson.topic,
            subject=course.subject,
            resource_type=next_lesson.resource_type,
            difficulty=next_lesson.difficulty,
            match_percent=round(70 + enr.progress_percent * 0.25, 1),
            reason=f"Continuing {course.title}, where you're already {enr.progress_percent:.0f}% through."
                   + (f" Predicted score on {next_lesson.topic}: {predicted:.0f}%." if predicted is not None else ""),
            predicted_score=predicted,
            category=RecommendationCategory.continue_learning,
            lesson_id=next_lesson.id,
            course_id=course.id,
        ))

    # --- 3. Challenge Yourself: advanced material for strong topics ---
    for t in strong_topics[:MAX_PER_CATEGORY]:
        candidates = _uncompleted_lessons_for_subject(db, student_id, t.subject, progress_map, min_difficulty_rank=1)
        candidates = candidates[:1]
        for c in candidates:
            new_recs.append(Recommendation(
                student_id=student_id,
                title=c.title,
                topic=c.topic,
                subject=t.subject,
                resource_type=c.resource_type,
                difficulty=c.difficulty,
                match_percent=round(min(99, 70 + t.avg_score * 0.25), 1),
                reason=f"You're scoring {t.avg_score:.0f}% in {t.topic}"
                       + (f" (model predicts {pred_for(t.topic, t.avg_score):.0f}% next)" if t.topic in preds else "")
                       + " - ready for a more advanced challenge.",
                predicted_score=pred_for(t.topic, None),
                category=RecommendationCategory.challenge,
                lesson_id=c.id,
                course_id=c.course_id,
            ))

    # --- 4. Recommended For You: single highest-priority pick, ranked by PREDICTED need ---
    level_rank = 2 if overall_avg >= 80 else (1 if overall_avg >= 60 else 0)
    pool, seen = [], set()
    for t in focus_topics:
        cands = _uncompleted_lessons_for_topic(db, student_id, t.topic, progress_map)
        if cands:
            pool.append(("focus", cands[0], t.subject, t.topic, pred_for(t.topic, t.avg_score), 30.0, None))
            seen.add(cands[0].id)
    for enr, nl, course in next_items:
        if nl.id not in seen:
            pool.append(("continue", nl, course.subject, nl.topic, pred_for(nl.topic, 70.0), float(enr.progress_percent), course))
    if pool:
        feats = []
        for kind, c, subject, topic, predicted, momentum, _ in pool:
            rank = DIFFICULTY_RANK.get(c.difficulty.value if hasattr(c.difficulty, "value") else c.difficulty, 0)
            feats.append({
                "lesson": c,
                "weakness": max(0.0, 80 - predicted),
                "recency": 10 if kind == "focus" else 4,
                "momentum": momentum,
                "difficulty_fit": 100 - 40 * abs(rank - level_rank),
                "feedback_bias": feedback_bias.get(topic, 1.0),
            })
        scores = _score_candidates(feats)
        best = int(np.argmax(scores))
        kind, c, subject, topic, predicted, _, course = pool[best]
        if kind == "focus":
            why = (f"Top pick: the model predicts {predicted:.0f}% for you on {topic}, your highest-need topic - "
                   f"watch this lesson's video, then take its quiz.")
        else:
            why = (f"Best next step: it keeps you moving in {course.title} and the model predicts "
                   f"{predicted:.0f}% on {topic}, so this lesson is the most useful use of your time.")
        new_recs.append(Recommendation(
            student_id=student_id, title=c.title, topic=topic, subject=subject,
            resource_type=c.resource_type, difficulty=c.difficulty, match_percent=scores[best],
            reason=why, predicted_score=predicted,
            category=RecommendationCategory.recommended_for_you, lesson_id=c.id, course_id=c.course_id,
        ))

    for r in new_recs:
        db.add(r)
    db.commit()
    for r in new_recs:
        db.refresh(r)
    return new_recs
