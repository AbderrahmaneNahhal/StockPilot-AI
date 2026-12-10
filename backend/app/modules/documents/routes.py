from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse

from app.modules.auth.permissions import CurrentUser, Database
from app.modules.documents import catalog_review, service
from app.modules.documents.availability import document_status, require_admission
from app.modules.documents.schemas import DocumentStatus, DocumentType, ReviewInput, ValidateInput
from app.modules.documents.storage import PRIVATE_HEADERS, attempt_directory, original


def private_response(response: Response):
    response.headers.update(PRIVATE_HEADERS)


def require_readable_schema(session: Database, user: CurrentUser):
    service.require_documents(user)
    if document_status(session) == "schema_unavailable":
        raise HTTPException(503, "Schéma documentaire indisponible.", headers={"Retry-After": "5"})


router = APIRouter(prefix="/documents", tags=["documents"],
                   dependencies=[Depends(private_response), Depends(require_readable_schema)])


@router.get("")
def listing(
    session: Database, user: CurrentUser, q: Annotated[str, Query(max_length=200)] = "",
    status: DocumentStatus | None = None, document_type: DocumentType | None = None,
    page: Annotated[int, Query(ge=1, le=100000)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return service.list_documents(session, user, q.strip(), status, document_type, page, page_size)


@router.post("", status_code=202)
def upload(session: Database, user: CurrentUser, response: Response, file: UploadFile):
    require_admission(session)
    doc, created = service.add_document(session, user, file)
    if not created:
        response.status_code = 200
    response.headers["Location"] = f"/api/v1/documents/{doc.id}"
    return {**service.summary(doc), "duplicate": not created}


@router.get("/{document_id}")
def get(document_id: UUID, session: Database, user: CurrentUser):
    return service.detail(session, service.get_document(session, user, document_id))


@router.get("/{document_id}/original")
def download(document_id: UUID, session: Database, user: CurrentUser):
    doc = service.get_document(session, user, document_id)
    path = original(doc.id)
    if not path.is_file():
        raise HTTPException(404, "Original indisponible.")
    return FileResponse(path, media_type="application/octet-stream", filename=doc.filename, headers=PRIVATE_HEADERS)


@router.get("/{document_id}/pages/{number}")
def preview(document_id: UUID, number: int, session: Database, user: CurrentUser):
    doc = service.get_document(session, user, document_id)
    attempt = service.current_attempt(session, doc)
    if not 1 <= number <= doc.page_count or not attempt or attempt.status != "SUCCEEDED":
        raise HTTPException(404, "Page indisponible.")
    path = attempt_directory(doc.id, attempt.id) / f"page-{number}.png"
    if not path.is_file():
        raise HTTPException(404, "Page indisponible.")
    return FileResponse(path, media_type="image/png", headers=PRIVATE_HEADERS)


@router.post("/{document_id}/retry", status_code=202)
def retry(document_id: UUID, session: Database, user: CurrentUser):
    require_admission(session)
    return service.detail(session, service.retry(session, user, document_id))


@router.get("/{document_id}/lines/{line}/catalog")
def catalog_candidates(document_id: UUID, line: int, session: Database, user: CurrentUser,
                       q: Annotated[str, Query(max_length=120)] = ""):
    doc = service.get_document(session, user, document_id)
    return catalog_review.lookup(session, doc, line, q.strip())


@router.put("/{document_id}/lines/{line}/catalog")
def confirm_catalog(document_id: UUID, line: int, data: catalog_review.MatchConfirmation, session: Database, user: CurrentUser):
    doc = service.get_document(session, user, document_id, lock=True)
    service.require_review(doc, data.version)
    catalog_review.record(session, user, doc, line, data)
    return service.detail(session, doc)


@router.put("/{document_id}/review")
def correct(document_id: UUID, data: ReviewInput, session: Database, user: CurrentUser):
    return service.detail(session, service.correct(session, user, document_id, data))


@router.post("/{document_id}/validate")
def validate(document_id: UUID, data: ValidateInput, session: Database, user: CurrentUser):
    return service.detail(session, service.validate(session, user, document_id, data))
