"""FastAPI routes. All logic lives behind `service.py`."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from rebate_rag.models import Record, Utility, ZipCode
from rebate_rag.service import (
    Meta,
    ProgramsRequest,
    ProgramsResponse,
    Service,
    UnknownIncomeBandError,
    build_service,
)

STATIC = Path(__file__).parent / "static"


class UtilityRequest(Record):
    zip: ZipCode


class UtilityResponse(Record):
    utility: Utility | None


def create_app(service: Service) -> FastAPI:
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

    return app


app = create_app(build_service(Path(__file__).parents[1]))
