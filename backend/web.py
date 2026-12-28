"""Things every web request needs: the visitor's address, safety headers and error alerts."""

import logging
import threading
import time

import httpx
from fastapi import Request

from backend.settings import settings


def client_ip(request: Request) -> str:
    """The visitor's address. Behind a proxy it is in X-Forwarded-For.

    Each proxy adds to the right of that header, and a visitor can put anything on the left,
    so we count from the right past only the proxies we trust.
    """
    if settings.proxy_hops > 0:
        chain = [part.strip() for part in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if part.strip()]
        if len(chain) >= settings.proxy_hops:
            return chain[-settings.proxy_hops]
    return request.client.host if request.client else "unknown"


async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"  # replies hold people's own data
    if settings.environment == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


class ErrorAlerts(logging.Handler):
    """Posts server errors to a chat webhook, at most once every few minutes.

    Only the one-line message is sent: never the traceback, which could hold people's data.
    """

    EVERY_SECONDS = 300

    def __init__(self, url: str):
        super().__init__(level=logging.ERROR)
        self.url = url
        self._next = 0.0

    def emit(self, record: logging.LogRecord) -> None:
        now = time.monotonic()
        if now < self._next:
            return
        self._next = now + self.EVERY_SECONDS
        text = f"Server error: {record.getMessage().splitlines()[0][:300]}"
        threading.Thread(target=self._send, args=(text,), daemon=True).start()

    def _send(self, text: str) -> None:
        try:
            # Slack reads "text" and Discord reads "content".
            httpx.post(self.url, json={"text": text, "content": text}, timeout=10)
        except httpx.HTTPError:
            pass  # logging this would only try to alert again


def start_error_alerts() -> None:
    log = logging.getLogger("uvicorn.error")
    if settings.error_webhook_url and not any(isinstance(h, ErrorAlerts) for h in log.handlers):
        log.addHandler(ErrorAlerts(settings.error_webhook_url))
