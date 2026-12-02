"""Package only application source, excluding credentials and runtime data."""
import json
import re
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
files = [
    "Dockerfile", ".dockerignore", ".gitignore", "render.yaml", "README.md",
    "compose.yaml", "compose.render.yaml", "compose.postgres.yaml", "backend/requirements.txt",
    "backend/requirements-dev.txt", "backend/.env.example", "backend/Dockerfile",
    "backend/.dockerignore", "backend/start.py", "backend/pytest.ini",
    "frontend/package.json", "frontend/package-lock.json", "frontend/index.html",
    "frontend/vite.config.js", "frontend/Dockerfile", "frontend/.dockerignore",
    "frontend/nginx.conf",
]
for folder in ["backend/app", "backend/tests", "backend/samples", "frontend/src", "scripts", "deploy", "docs"]:
    directory = root / folder
    if directory.is_dir():
        files.extend(str(path.relative_to(root)).replace("\\", "/")
                     for path in directory.rglob("*")
                     if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc")

paths = sorted(set(files))
for name in paths:
    path = root / name
    if path.name == ".env" or "data" in path.parts or ".k8s-state" in path.parts:
        raise SystemExit("Refusing to package a runtime or secret file.")
    if path.suffix in {".py", ".jsx", ".js", ".json", ".yaml", ".md", ".example"}:
        if re.search(r"(?:gsk_[A-Za-z0-9]{15,}|sk-proj-[A-Za-z0-9_-]{20,})", path.read_text(encoding="utf-8-sig")):
            raise SystemExit(f"Possible credential in {name}; packaging stopped.")

output = root / ".publish"
output.mkdir(exist_ok=True)
archive = output / "screenshot-action-inbox-source.zip"
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
    for name in paths:
        package.write(root / name, arcname=name)
(output / "source-files.json").write_text(json.dumps(paths), encoding="utf-8")
print(f"Packaged {len(paths)} source files: {archive}")
