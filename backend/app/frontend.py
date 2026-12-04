from pathlib import PurePosixPath

from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException


class SPAStaticFiles(StaticFiles):
    """Serve React routes without masking missing API routes or asset files."""

    async def get_response(self, path, scope):
        route = path.replace("\\", "/").lstrip("/")
        if (route == "api" or route.startswith("api/")
                or any(part.startswith(".") for part in PurePosixPath(route).parts)):
            raise HTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code == 404 and not PurePosixPath(path).suffix:
                return await super().get_response("index.html", scope)
            raise
