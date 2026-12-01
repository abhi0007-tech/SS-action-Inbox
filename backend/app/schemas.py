from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExtractedTask(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=5000)


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tasks: list[ExtractedTask] = Field(max_length=50)


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    completed: bool | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    screenshot_id: str
    title: str
    description: str
    completed: bool
    created_at: datetime


class ScreenshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    filename: str
    status: str
    error: str | None
    created_at: datetime

