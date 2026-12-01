import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")
DATA_DIR = Path(os.getenv("APP_DATA_DIR") or BACKEND_DIR / "data").resolve()
UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_DIR = Path(os.getenv("FRONTEND_DIR") or BACKEND_DIR / "frontend-dist").resolve()
SAMPLE_IMAGE_PATH = BACKEND_DIR / "samples" / "sample-tasks.png"
GROQ_MODEL = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

