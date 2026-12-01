"""
Student performance prediction.

Predicts, for a student and a topic, the score they are likely to get on their
NEXT quiz attempt - the signal the recommendation engine uses to decide what
to put in front of them (and to raise an early warning *before* a topic
becomes "weak").

Model selection ("best model")
------------------------------
Three regressors are trained and compared with 4-fold cross-validation on mean
absolute error; the winner is refit and evaluated on a held-out split:

    Ridge regression (linear baseline) | Random Forest | Gradient Boosting

Features (per student x topic)
------------------------------
topic_avg, topic_best, topic_attempts, topic_trend (slope over attempts),
recency_days (forgetting), completion_rate, video_ratio (share of lesson video
actually watched), study_minutes, overall_avg, overall_attempts, difficulty_rank

Training data
-------------
A brand-new deployment has no history, so the model is bootstrapped on a
documented SIMULATED cohort (see `generate_synthetic_cohort`: ability, topic
difficulty, engagement, forgetting and practice effects with noise). As real
quiz attempts accumulate in the database they are mined for (features -> next
score) examples and the model is retrained on synthetic + real data
automatically (`maybe_retrain`). The reported MAE / R2 are measured on held-out
data of whatever the model was trained on - until enough real attempts exist
they describe the simulated cohort, and the API says so (`ModelInfo.note`).
"""
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.models import Course, Enrollment, Lesson, LessonProgress, Quiz, QuizAttempt, VideoWatchProgress

FEATURES = [
    "topic_avg", "topic_best", "topic_attempts", "topic_trend", "recency_days",
    "completion_rate", "video_ratio", "study_minutes", "overall_avg", "overall_attempts", "difficulty_rank",
]
DIFFICULTY_RANK = {"Beginner": 0, "Intermediate": 1, "Advanced": 2}
ARTIFACT = Path(__file__).parent / "artifacts" / "performance_model.joblib"
N_SYNTHETIC = 3500
MIN_REAL_ROWS = 40        # real examples needed before blending real data in
RETRAIN_STEP = 20         # retrain after this many new real examples
REAL_WEIGHT = 3           # real rows are repeated this many times when blending
DEFAULT_OVERALL = 65.0

_lock = threading.Lock()
_bundle: Optional[dict] = None


# --------------------------------------------------------------------------- data
def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def generate_synthetic_cohort(n: int = N_SYNTHETIC, seed: int = 42):
    """Simulated (features, next_score) examples used to bootstrap the model."""
    rng = np.random.default_rng(seed)
    ability = rng.normal(0, 1, n)
    rank = rng.integers(0, 3, n)
    engagement = rng.beta(2.2, 2.0, n)
    video_ratio = np.clip(engagement + rng.normal(0, 0.15, n), 0, 1)
    completion = np.clip(engagement + rng.normal(0, 0.2, n), 0, 1)
    study = np.clip(rng.gamma(2.0, 8.0, n) * (0.6 + engagement), 0, 120)
    attempts = rng.poisson(1.6, n)
    recency = rng.integers(0, 31, n).astype(float)
    overall_extra = rng.poisson(3, n)

    mastery = (
        ability - 0.45 * rank + 1.1 * (video_ratio - 0.5) + 0.7 * (completion - 0.5)
        + 0.012 * (study - 16) + 0.18 * np.minimum(attempts, 5) - 0.012 * recency
    )
    overall_avg = np.clip(100 * _sigmoid(1.2 * ability) + rng.normal(0, 6, n), 5, 98)

    X = np.zeros((n, len(FEATURES)))
    y = np.clip(100 * _sigmoid(1.2 * mastery) + rng.normal(0, 7, n), 0, 100)
    for i in range(n):
        k = int(attempts[i])
        if k == 0:
            avg = best = overall_avg[i]
            trend = 0.0
            rec = 30.0
        else:
            m_i = mastery[i] - 0.15 * (k - np.arange(k))          # earlier attempts were weaker
            s = np.clip(100 * _sigmoid(1.2 * m_i) + rng.normal(0, 7, k), 0, 100)
            avg, best = s.mean(), s.max()
            trend = float(np.polyfit(np.arange(k), s, 1)[0]) if k >= 2 else 0.0
            rec = recency[i]
        X[i] = [avg, best, k, trend, rec, completion[i], video_ratio[i], study[i],
                overall_avg[i], k + overall_extra[i], rank[i]]
    return X, y


def _slope(values) -> float:
    return float(np.polyfit(np.arange(len(values)), values, 1)[0]) if len(values) >= 2 else 0.0


class _Snapshot:
    """Everything we need to know about one student, loaded in a few queries."""

    def __init__(self, db: Session, student_id: int, now: Optional[datetime] = None):
        self.now = now or datetime.utcnow()
        rows = (
            db.query(QuizAttempt.score_percent, QuizAttempt.attempted_at, Quiz.topic)
            .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
            .filter(QuizAttempt.student_id == student_id)
            .order_by(QuizAttempt.attempted_at)
            .all()
        )
        self.attempts = [(float(s), t, topic) for s, t, topic in rows]
        lessons = db.query(Lesson.id, Lesson.topic, Lesson.difficulty, Lesson.course_id).all()
        self.topic_lessons = defaultdict(list)
        self.topic_rank = {}
        self.topic_subject = {}
        subjects = {c.id: c.subject for c in db.query(Course).all()}
        for lid, topic, diff, cid in lessons:
            self.topic_lessons[topic].append(lid)
            d = diff.value if hasattr(diff, "value") else diff
            self.topic_rank[topic] = max(self.topic_rank.get(topic, 0), DIFFICULTY_RANK.get(d, 0))
            self.topic_subject.setdefault(topic, subjects.get(cid, "General"))
        self.lp = {
            lp.lesson_id: lp for lp in db.query(LessonProgress).filter(LessonProgress.student_id == student_id)
        }
        self.vw = {
            v.lesson_id: v for v in db.query(VideoWatchProgress).filter(VideoWatchProgress.student_id == student_id)
        }

    def video_ratio(self, topic: str) -> float:
        ratios = []
        for lid in self.topic_lessons.get(topic, []):
            v = self.vw.get(lid)
            if v is not None and v.duration_seconds:
                ratios.append(min(1.0, (v.watched_seconds or 0) / v.duration_seconds))
            elif v is not None and v.completed:
                ratios.append(1.0)
        return float(np.mean(ratios)) if ratios else 0.0

    def completion(self, topic: str) -> float:
        ids = self.topic_lessons.get(topic, [])
        if not ids:
            return 0.0
        return sum(1 for i in ids if self.lp.get(i) and self.lp[i].completed) / len(ids)

    def study_minutes(self, topic: str) -> float:
        secs = sum((self.lp[i].time_spent_seconds or 0) for i in self.topic_lessons.get(topic, []) if i in self.lp)
        return float(min(secs / 60.0, 120.0))

    def features(self, topic: str, upto: Optional[int] = None, at: Optional[datetime] = None) -> np.ndarray:
        """Feature vector for `topic` using attempts before index `upto` (default: all)."""
        hist = self.attempts if upto is None else self.attempts[:upto]
        mine = [(s, t) for s, t, tp in hist if tp == topic]
        all_scores = [s for s, _, _ in hist]
        overall_avg = float(np.mean(all_scores)) if all_scores else DEFAULT_OVERALL
        ref = at or self.now
        if mine:
            scores = [s for s, _ in mine]
            avg, best, k, trend = float(np.mean(scores)), float(max(scores)), len(scores), _slope(scores)
            rec = float(max((ref - mine[-1][1]).days, 0))
        else:
            avg = best = overall_avg
            k, trend, rec = 0, 0.0, 30.0
        return np.array([
            avg, best, k, trend, rec, self.completion(topic), self.video_ratio(topic),
            self.study_minutes(topic), overall_avg, len(all_scores), self.topic_rank.get(topic, 0),
        ], dtype=float)


def build_real_training_rows(db: Session):
    """(features -> score of the next attempt) examples mined from real history."""
    Xs, ys = [], []
    for (sid,) in db.query(QuizAttempt.student_id).distinct().all():
        snap = _Snapshot(db, sid)
        for j, (score, when, topic) in enumerate(snap.attempts):
            if j == 0:
                continue                       # need some history to learn from
            Xs.append(snap.features(topic, upto=j, at=when))
            ys.append(score)
    if not Xs:
        return np.zeros((0, len(FEATURES))), np.zeros(0)
    return np.array(Xs), np.array(ys)


# ------------------------------------------------------------------------- training
def _candidates():
    return {
        "Ridge Regression": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "Random Forest": RandomForestRegressor(n_estimators=120, max_depth=9, min_samples_leaf=5, n_jobs=-1, random_state=0),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=160, learning_rate=0.06, max_depth=3, subsample=0.85, random_state=0),
    }


def train_and_select(X_syn, y_syn, X_real=None, y_real=None) -> dict:
    X, y = X_syn, y_syn
    n_real = 0
    if X_real is not None and len(X_real) >= MIN_REAL_ROWS:
        n_real = len(X_real)
        X = np.vstack([X_syn] + [X_real] * REAL_WEIGHT)
        y = np.concatenate([y_syn] + [y_real] * REAL_WEIGHT)

    cv = KFold(n_splits=4, shuffle=True, random_state=0)
    cv_mae = {}
    for name, est in _candidates().items():
        cv_mae[name] = float(-cross_val_score(est, X, y, cv=cv, scoring="neg_mean_absolute_error").mean())
    best_name = min(cv_mae, key=cv_mae.get)

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=1)
    est = _candidates()[best_name].fit(X_tr, y_tr)
    pred = est.predict(X_te)
    metrics = {
        "mae": float(mean_absolute_error(y_te, pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_te, pred))),
        "r2": float(r2_score(y_te, pred)),
    }
    final = _candidates()[best_name].fit(X, y)       # refit on everything
    return {
        "model": final, "name": best_name, "cv_mae": cv_mae, **metrics,
        "trained_samples": int(len(y_syn)), "real_samples": int(n_real),
        "trained_at": datetime.utcnow().isoformat(timespec="seconds"),
        "sklearn_version": sklearn.__version__, "features": FEATURES,
    }


def get_bundle() -> dict:
    """Loads the saved model, or trains it (first run / sklearn upgrade)."""
    global _bundle
    with _lock:
        if _bundle is not None:
            return _bundle
        if ARTIFACT.exists():
            try:
                b = joblib.load(ARTIFACT)
                if b.get("sklearn_version") == sklearn.__version__ and b.get("features") == FEATURES:
                    _bundle = b
                    return _bundle
            except Exception:
                pass
        X, y = generate_synthetic_cohort()
        _bundle = train_and_select(X, y)
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(_bundle, ARTIFACT)
        return _bundle


def maybe_retrain(db: Session) -> bool:
    """Blend real quiz history into the model once there is enough of it."""
    global _bundle
    bundle = get_bundle()
    X_real, y_real = build_real_training_rows(db)
    if len(y_real) < MIN_REAL_ROWS or len(y_real) - bundle.get("real_samples", 0) < RETRAIN_STEP:
        return False
    X_syn, y_syn = generate_synthetic_cohort()
    new = train_and_select(X_syn, y_syn, X_real, y_real)
    with _lock:
        _bundle = new
        joblib.dump(new, ARTIFACT)
    return True


def retrain_in_background():
    """BackgroundTasks entry point (opens its own DB session)."""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        maybe_retrain(db)
    except Exception:
        pass
    finally:
        db.close()


def model_info() -> dict:
    b = get_bundle()
    note = (
        "Trained on a simulated learner cohort; metrics describe that cohort. It retrains on real quiz history automatically."
        if b["real_samples"] == 0 else
        f"Trained on a simulated cohort blended with {b['real_samples']} real quiz-history examples."
    )
    return {
        "name": b["name"], "mae": round(b["mae"], 2), "rmse": round(b["rmse"], 2), "r2": round(b["r2"], 3),
        "trained_samples": b["trained_samples"], "real_samples": b["real_samples"],
        "trained_at": b["trained_at"], "note": note,
    }


# ------------------------------------------------------------------------ inference
def risk_level(predicted: float) -> str:
    return "At Risk" if predicted < 60 else ("Moderate" if predicted < 80 else "On Track")


def confidence_label(attempts: int) -> str:
    return "High" if attempts >= 3 else ("Medium" if attempts >= 1 else "Low")


def predict_topic_scores(db: Session, student_id: int, topics: Optional[List[str]] = None) -> List[dict]:
    """Predicted next-quiz score for each topic (default: every topic the student
    is enrolled in or has attempted)."""
    snap = _Snapshot(db, student_id)
    if topics is None:
        enrolled_course_ids = [e.course_id for e in db.query(Enrollment).filter(Enrollment.student_id == student_id)]
        topics_set = {tp for _, _, tp in snap.attempts}
        if enrolled_course_ids:
            rows = db.query(Lesson.topic).filter(Lesson.course_id.in_(enrolled_course_ids)).distinct().all()
            topics_set |= {r[0] for r in rows}
        topics = sorted(topics_set)
    if not topics:
        return []

    model = get_bundle()["model"]
    X = np.array([snap.features(t) for t in topics])
    preds = np.clip(model.predict(X), 0, 100)
    out = []
    for topic, x, p in zip(topics, X, preds):
        p = round(float(p), 1)
        attempts = int(x[2])
        out.append({
            "topic": topic,
            "subject": snap.topic_subject.get(topic, "General"),
            "current_avg": round(float(x[0]), 1) if attempts else None,
            "attempts": attempts,
            "predicted_score": p,
            "risk_level": risk_level(p),
            "confidence": confidence_label(attempts),
            "video_watched_percent": round(100 * float(x[6]), 1),
        })
    return out


def summarise(preds: List[dict]) -> dict:
    if not preds:
        return {"overall_predicted_score": None, "risk_level": None, "trend": "steady"}
    weights = np.array([1 + p["attempts"] for p in preds], dtype=float)
    overall = float(np.average([p["predicted_score"] for p in preds], weights=weights))
    attempted = [p for p in preds if p["attempts"] > 0]
    trend = "steady"
    if attempted:
        diff = float(np.mean([p["predicted_score"] - p["current_avg"] for p in attempted]))
        trend = "improving" if diff > 3 else ("declining" if diff < -3 else "steady")
    return {"overall_predicted_score": round(overall, 1), "risk_level": risk_level(overall), "trend": trend}
