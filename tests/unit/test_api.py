from datetime import date
from typing import cast

from fastapi.testclient import TestClient

from app.main import create_app
from rebate_rag.service import Meta, ProgramsRequest, ProgramsResponse, Service


class FakeService:
    def meta(self) -> Meta:
        return Meta(last_refreshed=date(2026, 1, 1), income_bands=[], sample_questions=[])

    def utility_for_zip(self, zip_code: str) -> str:
        return "PGE"

    def find_programs(self, request: ProgramsRequest) -> ProgramsResponse:
        return ProgramsResponse(in_territory=True, programs=[])


client = TestClient(create_app(cast(Service, FakeService())))
FORM = {"zip": "94110", "utility": "PGE", "household_size": 3, "income_band": "x"}


def test_page_and_assets_are_served() -> None:
    assert "Rebate RAG" in client.get("/").text
    for name in ("styles.css", "app.js", "fonts/InstrumentSans.ttf"):
        assert client.get(f"/static/{name}").status_code == 200


def test_routes_return_the_service_answer() -> None:
    assert client.get("/api/meta").json()["last_refreshed"] == "2026-01-01"
    assert client.post("/api/utility", json={"zip": "94110"}).json() == {"utility": "PGE"}
    assert client.post("/api/programs", json=FORM).json() == {"in_territory": True, "programs": []}


def test_bad_input_is_rejected() -> None:
    assert client.post("/api/programs", json=FORM | {"zip": "1"}).status_code == 422
    assert client.post("/api/programs", json=FORM | {"household_size": 9}).status_code == 422
