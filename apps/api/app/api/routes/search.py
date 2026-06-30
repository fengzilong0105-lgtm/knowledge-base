from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.search import (
    RetrievalEvalRequest,
    RetrievalEvalResponse,
    SearchOptionsResponse,
    SearchRequest,
    SearchResponse,
)
from app.services import search as search_service
from app.services.policy import AccessContext, get_access_context

router = APIRouter(prefix="/search", tags=["search"])


@router.post("", response_model=SearchResponse)
def search(
    payload: SearchRequest,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> SearchResponse:
    return search_service.search_knowledge(db, ctx, payload)


@router.get("/options", response_model=SearchOptionsResponse)
def search_options(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> SearchOptionsResponse:
    return SearchOptionsResponse(**search_service.get_search_options(db, ctx))


@router.post("/eval", response_model=RetrievalEvalResponse)
def search_eval(
    payload: RetrievalEvalRequest,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> RetrievalEvalResponse:
    return search_service.run_retrieval_eval(db, ctx, payload)
