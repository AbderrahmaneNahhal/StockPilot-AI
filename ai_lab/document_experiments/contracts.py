from typing import Literal

from pydantic import Field

from app.modules.documents.schemas import Evidence, ExtractedField, Extraction, PageInfo

LabEngine = Literal["pdfium", "tesseract", "ppocr", "paddle-vl", "qwen-vl"]


class LabEvidence(Evidence):
    engine: LabEngine


class LabField(ExtractedField):
    evidence: list[LabEvidence] = Field(default_factory=list)


class LabPageInfo(PageInfo):
    engine: LabEngine


class LabExtraction(Extraction):
    header: dict[str, LabField]
    lines: list[dict[str, LabField]]
    pages: list[LabPageInfo]


def laboratory_result(extraction: Extraction, replacements: dict[int, LabEngine] | None = None) -> LabExtraction:
    labels = replacements or {}
    result = extraction.model_dump()
    for page in result["pages"]:
        page["engine"] = labels.get(page["page"], page["engine"])
    for group in (result["header"], *result["lines"]):
        for field in group.values():
            for evidence in field["evidence"]:
                evidence["engine"] = labels.get(evidence["page"], evidence["engine"])
    return LabExtraction.model_validate(result)
