from pydantic import BaseModel


class ExplanationBlock(BaseModel):
    sarlavha: str
    izoh: str


class ExplanationQA(BaseModel):
    savol: str
    javob: str


class ExplanationResponse(BaseModel):
    bloklar: list[ExplanationBlock]
    ustoz_savollari: list[ExplanationQA]
    maslahatlar: list[str]


GEMINI_EXPLANATION_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "bloklar": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sarlavha": {"type": "string"},
                    "izoh": {"type": "string"},
                },
                "required": ["sarlavha", "izoh"],
            },
        },
        "ustoz_savollari": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "savol": {"type": "string"},
                    "javob": {"type": "string"},
                },
                "required": ["savol", "javob"],
            },
        },
        "maslahatlar": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["bloklar", "ustoz_savollari", "maslahatlar"],
}
