from device_console import __version__
from device_console.addon.server import ServerConfig, create_app
from device_console.core.store import DeviceStore


async def test_health(aiohttp_client):
    client = await aiohttp_client(create_app(ServerConfig(store=DeviceStore(":memory:"))))
    response = await client.get("/health")
    assert response.status == 200
    assert await response.json() == {"status": "ok", "version": __version__}


async def test_peer_guard(aiohttp_client):
    config = ServerConfig(store=DeviceStore(":memory:"), allowed_peers=frozenset({"203.0.113.9"}))
    client = await aiohttp_client(create_app(config))
    assert (await client.get("/health")).status == 403


async def test_tree_api(aiohttp_client):
    client = await aiohttp_client(create_app(ServerConfig(store=DeviceStore(":memory:"))))
    group = await (await client.post("/api/groups", json={"name": "Lounge"})).json()
    created = await client.post(
        "/api/devices", json={"name": "Strip", "host": "10.0.0.5", "type": "wled", "group_id": group["id"]}
    )
    assert created.status == 201
    tree = await (await client.get("/api/tree")).json()
    assert tree["nodes"][0]["children"][0]["name"] == "Strip"
    bad = await client.post("/api/devices", json={"name": "", "host": "h"})
    assert bad.status == 400
    missing = await client.delete("/api/devices/nope")
    assert missing.status == 404
    moved = await client.patch("/api/devices/" + created_id(tree), json={"group_id": None})
    assert moved.status == 200


def created_id(tree):
    return tree["nodes"][0]["children"][0]["id"]
