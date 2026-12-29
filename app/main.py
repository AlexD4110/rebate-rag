"""FastAPI routes. All logic lives behind `service.py`."""

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from rebate_rag.generate.answerer import Answer
from rebate_rag.generate.llm import LLMError
from rebate_rag.models import Record, Utility, ZipCode
from rebate_rag.service import (
    AskRequest,
    IndexNotBuiltError,
    Meta,
    ProgramsRequest,
    ProgramsResponse,
    Service,
    UnknownIncomeBandError,
    build_service,
)

log = logging.getLogger("rebate_rag.web")
STATIC = Path(__file__).parent / "static"


class UtilityRequest(Record):
    zip: ZipCode


class UtilityResponse(Record):
    utility: Utility | None


def visitor(request: Request) -> str:
    # Cloud Run's front end appends the caller's address, so only the last entry is trustworthy.
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[-1].strip() or (request.client.host if request.client else "")


def create_app(service: Service) -> FastAPI:
    limiter = service.question_limits()
    app = FastAPI(title="Rebate RAG")
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/meta")
    def meta() -> Meta:
        return service.meta()

    # POST so the ZIP code never lands in a URL or an access log.
    @app.post("/api/utility")
    def utility(request: UtilityRequest) -> UtilityResponse:
        return UtilityResponse(utility=service.utility_for_zip(request.zip))

    @app.post("/api/programs")
    def programs(request: ProgramsRequest) -> ProgramsResponse:
        try:
            return service.find_programs(request)
        except UnknownIncomeBandError as error:
            raise HTTPException(status_code=422, detail="unknown income band") from error

    @app.post("/api/ask")
    def ask(question: AskRequest, request: Request) -> Answer:
        if not limiter.allow(visitor(request)):
            raise HTTPException(status_code=429, detail="question limit reached")
        try:
            return service.ask(question)
        except (IndexNotBuiltError, LLMError) as error:
            # Details go to the log; the visitor gets the friendly message.
            log.error("ask_failed", extra={"error": str(error)})
            raise HTTPException(status_code=503, detail="cannot answer right now") from error

    return app


app = create_app(build_service(Path(__file__).parents[1]))
