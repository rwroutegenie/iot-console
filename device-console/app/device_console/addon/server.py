"""aiohttp server: ingress UI, JSON API, health endpoint and device proxy."""

from __future__ import annotations

import asyncio
import base64
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, FrozenSet, List, Optional, Set

import aiohttp
from aiohttp import web
from multidict import CIMultiDict

from .. import __version__, helpdocs
from ..core import proxy_rewrite
from ..core.models import Device, DeviceType
from ..core.reachability import acheck_device
from ..core.store import DeviceStore, NotFoundError
from ..core.tree import TreeService
from ..core.vault import CredentialVault, NullVault

log = logging.getLogger("device_console.server")

STATIC_DIR = Path(__file__).resolve().parent / "static"
SUPERVISOR_PEERS = frozenset({"172.30.32.2", "127.0.0.1", "::1"})

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


@dataclass
class ServerConfig:
    store: DeviceStore
    vault: CredentialVault = field(default_factory=NullVault)
    proxy_timeout: float = 30.0
    log_level: str = "info"
    discovery: bool = False
    allowed_peers: Optional[FrozenSet[str]] = None


CONFIG = web.AppKey("config", ServerConfig)
SESSION = web.AppKey("session", aiohttp.ClientSession)
TREE = web.AppKey("tree", TreeService)
OPEN_SOCKETS = web.AppKey("open_sockets", Set[web.WebSocketResponse])


def _json_error(message: str, status: int) -> web.Response:
    return web.json_response({"error": message}, status=status)


@web.middleware
async def guard_middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
    allowed = request.app[CONFIG].allowed_peers
    if allowed is not None and request.remote not in allowed:
        return web.Response(status=403, text="Forbidden")
    try:
        return await handler(request)
    except NotFoundError as exc:
        return _json_error("not found: " + str(exc), 404)
    except ValueError as exc:
        return _json_error(str(exc), 400)


# ----- simple endpoints -----


async def health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "version": __version__})


async def index(request: web.Request) -> web.StreamResponse:
    return web.FileResponse(STATIC_DIR / "index.html")


async def get_settings(request: web.Request) -> web.Response:
    config = request.app[CONFIG]
    return web.json_response(
        {
            "log_level": config.log_level,
            "proxy_timeout": config.proxy_timeout,
            "discovery": config.discovery,
            "has_default_credentials": config.vault.default() is not None,
            "version": __version__,
        }
    )


async def help_pages(request: web.Request) -> web.Response:
    query = request.query.get("q", "")
    pages = helpdocs.search(query)
    return web.json_response(
        [{"slug": page.slug, "title": page.title, "markdown": page.markdown} for page in pages]
    )


# ----- tree API -----


async def get_tree(request: web.Request) -> web.Response:
    return web.json_response({"nodes": request.app[TREE].to_json(), "version": __version__})


async def _body(request: web.Request) -> Dict[str, Any]:
    try:
        data = await request.json()
    except ValueError as exc:
        raise ValueError("Body must be JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("Body must be a JSON object")
    return data


async def create_group(request: web.Request) -> web.Response:
    data = await _body(request)
    group = request.app[TREE].add_group(str(data.get("name", "")), data.get("parent_id"))
    return web.json_response(group.to_dict(), status=201)


async def patch_group(request: web.Request) -> web.Response:
    tree = request.app[TREE]
    group_id = request.match_info["id"]
    data = await _body(request)
    group = tree.store.get_group(group_id)
    if "name" in data:
        group = tree.rename_group(group_id, str(data["name"]))
    if "parent_id" in data:
        group = tree.move_group(group_id, data["parent_id"])
    return web.json_response(group.to_dict())


async def delete_group(request: web.Request) -> web.Response:
    request.app[TREE].delete_group(request.match_info["id"])
    return web.json_response({"ok": True})


async def create_device(request: web.Request) -> web.Response:
    data = await _body(request)
    data.pop("id", None)
    device = request.app[TREE].add_device(Device.from_dict(data))
    return web.json_response(device.to_dict(), status=201)


async def get_device(request: web.Request) -> web.Response:
    device = request.app[TREE].store.get_device(request.match_info["id"])
    return web.json_response(device.to_dict())


async def patch_device(request: web.Request) -> web.Response:
    tree = request.app[TREE]
    data = await _body(request)
    current = tree.store.get_device(request.match_info["id"])
    merged = current.to_dict()
    for key, value in data.items():
        if key in merged and key not in ("id", "position"):
            merged[key] = value
    device = tree.update_device(Device.from_dict(merged))
    return web.json_response(device.to_dict())


async def delete_device(request: web.Request) -> web.Response:
    request.app[TREE].delete_device(request.match_info["id"])
    return web.json_response({"ok": True})


async def device_status(request: web.Request) -> web.Response:
    device = request.app[TREE].store.get_device(request.match_info["id"])
    result = await acheck_device(device, timeout=3.0)
    return web.json_response(result.to_dict())


async def device_types(request: web.Request) -> web.Response:
    return web.json_response([{"value": item.value, "label": item.label} for item in DeviceType])


# ----- proxy -----


def _ingress_prefix(request: web.Request, device: Device) -> str:
    ingress = request.headers.get("X-Ingress-Path", "").rstrip("/")
    return "{}/device/{}".format(ingress, device.id)


def _upstream_path(request: web.Request, device: Device) -> str:
    marker = "/device/" + device.id
    raw = request.raw_path
    index_at = raw.find(marker)
    rest = raw[index_at + len(marker) :] if index_at >= 0 else "/"
    if not rest.startswith("/"):
        rest = "/" + rest
    return rest


def _auth_header(config: ServerConfig, device: Device) -> Optional[str]:
    credentials = config.vault.resolve(device)
    if credentials is None:
        return None
    raw = "{}:{}".format(credentials.username, credentials.password).encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _error_page(title: str, detail: str, status: int) -> web.Response:
    body = (
        "<!doctype html><meta charset=utf-8><title>{t}</title>"
        "<body style='font-family:sans-serif;padding:2em'><h2>{t}</h2><p>{d}</p>"
        "<p>Use <b>Open in new tab</b> in the toolbar, or check that the device is reachable.</p>"
    ).format(t=_escape(title), d=_escape(detail))
    return web.Response(text=body, status=status, content_type="text/html")


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def proxy_redirect(request: web.Request) -> web.StreamResponse:
    device = request.app[TREE].store.get_device(request.match_info["id"])
    prefix = _ingress_prefix(request, device)
    target = prefix + "/" + (("?" + request.query_string) if request.query_string else "")
    raise web.HTTPFound(target)


async def proxy_handler(request: web.Request) -> web.StreamResponse:
    config = request.app[CONFIG]
    device = config.store.get_device(request.match_info["id"])
    if request.headers.get("Upgrade", "").lower() == "websocket":
        return await _proxy_websocket(request, device)
    return await _proxy_http(request, device)


async def _proxy_http(request: web.Request, device: Device) -> web.StreamResponse:
    config = request.app[CONFIG]
    session = request.app[SESSION]
    prefix = _ingress_prefix(request, device)
    origin = device.base_url
    url = origin + _upstream_path(request, device)
    headers = CIMultiDict(proxy_rewrite.build_upstream_headers(request.headers.items(), origin, device.netloc))
    auth = _auth_header(config, device)
    if auth is not None and "Authorization" not in headers:
        headers["Authorization"] = auth
    data = await request.read() if request.can_read_body else None
    try:
        upstream = await session.request(
            request.method,
            url,
            headers=headers,
            data=data,
            allow_redirects=False,
            ssl=device.scheme != "https",
        )
    except asyncio.TimeoutError:
        return _error_page("Device timed out", device.address, 504)
    except aiohttp.ClientError as exc:
        return _error_page("Cannot reach device", "{}: {}".format(device.address, exc), 502)
    async with upstream:
        kind = proxy_rewrite.kind_of(upstream.headers.get("Content-Type", ""))
        rewrite = kind != "other" and request.method != "HEAD" and upstream.status not in (204, 304)
        out_headers = proxy_rewrite.transform_response_headers(upstream.headers.items(), prefix, origin, rewrite)
        if rewrite:
            raw = await upstream.read()
            charset = upstream.get_encoding() or "utf-8"
            try:
                text = raw.decode(charset)
            except (LookupError, UnicodeDecodeError):
                charset = "utf-8"
                text = raw.decode("utf-8", errors="replace")
            body = proxy_rewrite.rewrite_body(text, kind, prefix, origin).encode(charset, errors="replace")
            response = web.Response(status=upstream.status, body=body)
            _apply_headers(response, out_headers)
            return response
        stream = web.StreamResponse(status=upstream.status)
        _apply_headers(stream, out_headers)
        await stream.prepare(request)
        async for chunk in upstream.content.iter_chunked(16384):
            await stream.write(chunk)
        await stream.write_eof()
        return stream


def _apply_headers(response: web.StreamResponse, items: List[Any]) -> None:
    for name, value in items:
        if name.lower() == "set-cookie":
            response.headers.add(name, value)
        else:
            response.headers[name] = value


async def _proxy_websocket(request: web.Request, device: Device) -> web.StreamResponse:
    config = request.app[CONFIG]
    session = request.app[SESSION]
    scheme = "wss" if device.scheme == "https" else "ws"
    url = "{}://{}{}".format(scheme, device.netloc, _upstream_path(request, device))
    protocols = [item.strip() for item in request.headers.get("Sec-WebSocket-Protocol", "").split(",") if item.strip()]
    server_ws = web.WebSocketResponse(protocols=protocols)
    await server_ws.prepare(request)
    request.app[OPEN_SOCKETS].add(server_ws)
    headers = {"Origin": device.base_url}
    auth = _auth_header(config, device)
    if auth is not None:
        headers["Authorization"] = auth
    try:
        client_ws = await session.ws_connect(
            url,
            protocols=protocols,
            headers=headers,
            ssl=device.scheme != "https",
        )
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        log.warning("websocket upstream failed", extra={"fields": {"device": device.id, "error": str(exc)}})
        await server_ws.close(code=aiohttp.WSCloseCode.INTERNAL_ERROR)
        request.app[OPEN_SOCKETS].discard(server_ws)
        return server_ws

    async def pump(source: Any, target: Any) -> None:
        async for message in source:
            if message.type == aiohttp.WSMsgType.TEXT:
                await target.send_str(message.data)
            elif message.type == aiohttp.WSMsgType.BINARY:
                await target.send_bytes(message.data)
            else:
                break

    tasks = [
        asyncio.ensure_future(pump(server_ws, client_ws)),
        asyncio.ensure_future(pump(client_ws, server_ws)),
    ]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await client_ws.close()
        await server_ws.close()
        request.app[OPEN_SOCKETS].discard(server_ws)
    return server_ws


# ----- lifecycle -----


async def _on_startup(app: web.Application) -> None:
    config = app[CONFIG]
    timeout = aiohttp.ClientTimeout(total=None, connect=config.proxy_timeout, sock_read=config.proxy_timeout)
    app[SESSION] = aiohttp.ClientSession(timeout=timeout, cookie_jar=aiohttp.DummyCookieJar(), auto_decompress=True)


async def _on_shutdown(app: web.Application) -> None:
    sockets = list(app[OPEN_SOCKETS])
    for socket in sockets:
        await socket.close(code=aiohttp.WSCloseCode.GOING_AWAY, message=b"server shutdown")
    log.info("closed %d proxied websocket(s)", len(sockets))


async def _on_cleanup(app: web.Application) -> None:
    await app[SESSION].close()
    app[CONFIG].store.close()
    log.info("shutdown complete")


def create_app(config: ServerConfig) -> web.Application:
    app = web.Application(middlewares=[guard_middleware], client_max_size=64 * 1024 * 1024)
    app[CONFIG] = config
    app[TREE] = TreeService(config.store)
    app[OPEN_SOCKETS] = set()
    app.on_startup.append(_on_startup)
    app.on_shutdown.append(_on_shutdown)
    app.on_cleanup.append(_on_cleanup)
    app.router.add_get("/health", health)
    app.router.add_get("/", index)
    app.router.add_static("/static", STATIC_DIR)
    app.router.add_get("/api/tree", get_tree)
    app.router.add_get("/api/settings", get_settings)
    app.router.add_get("/api/help", help_pages)
    app.router.add_get("/api/types", device_types)
    app.router.add_post("/api/groups", create_group)
    app.router.add_patch("/api/groups/{id}", patch_group)
    app.router.add_delete("/api/groups/{id}", delete_group)
    app.router.add_post("/api/devices", create_device)
    app.router.add_get("/api/devices/{id}", get_device)
    app.router.add_patch("/api/devices/{id}", patch_device)
    app.router.add_delete("/api/devices/{id}", delete_device)
    app.router.add_post("/api/devices/{id}/status", device_status)
    app.router.add_route("*", "/device/{id}", proxy_redirect)
    app.router.add_route("*", "/device/{id}/{tail:.*}", proxy_handler)
    return app
