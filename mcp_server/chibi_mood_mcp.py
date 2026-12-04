"""Compact stdio MCP tools for the local Chibi Hive hub."""

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hub.focus import candidate_window, parent_window, window_pid
from hub.runtime import endpoint, verified_connection
from hub.state import HARNESSES, MOODS

VERSIONS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}
KINDS = ("coding", "research", "terminal", "thinking")
STRING = {"type": "string"}
HARNESS = {**STRING, "enum": list(HARNESSES)}


def tool(name, description, required, **properties):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": required}}


TOOLS = {spec["name"]: spec for spec in (
    tool("chibi_start", "Start: h harness, t title, s session, k kind.", ["h"],
         h=HARNESS, t=STRING, s=STRING, k={**STRING, "enum": list(KINDS)}),
    tool("chibi_done", "Finish: h harness, m summary, need input, s session.", ["h"],
         h=HARNESS, m=STRING, need={"type": "boolean"}, s=STRING),
    tool("set_chibi_mood", "Set mood briefly.", ["harness", "mood", "speech"],
         harness=HARNESS, mood={**STRING, "enum": sorted(MOODS)}, speech=STRING,
         duration_sec={"type": "number"}),
)}


def post(path, payload):
    address = endpoint()
    if address is None:
        return True, "hub offline"
    connection = None
    try:
        connection, headers = verified_connection(address)
        connection.request("POST", path, json.dumps(payload), headers={**headers, "Connection": "close"})
        status = connection.getresponse().status
        return (False, "ok") if status == 200 else (True, "hub rejected")
    except (OSError, ValueError):
        return True, "hub offline"
    finally:
        if connection:
            connection.close()


def valid_arguments(spec, args):
    if not isinstance(args, dict):
        return False
    schema = spec["inputSchema"]
    properties = schema["properties"]
    if not set(schema["required"]) <= args.keys() <= properties.keys():
        return False
    types = {"string": (str,), "boolean": (bool,), "number": (float, int)}
    return all(type(value) in types[properties[key]["type"]]
               and ("enum" not in properties[key] or value in properties[key]["enum"])
               for key, value in args.items())


def call(name, args):
    if name == "set_chibi_mood":
        return post("/api/mood", args)
    event = {"harness": args["h"]}
    if args.get("s"):
        event["session_id"] = args["s"]
    if name == "chibi_start":
        event["status"] = "working"
        if "k" in args:
            event["activity_kind"] = args["k"]
        if "t" in args:
            event["title"] = args["t"]
    else:
        event.update(status="needs_input" if args.get("need") else "done", unread=True,
                     new_notification=True)
        if "m" in args:
            event["speech"] = args["m"]
    hwnd, pid, title = parent_window(os.getppid())
    if not hwnd:
        hwnd = candidate_window({"harness": args["h"], "cwd": os.getcwd()})
        if hwnd:
            pid = window_pid(hwnd)
    if hwnd:
        event.update(hwnd=hwnd, pid=pid, window_title=title)
    return post("/api/mcp-event", event)


def error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def handle(request):
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        return error(None, -32600, "Invalid Request")
    if "id" not in request:
        return None
    method, request_id = request["method"], request["id"]
    params = request.get("params", {})
    if not isinstance(params, dict):
        return error(request_id, -32602, "Invalid params")
    if method == "initialize":
        version = params.get("protocolVersion")
        result = {"protocolVersion": version if isinstance(version, str) and version in VERSIONS else "2025-11-25",
                  "capabilities": {"tools": {}}, "serverInfo": {"name": "chibi-hive-mood", "version": "2.0.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": list(TOOLS.values())}
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments")
        spec = TOOLS.get(name) if isinstance(name, str) else None
        if not spec or not valid_arguments(spec, args):
            return error(request_id, -32602, "Invalid arguments")
        failed, message = call(name, args)
        result = {"content": [{"type": "text", "text": message}]}
        if failed:
            result["isError"] = True
    else:
        return error(request_id, -32601, "Method not found")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def main():
    for line in sys.stdin.buffer:
        try:
            response = handle(json.loads(line))
        except (ValueError, RecursionError):
            response = error(None, -32700, "Parse error")
        if response is not None:
            print(json.dumps(response, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
