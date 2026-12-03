"""One shared HTTP client, so connections are reused between questions."""

import httpx

_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient()
    return _client


async def close_client() -> None:
    if _client is not None and not _client.is_closed:
        await _client.aclose()
