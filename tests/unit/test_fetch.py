import httpx
import pytest

from rebate_rag.ingest.fetch import FetchError, HttpFetcher


def fetcher(handler: httpx.MockTransport) -> HttpFetcher:
    return HttpFetcher("test-agent", 1, 2, 0, transport=handler)


def site(robots: int = 404, rules: str = "", status: int = 200) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(robots, text=rules)
        if request.headers.get("if-none-match") == "v1":
            return httpx.Response(304)
        return httpx.Response(status, content=b"page", headers={"etag": "v1"})

    return httpx.MockTransport(handle)


def test_missing_robots_file_allows_fetching() -> None:
    result = fetcher(site()).fetch("https://example.org/a", None, None)
    assert (result.content, result.etag) == (b"page", "v1")


def test_stored_etag_gets_not_modified() -> None:
    assert fetcher(site()).fetch("https://example.org/a", "v1", None).content is None


@pytest.mark.parametrize(
    ("transport", "message"),
    [
        (site(200, "User-agent: *\nDisallow: /"), "robots"),
        (site(403), "robots"),
        (site(status=404), "404"),
    ],
)
def test_refusals_and_errors(transport: httpx.MockTransport, message: str) -> None:
    with pytest.raises(FetchError, match=message):
        fetcher(transport).fetch("https://example.org/a", None, None)
