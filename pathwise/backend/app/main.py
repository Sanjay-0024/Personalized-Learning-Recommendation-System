from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine, SessionLocal
from app.config import settings
from app.routers import auth, dashboard, courses, lessons, assessments, recommendations, progress, prediction
from app.seed_data import seed_course_catalogue, sync_course_content
from app.db_migrate import ensure_schema

Base.metadata.create_all(bind=engine)   # creates any missing tables
ensure_schema(engine)                    # adds new columns to tables that already exist

# Guarantee the course catalogue exists on every startup - a brand new
# database should always have real courses for students to browse and
# enroll in, with no manual seeding step required. This is a no-op once
# courses already exist.
_db = SessionLocal()
try:
    seed_course_catalogue(_db)
    sync_course_content(_db)   # videos + topic-specific quizzes for existing databases too
finally:
    _db.close()

# Load (or, on first run, train) the performance-prediction model so the first
# request is fast. Takes ~10-20 s once; afterwards it is loaded from disk.
from app.ml.performance_model import get_bundle  # noqa: E402
try:
    _m = get_bundle()
    print(f"Performance model ready: {_m['name']} (MAE {_m['mae']:.1f}, R2 {_m['r2']:.2f})")
except Exception as exc:  # never block the API from starting
    print("Performance model unavailable:", exc)

app = FastAPI(
    title="PathWise API",
    description="Personalized Learning Recommendation Engine - REST API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(courses.router)
app.include_router(lessons.router)
app.include_router(assessments.router)
app.include_router(recommendations.router)
app.include_router(progress.router)
app.include_router(prediction.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "pathwise-api"}
