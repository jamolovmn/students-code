from pydantic import BaseModel

from app.models.code import CodeSolveRequest


class TitleData(BaseModel):
    universitet: str
    fakultet: str
    guruh: str
    ism_familiya: str
    oqituvchi: str


class GenerateDocxRequest(CodeSolveRequest):
    include_title: bool = False
    title_data: TitleData | None = None
    logo: str | None = None  # base64-encoded PNG
    explain: bool = False


class DocxFileRef(BaseModel):
    file_id: str
    download_url: str


class GenerateDocxResponse(BaseModel):
    main: DocxFileRef
    explanation: DocxFileRef | None = None
