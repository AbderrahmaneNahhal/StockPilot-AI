from io import BytesIO
import json
import time
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import select, func
from app.core.domain import ProductSort
from app.modules.auth.permissions import ImportManager, Database
from app.modules.transfers.models import ImportBatch
from app.modules.transfers.schemas import Kind, ImportOptions, ConfirmInput
from app.modules.transfers import service
from app.modules.transfers.files import COLUMNS, read_file, template_rows, write_file
from app.modules.transfers.export import export_data, export_codes

router = APIRouter(tags=["Import / Export"])


def attachment(content, file_format, name):
    media = (
        "text/csv; charset=utf-8"
        if file_format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{name}.{file_format}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/imports/templates/{kind}")
def template(kind: Kind, actor: ImportManager, format: Literal["csv", "xlsx"] = "xlsx"):
    service.authorized(actor, kind)
    return attachment(
        write_file(COLUMNS[kind], template_rows(kind), format), format, f"modele-{kind}-fictif"
    )


@router.post("/imports/preview", status_code=201)
def preview(
    actor: ImportManager,
    session: Database,
    kind: Kind = Form(...),
    options: str = Form("{}"),
    file: UploadFile = File(...),
):
    service.authorized(actor, kind)
    from app.core.config import get_settings

    raw = file.file.read(get_settings().import_max_bytes + 1)
    try:
        config = ImportOptions.model_validate_json(options)
    except ValueError:
        raise HTTPException(422, "Options d’import invalides.") from None
    started = time.perf_counter()
    rows = read_file(file.filename or "", raw, kind)
    parse_ms = round((time.perf_counter() - started) * 1000, 2)
    if kind == "initial_stock":
        from app.modules.stocks.imports import preview as stock_preview
        batch = stock_preview(session, file.filename or "fichier", raw, rows, actor)
    else:
        batch = service.preview(
            session, kind, file.filename or "fichier", raw, rows, config, actor, parse_ms
        )
    return service.batch_view(batch)


@router.get("/imports")
def history(
    actor: ImportManager,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = select(ImportBatch).where(ImportBatch.user_id == actor.id)
    if actor.role != "ADMIN":
        query = query.where(ImportBatch.kind.in_(["products", "suppliers", "initial_stock"]))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    batches = session.scalars(
        query.order_by(ImportBatch.created_at.desc(), ImportBatch.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [service.batch_view(batch) for batch in batches],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/imports/{batch_id}")
def detail(batch_id: UUID, actor: ImportManager, session: Database):
    return service.batch_view(service.get_batch(session, batch_id, actor))


@router.get("/imports/{batch_id}/issues")
def issues(
    batch_id: UUID,
    actor: ImportManager,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    batch = service.get_batch(session, batch_id, actor)
    items = batch.report["issues"]
    return {
        "items": items[(page - 1) * page_size : page * page_size],
        "total": len(items),
        "page": page,
        "page_size": page_size,
    }


@router.get("/imports/{batch_id}/errors")
def errors(batch_id: UUID, actor: ImportManager, session: Database):
    batch = service.get_batch(session, batch_id, actor)
    return attachment(
        write_file(
            ["Ligne", "Colonne", "Niveau", "Message"],
            [
                [item["row"], item["column"], item["level"], item["message"]]
                for item in batch.report["issues"]
            ],
            "csv",
            instructions=False,
        ),
        "csv",
        "rapport-import",
    )


@router.post("/imports/{batch_id}/confirm")
def confirm(batch_id: UUID, data: ConfirmInput, actor: ImportManager, session: Database):
    return service.batch_view(service.execute(session, batch_id, data, actor))


@router.get("/exports/{kind}")
def export(
    kind: Literal["products", "customers", "suppliers"],
    actor: ImportManager,
    session: Database,
    format: Literal["csv", "xlsx"] = "xlsx",
    q: str = Query("", max_length=200),
    status: Literal["active", "archived", "all"] = "active",
    city: str = Query("", max_length=120),
    country: str = Query("", max_length=120),
    customer_type: Literal["", "INDIVIDUAL", "PROFESSIONAL"] = "",
    classification: str = Query("", max_length=80),
    category_id: UUID | None = None,
    brand_id: UUID | None = None,
    sort: ProductSort | None = None,
):
    if kind != "products" and sort not in (None, "name", "name_desc"):
        raise HTTPException(422, "Pour les contacts, choisir le tri par nom.")
    filters = {
        "q": q,
        "status": status,
        "city": city,
        "country": country,
        "customer_type": customer_type,
        "classification": classification,
        "category_id": category_id,
        "brand_id": brand_id,
        "sort": sort or ("sku" if kind == "products" else "name"),
    }
    return attachment(export_data(session, kind, format, actor, filters), format, f"export-{kind}")


@router.get("/exports-codes")
def codes(
    actor: ImportManager,
    session: Database,
    format: Literal["csv", "xlsx"] = "xlsx",
    q: str = Query("", max_length=200),
    status: Literal["active", "archived", "all"] = "active",
    category_id: UUID | None = None,
    brand_id: UUID | None = None,
    sort: ProductSort = "sku",
):
    return attachment(
        export_codes(
            session,
            actor,
            format,
            {"q": q, "status": status, "category_id": category_id, "brand_id": brand_id, "sort": sort},
        ),
        format,
        "export-conditionnements-codes",
    )
