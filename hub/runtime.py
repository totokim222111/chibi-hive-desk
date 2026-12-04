"""Discover the live desktop hub from a per-launch, local runtime descriptor."""

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DESCRIPTOR = ROOT / "hub_runtime.json"
TOKEN_HEADER = "X-Chibi-Hive-Token"
HOST = "127.0.0.1"
PORT = 48731


def endpoint():
    try:
        with DESCRIPTOR.open("rb") as handle:
            data = json.loads(handle.read(4096))
        port, token = data["port"], data["token"]
        if type(port) is int and 1 <= port <= 65535 and isinstance(token, str) and re.fullmatch(r"[a-f0-9]{48}", token):
            return port, token
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def verified_connection(address, timeout=0.25):
    from http.client import HTTPConnection

    port, token = address
    conn = HTTPConnection(HOST, port, timeout=timeout)
    try:
        conn.request("GET", "/api/health", headers={TOKEN_HEADER: token})
        response = conn.getresponse()
        check = response.getheader("X-Chibi-Hive-Ready")
        if response.status != 200 or check != "1":
            raise ConnectionError("live hub not available")
        response.read()
        return conn, {TOKEN_HEADER: token, "Content-Type": "application/json"}
    except BaseException:
        conn.close()
        raise
