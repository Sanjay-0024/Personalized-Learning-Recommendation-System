"""
End-to-end checks for: topic-specific quizzes, enrollment + video watch gate,
and the performance-prediction model.   Run from backend/:

    DATABASE_URL=sqlite:////tmp/pw_test.db VIDEO_WATCH_REQUIRED_RATIO=0.9 python tests/test_video_quiz_prediction.py
(uses a throw-away SQLite file, never your MySQL database)
"""
import os, sys, datetime as dt
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.environ.get("DATABASE_URL", "").startswith("sqlite"):
    sys.exit("Refusing to run: set DATABASE_URL=sqlite:////tmp/pw_test.db first")

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Question, Quiz, VideoWatchProgress  # noqa: E402

client = TestClient(app)
H = {}


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        raise SystemExit(1)


def watch(lesson_id, seconds_per_beat=5, rate=1.0):
    """Simulate a real player: heartbeat every 5 s of wall time while position advances."""
    db = SessionLocal()
    pos, last = 0.0, None
    while True:
        r = client.post(f"/api/lessons/{lesson_id}/video/heartbeat", headers=H,
                        json={"position_seconds": pos, "duration_seconds": 0})
        assert r.status_code == 200, r.text
        st = r.json()
        if st["completed"]:
            return st
        # pretend `seconds_per_beat` of real time passed since the previous heartbeat
        row = db.query(VideoWatchProgress).filter_by(lesson_id=lesson_id).first()
        row.last_heartbeat_at = dt.datetime.utcnow() - dt.timedelta(seconds=seconds_per_beat)
        db.commit()
        pos += seconds_per_beat * rate
        if pos > st["duration_seconds"] + 10:
            return st


# ---------------------------------------------------------------- catalogue
db = SessionLocal()
quizzes = db.query(Quiz).all()
check(len(quizzes) == 20, f"20 quizzes exist (one per lesson) -> {len(quizzes)}")
texts = Counter(q.text for q in db.query(Question).all())
check(all(len(qz.questions) == 5 for qz in quizzes), "every quiz has exactly 5 questions")
check(max(texts.values()) == 1, "no question text is shared between quizzes (all topic-specific)")
python_q = [q.text for qz in quizzes if qz.course_id == quizzes[0].course_id for q in qz.questions]
check(any("Python" in t or "range(" in t or "def " in t for t in python_q), "Python quizzes contain Python questions")
check(all(q.video_url and q.video_duration_seconds >= 60 for q in db.query(__import__("app.models", fromlist=["Lesson"]).Lesson).all()),
      "all 20 lessons have a video of at least 60 seconds")
db.close()

# ------------------------------------------------------------------- auth
r = client.post("/api/auth/signup", json={"full_name": "Test Student", "email": "t@example.com",
                                          "password": "secret12", "confirm_password": "secret12"})
check(r.status_code == 201, "signup works")
H["Authorization"] = "Bearer " + r.json()["access_token"]

check(client.get("/api/assessments", headers=H).json() == [], "not enrolled in anything -> Assessments page lists NO quizzes")
courses = client.get("/api/courses", headers=H).json()
course = next(c for c in courses if c["title"].startswith("Python"))
cid = course["id"]

# ------------------------------------------------- not enrolled: video hidden
d = client.get(f"/api/courses/{cid}", headers=H).json()
l1, l2 = d["lessons"][0], d["lessons"][3]
check(l1["has_video"] and l1["video_url"] is None, "before enrolling, lesson has a video but its URL is hidden")
r = client.post(f"/api/lessons/{l1['id']}/video/heartbeat", headers=H, json={"position_seconds": 1})
check(r.status_code == 403, "cannot send video progress before enrolling")

# ------------------------------------------------------------------ enroll
check(client.post(f"/api/courses/{cid}/enroll", headers=H).status_code == 201, "enroll works")
d = client.get(f"/api/courses/{cid}", headers=H).json()
l1 = d["lessons"][0]
check(l1["video_url"].startswith("/videos/") and not l1["quiz_unlocked"], "after enrolling: video URL given, quiz still locked")

db = SessionLocal(); quiz_ids = {q.lesson_id: q.id for q in db.query(Quiz).all()}; db.close()
q1 = {"id": quiz_ids[l1["id"]]}
check(client.get("/api/assessments", headers=H).json() == [], "enrolled but no video watched -> Assessments page still lists NO quizzes")
r = client.get(f"/api/assessments/{q1['id']}", headers=H)
check(r.status_code == 403 and r.json()["detail"]["code"] == "video_required", "opening the quiz is blocked until the video is watched")
r = client.post(f"/api/assessments/{q1['id']}/submit", headers=H, json={"answers": [], "time_spent_seconds": 1})
check(r.status_code == 403, "submitting the quiz is blocked too")
r = client.post(f"/api/lessons/{l1['id']}/progress", headers=H, json={"completed": True, "time_spent_seconds": 5})
check(r.status_code == 403, "cannot mark a lesson complete without watching its video")

# --------------------------------------------------- skipping does not count
client.post(f"/api/lessons/{l1['id']}/video/heartbeat", headers=H, json={"position_seconds": 0, "duration_seconds": 0})
r = client.post(f"/api/lessons/{l1['id']}/video/heartbeat", headers=H, json={"position_seconds": 9999, "duration_seconds": 0})
st = r.json()
check(not st["completed"] and st["watched_seconds"] <= 15, f"dragging the slider to the end earns <=15 s credit (got {st['watched_seconds']})")

# ------------------------------------------------------ really watch it
st = watch(l1["id"])
check(st["completed"] and st["quiz_unlocked"], f"watching the video unlocks the quiz (watched {st['watched_seconds']}s of {st['duration_seconds']}s)")
check(st["watched_seconds"] >= 0.9 * st["duration_seconds"] - 1, "completion required >= 90% of the video")

r = client.get(f"/api/assessments/{q1['id']}", headers=H)
check(r.status_code == 200 and len(r.json()["questions"]) == 5, "quiz opens with its 5 questions")
qs = r.json()["questions"]
check(any("variable" in q["text"].lower() or "x = 5" in q["text"] for q in qs), "Variables quiz asks about variables")

# the list now shows exactly the quiz of the watched topic - nothing else
visible = client.get("/api/assessments", headers=H).json()
check([q["id"] for q in visible] == [q1["id"]], f"after watching one topic, exactly that topic's quiz is listed ({[q['title'] for q in visible]})")
q2 = {"id": quiz_ids[d["lessons"][3]["id"]]}
check(client.get(f"/api/assessments/{q2['id']}", headers=H).status_code == 403, "a different lesson's quiz is still blocked (and not listed)")

# enrolling in another course later: its quizzes stay hidden until ITS videos are watched
other = next(c for c in courses if c["title"].startswith("Data Structures"))
client.post(f"/api/courses/{other['id']}/enroll", headers=H)
check([q["id"] for q in client.get("/api/assessments", headers=H).json()] == [q1["id"]], "newly enrolled course adds no quizzes until its videos are watched")
od = client.get(f"/api/courses/{other['id']}", headers=H).json()["lessons"][0]
watch(od["id"])
ids_now = {q["id"] for q in client.get("/api/assessments", headers=H).json()}
check(ids_now == {q1["id"], quiz_ids[od["id"]]}, "after watching the new course's first video, only that topic's quiz is added")

# submit: answer using DB truth to confirm scoring still works
db = SessionLocal()
answers = [{"question_id": q["id"], "selected_index": db.get(Question, q["id"]).correct_option_index} for q in qs]
db.close()
r = client.post(f"/api/assessments/{q1['id']}/submit", headers=H, json={"answers": answers, "time_spent_seconds": 30})
check(r.status_code == 200 and r.json()["score_percent"] == 100, "all-correct answers score 100%")
r = client.post(f"/api/lessons/{l1['id']}/progress", headers=H, json={"completed": True, "time_spent_seconds": 5})
check(r.status_code == 200, "lesson can be marked complete after the video")

# --------------------------------------------------------------- prediction
p = client.get("/api/prediction", headers=H).json()
check(p["model"]["name"] in ("Ridge Regression", "Random Forest", "Gradient Boosting"), f"prediction model: {p['model']['name']} (MAE {p['model']['mae']}, R2 {p['model']['r2']})")
check(p["overall_predicted_score"] is not None and len(p["topics"]) == 9, "per-topic predictions returned for the 9 topics of the 2 enrolled courses")
vars_t = next(t for t in p["topics"] if t["topic"] == "Variables")
check(vars_t["attempts"] == 1 and 0 <= vars_t["predicted_score"] <= 100, f"Variables prediction after a 100% quiz = {vars_t['predicted_score']}%")
dash = client.get("/api/dashboard", headers=H).json()
check(dash["prediction"]["overall_predicted_score"] is not None, "dashboard carries the prediction summary")
recs = client.get("/api/recommendations", headers=H).json()
flat = [r for v in recs.values() for r in v]
check(any(r["predicted_score"] is not None for r in flat), "recommendations carry predicted scores")
check(len(recs.get("recommended_for_you", recs.get("Recommended For You", []))) >= 1 or len(flat) > 0, "recommendations are generated")
print("\nALL CHECKS PASSED")
