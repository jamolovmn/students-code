from typing import Literal

from pydantic import BaseModel, Field

from app.config import settings


class CodeSolveRequest(BaseModel):
    language: str
    question: str
    level: str | None = None
    output_language: Literal["uz", "ru"] = Field(default_factory=lambda: settings.DEFAULT_LANGUAGE)
    student_name: str | None = None


class CodeSolveResponse(BaseModel):
    tushuntirish: str
    yondashuv: str
    kod: str
    kutilgan_output: str
    ishlatilgan_konstruksiyalar: list[str]


# Flat schema for Gemini structured output — no $ref, no bounds, no anyOf.
GEMINI_CODE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "tushuntirish": {"type": "string"},
        "yondashuv": {"type": "string"},
        "kod": {"type": "string"},
        "kutilgan_output": {"type": "string"},
        "ishlatilgan_konstruksiyalar": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": [
        "tushuntirish",
        "yondashuv",
        "kod",
        "kutilgan_output",
        "ishlatilgan_konstruksiyalar",
    ],
}
