"""Download source documents politely: robots.txt, rate limit, retries, conditional requests."""

import time
import urllib.robotparser
from typing import Protocol
from urllib.parse import urlsplit

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from rebate_rag.models import Record


class FetchError(Exception):
    """A document could not be downloaded."""


class FetchResult(Record):
    content: bytes | None  # None when the server answered 304 Not Modified
    content_type: str = ""
    etag: str | None = None
    last_modified: str | None = None


class Fetcher(Protocol):
    def fetch(self, url: str, etag: str | None, last_modified: str | None) -> FetchResult: ...


class _Retryable(Exception):
    pass


class HttpFetcher:
    def __init__(
        self,
        user_agent: str,
        timeout: float,
        attempts: int,
        seconds_between_requests: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._user_agent = user_agent
        self._attempts = attempts
        self._interval = seconds_between_requests
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def fetch(self, url: str, etag: str | None, last_modified: str | None) -> FetchResult:
        if not self._allowed(url):
            raise FetchError(f"{url}: disallowed by robots.txt; download it by hand")
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        response = self._get(url, headers)
        if response.status_code == 304:
            return FetchResult(content=None, etag=etag, last_modified=last_modified)
        if response.status_code != 200:
            raise FetchError(f"{url}: HTTP {response.status_code}")
        return FetchResult(
            content=response.content,
            content_type=response.headers.get("content-type", ""),
            etag=response.headers.get("etag"),
            last_modified=response.headers.get("last-modified"),
        )

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            response = self._get(f"{host}/robots.txt", {})
            parser = urllib.robotparser.RobotFileParser()
            if response.status_code == 200:
                parser.parse(response.text.splitlines())
            elif response.status_code in (401, 403):
                parser.parse(["User-agent: *", "Disallow: /"])
            elif response.status_code < 500:
                parser.parse([])  # no robots.txt means no restrictions
            else:
                raise FetchError(f"{host}/robots.txt: HTTP {response.status_code}")
            self._robots[host] = parser
        return self._robots[host].can_fetch(self._user_agent, url)

    def _get(self, url: str, headers: dict[str, str]) -> httpx.Response:
        @retry(
            retry=retry_if_exception_type(_Retryable),
            stop=stop_after_attempt(self._attempts),
            wait=wait_exponential(),
            reraise=True,
        )
        def attempt() -> httpx.Response:
            self._wait(urlsplit(url).netloc)
            try:
                response = self._client.get(url, headers=headers)
            except httpx.HTTPError as error:
                raise _Retryable(f"{url}: {error}") from error
            if response.status_code == 429 or response.status_code >= 500:
                raise _Retryable(f"{url}: HTTP {response.status_code}")
            return response

        try:
            return attempt()
        except _Retryable as error:
            raise FetchError(str(error)) from error

    def _wait(self, host: str) -> None:
        elapsed = time.monotonic() - self._last_request.get(host, float("-inf"))
        if elapsed < self._interval:
            time.sleep(self._interval - elapsed)
        self._last_request[host] = time.monotonic()
