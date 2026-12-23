import aiohttp
from aiohttp import web

from device_console.addon.server import ServerConfig, create_app
from device_console.core.models import Device, DeviceType
from device_console.core.store import DeviceStore
from device_console.core.vault import OptionsVault

INGRESS = {"X-Ingress-Path": "/api/hassio_ingress/TOK"}


def fake_wled() -> web.Application:
    async def index(request):
        html = '<html><head></head><body><script src="/index.js"></script></body></html>'
        return web.Response(
            text=html,
            content_type="text/html",
            headers={
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "frame-ancestors 'none'",
                "Set-Cookie": "sid=1; Path=/",
            },
        )

    async def script(request):
        return web.Response(text='fetch("/json/si")', content_type="application/javascript")

    async def redirect(request):
        raise web.HTTPFound("/index.js")

    async def whoami(request):
        return web.json_response({"auth": request.headers.get("Authorization", ""), "host": request.headers["Host"]})

    async def ws(request):
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        async for message in socket:
            if message.type == aiohttp.WSMsgType.TEXT:
                await socket.send_str("echo:" + message.data)
        return socket

    async def big(request):
        return web.Response(body=b"x" * 200000, content_type="application/octet-stream")

    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/index.js", script)
    app.router.add_get("/go", redirect)
    app.router.add_get("/whoami", whoami)
    app.router.add_get("/ws", ws)
    app.router.add_get("/big", big)
    return app


async def make_client(aiohttp_client, aiohttp_server, vault=None, credentials_ref=""):
    upstream = await aiohttp_server(fake_wled())
    store = DeviceStore(":memory:")
    device = store.add_device(
        Device(
            name="WLED",
            host=upstream.host,
            port=upstream.port,
            type=DeviceType.WLED,
            credentials_ref=credentials_ref,
        )
    )
    config = ServerConfig(store=store, vault=vault) if vault else ServerConfig(store=store)
    client = await aiohttp_client(create_app(config))
    return client, device


async def test_html_rewritten_and_frame_headers_removed(aiohttp_client, aiohttp_server):
    client, device = await make_client(aiohttp_client, aiohttp_server)
    prefix = "/api/hassio_ingress/TOK/device/" + device.id
    response = await client.get("/device/{}/".format(device.id), headers=INGRESS)
    body = await response.text()
    assert response.status == 200
    assert 'src="{}/index.js"'.format(prefix) in body
    assert "data-device-console-shim" in body
    assert "X-Frame-Options" not in response.headers
    assert "Content-Security-Policy" not in response.headers
    assert "Path={}/".format(prefix) in response.headers["Set-Cookie"]


async def test_js_redirect_and_stream(aiohttp_client, aiohttp_server):
    client, device = await make_client(aiohttp_client, aiohttp_server)
    prefix = "/api/hassio_ingress/TOK/device/" + device.id
    script = await client.get("/device/{}/index.js".format(device.id), headers=INGRESS)
    assert await script.text() == 'fetch("{}/json/si")'.format(prefix)
    redirect = await client.get("/device/{}/go".format(device.id), headers=INGRESS, allow_redirects=False)
    assert redirect.status == 302
    assert redirect.headers["Location"] == prefix + "/index.js"
    big = await client.get("/device/{}/big".format(device.id), headers=INGRESS)
    assert len(await big.read()) == 200000


async def test_credentials_injected_and_host_header(aiohttp_client, aiohttp_server):
    vault = OptionsVault({"device_credentials": [{"name": "wled", "username": "u", "password": "p"}]})
    client, device = await make_client(aiohttp_client, aiohttp_server, vault, "wled")
    data = await (await client.get("/device/{}/whoami".format(device.id), headers=INGRESS)).json()
    assert data["auth"] == "Basic dTpw"
    assert data["host"] == device.netloc


async def test_websocket_proxy(aiohttp_client, aiohttp_server):
    client, device = await make_client(aiohttp_client, aiohttp_server)
    async with client.ws_connect("/device/{}/ws".format(device.id)) as socket:
        await socket.send_str("hello")
        reply = await socket.receive(timeout=5)
        assert reply.data == "echo:hello"


async def test_unknown_device_and_unreachable(aiohttp_client, aiohttp_server):
    client, device = await make_client(aiohttp_client, aiohttp_server)
    assert (await client.get("/device/nope/")).status == 404
    dead = await client.post(
        "/api/devices", json={"name": "dead", "host": "127.0.0.1", "port": 9, "type": "generic"}
    )
    dead_id = (await dead.json())["id"]
    response = await client.get("/device/{}/".format(dead_id), headers=INGRESS)
    assert response.status == 502
    assert "Open in new tab" in await response.text()


async def test_redirect_to_trailing_slash(aiohttp_client, aiohttp_server):
    client, device = await make_client(aiohttp_client, aiohttp_server)
    response = await client.get("/device/" + device.id, headers=INGRESS, allow_redirects=False)
    assert response.status == 302
    assert response.headers["Location"] == "/api/hassio_ingress/TOK/device/{}/".format(device.id)
