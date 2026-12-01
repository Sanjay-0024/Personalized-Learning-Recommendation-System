from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    DATABASE_URL: str = "mysql+pymysql://pathwise_user:pathwise_pass@localhost:3306/pathwise"
    SECRET_KEY: str = "dev-secret-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    CORS_ORIGINS: str = "http://localhost:5173"
    # Share of a lesson video that must really be watched to unlock its quiz.
    # (Lower it, e.g. 0.1, in .env for quick demos.)
    VIDEO_WATCH_REQUIRED_RATIO: float = 0.9
    # Upgrading an old database: treat lessons a student already completed BEFORE videos existed as
    # 'video watched' so their old quizzes stay visible. Set to false to make every student watch every video.
    BACKFILL_VIDEO_FOR_COMPLETED_LESSONS: bool = True

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    class Config:
        env_file = ".env"


settings = Settings()
