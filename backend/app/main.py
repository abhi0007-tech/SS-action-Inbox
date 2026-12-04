import io
import warnings
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from .config import FRONTEND_DIR, MAX_UPLOAD_BYTES, SAMPLE_IMAGE_PATH, UPLOAD_DIR
from .database import Base, SessionLocal, engine, get_db
from .models import Screenshot, Task, User
from .auth import current_user, check_browser_request, router as auth_router
from .migration import migrate_ownership
from .frontend import SPAStaticFiles
from .processing import process_screenshot
from .schemas import ScreenshotOut, TaskOut, TaskUpdate


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    migrate_ownership(engine)
    # BackgroundTasks is in-process; make interrupted work visible after restart.
    with SessionLocal() as session:
        session.execute(update(Screenshot).where(Screenshot.status == "pending").values(
            status="failed", error="Processing was interrupted by a backend restart. Upload again."
        ))
        session.commit()
    yield


app = FastAPI(title="Screenshot Action Inbox", lifespan=lifespan,
              dependencies=[Depends(check_browser_request)])
app.include_router(auth_router)


@app.middleware("http")
async def private_api_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Inbox-Request"],
    allow_credentials=True,
)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/sample-screenshot")
def sample_screenshot():
    if not SAMPLE_IMAGE_PATH.is_file():
        raise HTTPException(404, "Sample screenshot is unavailable.")
    return FileResponse(SAMPLE_IMAGE_PATH, media_type="image/png")


@app.post("/api/screenshots", response_model=ScreenshotOut, status_code=202)
async def upload_screenshot(background_tasks: BackgroundTasks,
                            file: UploadFile = File(...), db: Session = Depends(get_db),
                            user: User = Depends(current_user)):
    try:
        if file.content_type not in {"image/png", "image/jpeg"}:
            raise HTTPException(415, "Upload a PNG or JPEG image.")
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Image must be 10 MB or smaller.")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as image:
                    image_format = image.format
                    if image_format not in {"PNG", "JPEG"}:
                        raise HTTPException(415, "File contents must be PNG or JPEG.")
                    if image.width * image.height > 25_000_000:
                        raise HTTPException(413, "Image must be at most 25 megapixels.")
                    image.verify()
        except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError,
                Image.DecompressionBombWarning):
            raise HTTPException(400, "Image is invalid or too large to decode.")
        screenshot_id = str(uuid4())
        suffix = ".png" if image_format == "PNG" else ".jpg"
        storage_name = screenshot_id + suffix
        path = UPLOAD_DIR / storage_name
        path.write_bytes(content)
        screenshot = Screenshot(
            id=screenshot_id, owner_id=user.id, filename=Path(file.filename or "screenshot").name[:255],
            storage_name=storage_name, media_type="image/png" if suffix == ".png" else "image/jpeg",
            status="pending",
        )
        try:
            db.add(screenshot)
            db.commit()
            db.refresh(screenshot)
        except Exception:
            db.rollback()
            path.unlink(missing_ok=True)
            raise
        background_tasks.add_task(process_screenshot, screenshot_id)
        return screenshot
    finally:
        await file.close()


def find_screenshot(screenshot_id: str, db: Session, user: User):
    screenshot = db.get(Screenshot, screenshot_id)
    # Use the same 404 for absent and unowned IDs to avoid disclosing other inboxes.
    if screenshot is None or screenshot.owner_id != user.id:
        raise HTTPException(404, "Screenshot not found.")
    return screenshot


@app.get("/api/screenshots", response_model=list[ScreenshotOut])
def list_screenshots(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Screenshot).where(Screenshot.owner_id == user.id).order_by(Screenshot.created_at.desc())).all()


@app.get("/api/screenshots/{screenshot_id}", response_model=ScreenshotOut)
def screenshot_status(screenshot_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return find_screenshot(screenshot_id, db, user)


@app.post("/api/screenshots/{screenshot_id}/retry", response_model=ScreenshotOut, status_code=202)
def retry_screenshot(screenshot_id: str, background_tasks: BackgroundTasks,
                     db: Session = Depends(get_db), user: User = Depends(current_user)):
    screenshot = find_screenshot(screenshot_id, db, user)
    if not (UPLOAD_DIR / screenshot.storage_name).is_file():
        raise HTTPException(404, "Source image is missing. Upload the screenshot again.")
    # Claim the failed capture atomically so simultaneous retries schedule one job.
    result = db.execute(update(Screenshot).where(
        Screenshot.id == screenshot_id, Screenshot.status == "failed"
    ).values(status="pending", error=None))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Only failed screenshots can be retried.")
    db.commit()
    db.refresh(screenshot)
    background_tasks.add_task(process_screenshot, screenshot_id)
    return screenshot


@app.get("/api/screenshots/{screenshot_id}/image")
def screenshot_image(screenshot_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    screenshot = find_screenshot(screenshot_id, db, user)
    path = UPLOAD_DIR / screenshot.storage_name
    if not path.is_file():
        raise HTTPException(404, "Source image is missing.")
    return FileResponse(path, media_type=screenshot.media_type,
                        headers={"Cache-Control": "no-store"})


@app.get("/api/tasks", response_model=list[TaskOut])
def list_tasks(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Task).join(Screenshot).where(Screenshot.owner_id == user.id).order_by(Task.created_at.desc(), Task.id.desc())).all()


@app.patch("/api/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, changes: TaskUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    task = db.scalar(select(Task).join(Screenshot).where(Task.id == task_id, Screenshot.owner_id == user.id))
    if task is None:
        raise HTTPException(404, "Task not found.")
    values = changes.model_dump(exclude_unset=True)
    if any(value is None for value in values.values()):
        raise HTTPException(422, "Task fields cannot be null.")
    for key, value in values.items():
        setattr(task, key, value)
    db.commit()
    db.refresh(task)
    return task


@app.delete("/api/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    task = db.scalar(select(Task).join(Screenshot).where(Task.id == task_id, Screenshot.owner_id == user.id))
    if task is None:
        raise HTTPException(404, "Task not found.")
    db.delete(task)
    db.commit()
    return Response(status_code=204)


# Registered last: API routes always take precedence. In local development Vite
# serves React separately; the combined Docker image provides this directory.
if (FRONTEND_DIR / "index.html").is_file():
    app.mount("/", SPAStaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
