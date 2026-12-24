"""Scan an IP subnet for devices that answer on the web port (no Qt)."""

from __future__ import annotations

import ipaddress
import logging
import socket
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, List, Optional

from .discovery import Found
from .identify import ResolveError, resolve_identity
from .models import DeviceType

MAX_HOSTS = 1024
WEB_PORT = 80

log = logging.getLogger("iot_console.scan")

Progress = Callable[[int, int], None]


def local_subnet() -> str:
    """Best guess at this machine's /24, for use as the default in the scan dialog."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            address = probe.getsockname()[0]
    except OSError:
        return "192.168.1.0/24"
    network = ipaddress.ip_network(address + "/24", strict=False)
    return str(network)


def parse_subnet(text: str) -> List[str]:
    """Return the host addresses in a CIDR range like 192.168.1.0/24."""
    try:
        network = ipaddress.ip_network(text.strip(), strict=False)
    except ValueError as exc:
        raise ValueError("Enter a subnet like 192.168.1.0/24") from exc
    if network.version != 4:
        raise ValueError("Only IPv4 subnets are supported")
    count = network.num_addresses
    if count > MAX_HOSTS + 2:
        raise ValueError("That is too many addresses; use a /22 or smaller (at most {} hosts)".format(MAX_HOSTS))
    return [str(address) for address in network.hosts()]


def probe_host(host: str, connect_timeout: float, api_timeout: float) -> Optional[Found]:
    """Return a Found if the host serves HTTP, with its name and type where they can be learned."""
    try:
        socket.create_connection((host, WEB_PORT), timeout=connect_timeout).close()
    except OSError:
        return None
    try:
        identity = resolve_identity(host, WEB_PORT, "http", api_timeout)
    except ResolveError as exc:
        log.info("%s: type unknown: %s", host, exc)
        return Found(host, host, WEB_PORT, DeviceType.GENERIC, "scan")
    name = identity.name or identity.hostname or host
    return Found(name, host, WEB_PORT, identity.type, "scan")


def scan_subnet(
    subnet: str,
    progress: Optional[Progress] = None,
    cancel: Optional[threading.Event] = None,
    connect_timeout: float = 1.0,
    api_timeout: float = 5.0,
    workers: int = 64,
) -> List[Found]:
    hosts = parse_subnet(subnet)
    found: List[Found] = []
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(probe_host, host, connect_timeout, api_timeout) for host in hosts]
        for future in as_completed(futures):
            if cancel is not None and cancel.is_set():
                for pending in futures:
                    pending.cancel()
                break
            done += 1
            result = future.result()
            if result is not None:
                found.append(result)
            if progress is not None:
                progress(done, len(hosts))
    found.sort(key=lambda item: tuple(int(part) for part in item.host.split(".")))
    return found
