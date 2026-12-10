from app.modules.documents.engines import envelope, token_groups, token_text
from app.modules.documents.extract import table_header
from ai_lab.document_experiments.contracts import LabEvidence, LabField
from ai_lab.document_experiments.structured import candidate_field


def verify_cell(page, anchor, field, claim):
    """Find the proposed value in the observed row and the recognized column."""
    if claim.value is None or anchor.box is None or anchor.page != page.page:
        return claim
    rows = page.rows()
    y = (anchor.box[1] + anchor.box[3]) / 2
    row = next((row for row in rows if any(
        token.box[1] - .004 <= y <= token.box[3] + .004 and token.box[0] <= anchor.box[2] and token.box[2] >= anchor.box[0]
        for token in row
    )), None)
    if not row:
        return claim
    headers = [table_header(token_groups(near)) for near in rows if envelope(near)[3] < y]
    columns = next((columns for columns in reversed(headers) if columns), None)
    if not columns or field not in dict(columns):
        return claim
    centers = [center for _, center in columns]
    index = [name for name, _ in columns].index(field)
    left = 0 if index == 0 else (centers[index - 1] + centers[index]) / 2
    right = 1 if index + 1 == len(centers) else (centers[index] + centers[index + 1]) / 2
    words = [token for token in row if left < (token.box[0] + token.box[2]) / 2 < right]
    if not words:
        return claim
    text = token_text(words)
    if candidate_field(field, text).value != claim.value:
        return claim
    scores = [token.confidence for token in words if token.confidence is not None]
    evidence = LabEvidence(page=page.page, engine=page.engine, box=envelope(words), text=text,
                           confidence=min(scores) if scores else None)
    return claim.model_copy(update={"evidence": [evidence]})
