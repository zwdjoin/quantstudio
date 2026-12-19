"""Local, read-only foundation service for synthetic daily bar previews."""
import asyncio
import ipaddress
import platform
import re
import secrets

from fastapi import FastAPI, Request
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from .contracts import Capabilities, Error, Health
from .platform import capabilities
from .preview import MAX_BYTES, preview
from .protocol import MAX_RESPONSE, preview_token

MAX_BODY = MAX_BYTES
LOCAL_HOST = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", re.I)
JSON_TYPE = re.compile(r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?', re.I)


def error(code, status):
    return JSONResponse(Error(code=code).model_dump(), status_code=status)


def single(headers, key):
    values = headers.getlist(key)
    return values[0] if len(values) == 1 else ""


def loopback(address):
    if not address:
        return False
    try:
        return ipaddress.ip_address(address[0]).is_loopback
    except ValueError:
        return False


async def read_body(receive):
    # Count the bytes actually delivered, even without Content-Length.
    body = bytearray()
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return None
        chunk = message.get("body", b"")
        if len(body) + len(chunk) > MAX_BODY:
            raise OverflowError
        body.extend(chunk)
        if not message.get("more_body", False):
            return bytes(body)


class Boundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if not LOCAL_HOST.fullmatch(single(headers, "host")):
            await error("HOST_DENIED", 400)(scope, receive, send)
            return
        if not loopback(scope.get("client")):
            await error("LOCAL_ONLY", 403)(scope, receive, send)
            return
        if "origin" in headers:
            await error("ORIGIN_DENIED", 403)(scope, receive, send)
            return

        length = single(headers, "content-length") if "content-length" in headers else None
        if length is not None:
            if not re.fullmatch(r"[0-9]{1,10}", length) or int(length) > MAX_BODY:
                await error("REQUEST_TOO_LARGE", 413)(scope, receive, send)
                return
            if "transfer-encoding" in headers:
                await error("INVALID_INPUT", 400)(scope, receive, send)
                return
        try:
            raw = await asyncio.wait_for(read_body(receive), timeout=5)
        except asyncio.TimeoutError:
            await error("REQUEST_TIMEOUT", 408)(scope, receive, send)
            return
        except OverflowError:
            await error("REQUEST_TOO_LARGE", 413)(scope, receive, send)
            return
        if raw is None:
            return
        if length is not None and int(length) != len(raw):
            await error("INVALID_INPUT", 400)(scope, receive, send)
            return

        async def replay():
            nonlocal raw
            if raw is None:
                return await receive()
            chunk, raw = raw, None
            return {"type": "http.request", "body": chunk, "more_body": False}

        await self.app(scope, replay, send)


def create_app():
    app = FastAPI(title="PFRT foundation", version="0.1.0.dev0", docs_url=None,
                  redoc_url=None, openapi_url=None, redirect_slashes=False)
    app.add_middleware(Boundary)

    @app.get("/capabilities", response_model=Capabilities)
    def get_capabilities():
        return Capabilities(**capabilities(platform.system()).__dict__)

    @app.get("/health", response_model=Health)
    def health():
        return Health()

    @app.post("/preview")
    async def preview_file(request: Request):
        token = preview_token()
        if token is None:
            return error("NOT_ENABLED", 503)
        auth = single(request.headers, "authorization")
        if not auth.isascii() or not secrets.compare_digest(auth, "Bearer " + token):
            return error("UNAUTHORIZED", 401)
        if request.scope["query_string"]:
            return error("INVALID_INPUT", 422)
        content_type = single(request.headers, "content-type")
        if not JSON_TYPE.fullmatch(content_type) or "content-encoding" in request.headers:
            return error("JSON_REQUIRED", 415)
        as_of = single(request.headers, "x-as-of")
        if not as_of:
            return error("TIME_REQUIRED", 422)
        try:
            response = JSONResponse(preview(await request.body(), as_of))
        except (ValueError, TypeError, RecursionError, OverflowError):
            return error("INVALID_INPUT", 422)
        if len(response.body) > MAX_RESPONSE:
            return error("RESPONSE_TOO_LARGE", 413)
        return response

    return app
