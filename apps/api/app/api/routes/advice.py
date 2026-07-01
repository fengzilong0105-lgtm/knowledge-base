from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.advice import AdviceGenerateRequest, AdviceReportResponse, PaginatedAdviceReports
from app.services import advice as advice_service
from app.services.policy import AccessContext, get_access_context

router = APIRouter(prefix="/advice", tags=["advice"])


@router.post("/stream")
def generate_advice_stream(
    payload: AdviceGenerateRequest,
    ctx: AccessContext = Depends(get_access_context),
) -> StreamingResponse:
    return StreamingResponse(
        advice_service.iter_advice_stream(ctx, payload),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("", response_model=AdviceReportResponse)
def generate_advice(
    payload: AdviceGenerateRequest,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> AdviceReportResponse:
    return advice_service.generate_advice(db, ctx, payload)


@router.get("", response_model=PaginatedAdviceReports)
def list_reports(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> PaginatedAdviceReports:
    return advice_service.list_advice_reports(db, ctx, skip=skip, limit=limit)


@router.get("/{report_id}", response_model=AdviceReportResponse)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> AdviceReportResponse:
    return advice_service.get_advice_report(db, ctx, report_id)


@router.get("/{report_id}/export")
def export_report(
    report_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> Response:
    report = advice_service.get_advice_report(db, ctx, report_id)
    filename = f"advice-report-{report_id}.md"
    encoded = quote(filename)
    return Response(
        content=report.content,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{encoded}",
        },
    )


@router.delete("/{report_id}", status_code=204)
def delete_report(
    report_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> None:
    advice_service.delete_advice_report(db, ctx, report_id)
