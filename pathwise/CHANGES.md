# What changed in this update

## 1. Different quiz questions for every topic
* 20 quizzes (one per lesson), **5 questions each = 100 topic-specific questions**. No question is reused between quizzes.
* The questions live in `backend/app/content_data.py` (`Q(question, correct, wrong1, wrong2, wrong3)`) - edit/add freely.
* Existing databases are upgraded automatically on startup (old generic questions are replaced; attempts and scores are kept).

## 2. Lesson videos + "watch first, then quiz"
* Every lesson now has a narrated explainer video (**71-88 s each**), stored in `frontend/public/videos/`.
* The video URL is only given to a student **after enrolling**. Before that the lesson shows an "Enroll to unlock" panel.
* The player reports real watch time every 5 s (`POST /api/lessons/{id}/video/heartbeat`). The server credits time from the playback
  position advancing, never faster than 2x real time, so **dragging the slider to the end does not unlock anything**.
* A lesson's quiz (open + submit, enforced on the server) and "Mark as Complete" unlock once **90 %** of its video is watched
  (`VIDEO_WATCH_REQUIRED_RATIO` in `.env`).
* The Assessments page shows locked quizzes with a "Go to the lesson video" button; the course page has a "Take the quiz" button that unlocks.
* Students who had already finished a lesson / attempted its quiz keep access (their video is marked as watched).
* To use a different video for a lesson (e.g. YouTube) add it to `VIDEO_URL_OVERRIDES` in `content_data.py`.
  To re-create the built-in videos: `backend/scripts/generate_lesson_videos.py` (see the header of that file).

## 3. Student-performance prediction (drives the recommendations)
* `backend/app/ml/performance_model.py` predicts the score a student will get on their **next quiz in each topic**.
* Three models are trained and compared with 4-fold cross-validation (Ridge / Random Forest / Gradient Boosting); the best one is kept
  (currently Gradient Boosting: MAE ~6.8 points, R2 ~0.90 on held-out simulated data; a naive "predict the current average" baseline has MAE ~9.7).
* Features: topic average / best / attempts / trend, days since last attempt, lesson completion, **share of lesson video watched**,
  study minutes, overall average, topic difficulty.
* No real history exists on a fresh install, so the model starts from a simulated learner cohort and **retrains automatically on
  real quiz history** as it accumulates (after 40+ real examples, then every 20 more). `GET /api/prediction` states which it is using.
* Recommendations now use it: weakness = blend of current average and predicted score; **early-warning** recommendations for topics
  predicted below 60 % before they become "weak"; "Recommended For You" is the highest predicted-need lesson; every recommendation stores `predicted_score`.
* UI: "Performance Prediction" section on the Progress page, a prediction card on the Dashboard, "Predicted xx %" chip on recommendation cards.

## Upgrading an existing database
Nothing to run by hand: on startup the app creates the new table (`video_watch_progress`), adds the new columns
(`lessons.video_url`, `lessons.video_duration_seconds`, `recommendations.predicted_score`) and syncs the new content.
The first start also trains the prediction model once (~15-20 s).

## Tests
`cd backend && DATABASE_URL=sqlite:////tmp/pw_test.db python tests/test_video_quiz_prediction.py` (uses a throw-away SQLite file).

## 4. Prediction chart fix + visual/efficiency upgrades (latest)
* **Chart fixed:** topic names no longer overlap. The chart is now horizontal (names on the left), grows with the number of topics,
  colours each predicted bar by outlook (teal On Track / purple Moderate / orange At Risk), and marks the 60 % and 80 % thresholds.
* **Gauge** for the overall predicted score, an outlook breakdown, and a **"Focus next"** card whose buttons open the weakest topic's next lesson
  (`GET /api/prediction` now returns `course_id`, `lesson_id`, `lesson_title` per topic).
* Topics with no quiz attempts yet show as **"Not started"** (grey) instead of being flagged "At Risk" without evidence.
* **Faster loading:** pages are lazy-loaded and the chart library is split into its own cached file (the 650 kB single bundle warning is gone).

## 5. Assessments page shows only unlocked quizzes (latest)
* `GET /api/assessments` lists a quiz **only if** the student is enrolled in its course **and** has finished that topic's lesson video.
  Quizzes of un-enrolled courses and of topics not yet watched are not listed at all (opening them by URL is still blocked by the server).
* Enroll in another course later: nothing from it appears until its videos are watched, then its quizzes appear topic by topic.
* Empty state with "Continue learning" / "Browse courses" buttons when nothing is unlocked yet.
* **Old data:** lessons a student had completed *before* videos existed are treated as watched, so their old quizzes stay visible.
  To make everyone watch every video, set `BACKFILL_VIDEO_FOR_COMPLETED_LESSONS=false` in `backend/.env` **before** the first start of this version
  (already-backfilled rows can be removed with `DELETE FROM video_watch_progress WHERE watched_seconds = duration_seconds AND last_heartbeat_at IS NULL;`).
