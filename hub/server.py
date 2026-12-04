"""Small, native-client loopback API. No CORS or browser-origin mutations."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from hmac import compare_digest
from threading import Thread

from hub.focus import FocusManager
from hub.runtime import DESCRIPTOR, HOST, PORT, TOKEN_HEADER
from hub.state import HARNESSES

class HubServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, state, port=PORT, focus=None, token=None):
        self.state = state
        self.focus = focus or FocusManager(state)
        self.token = token
        super().__init__((HOST, port), HubHandler)

    def start(self):
        thread = Thread(target=self.serve_forever, name="hub-http", daemon=True)
        thread.start()
        return thread


class PublishedHub:
    """Prefer the specified port without connecting producers to an unrelated listener."""

    def __init__(self, state, descriptor=DESCRIPTOR):
        from secrets import token_hex
        import errno

        self.token = token_hex(24)
        self.descriptor = descriptor
        try:
            self.server = HubServer(state, token=self.token)
        except OSError as exc:
            if exc.errno not in {errno.EADDRINUSE, 10048} and getattr(exc, "winerror", None) != 10048:
                raise
            self.server = HubServer(state, port=0, token=self.token)
        self.thread = self.server.start()
        temporary = descriptor.with_name(".hub_runtime.tmp")
        try:
            temporary.write_text(json.dumps({"port": self.server.server_port, "token": self.token}), encoding="utf-8")
            temporary.replace(descriptor)
        except OSError:
            self.close()
            raise
        finally:
            temporary.unlink(missing_ok=True)

    def close(self):
        try:
            current = json.loads(self.descriptor.read_bytes())
            if current.get("token") == self.token:
                self.descriptor.unlink(missing_ok=True)
        except (OSError, ValueError, AttributeError):
            pass
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class HubHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass

    def setup(self):
        self.request.settimeout(1)
        super().setup()

    def log_message(self, format, *args):
        pass

    def reply(self, status, value, ready=False):
        data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if ready:
                self.send_header("X-Chibi-Hive-Ready", "1")
            self._headers_buffer.append(b"\r\n")
            if self.command != "HEAD":
                self._headers_buffer.append(data)
            self.flush_headers()
        except OSError:
            pass

    def native_request(self):
        port = self.server.server_port
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        return self.headers.get("Host", "").lower() in hosts and not (
            self.headers.get("Origin") or self.headers.get("Sec-Fetch-Site")
        )

    def authorized(self):
        supplied = self.headers.get(TOKEN_HEADER, "")
        return self.server.token is None or compare_digest(supplied.encode("latin-1"), self.server.token.encode("ascii"))

    def do_GET(self):
        if not self.native_request():
            return self.reply(403, {"error": "loopback clients only"})
        state = self.server.state
        if self.path == "/api/health":
            self.reply(200, {"ok": True}, ready=self.authorized())
        elif not self.authorized():
            self.reply(403, {"error": "invalid hub token"})
        elif self.path == "/api/state":
            self.reply(200, state.snapshot())
        elif self.path == "/api/focus-queue":
            self.reply(200, {"requests": state.pending_focus()})
        else:
            self.reply(404, {"error": "unknown endpoint"})

    def do_HEAD(self):
        if self.path == "/api/health":
            self.do_GET()
        else:
            self.reply(404, {"error": "unknown endpoint"})

    def do_POST(self):
        if not self.native_request() or not self.authorized():
            self.close_connection = True
            return self.reply(403, {"error": "loopback clients only"})
        if self.headers.get_content_type() != "application/json":
            self.close_connection = True
            return self.reply(415, {"error": "application/json required"})
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= 65536:
                self.close_connection = True
                return self.reply(413, {"error": "invalid request size"})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("expected an object")
            code, result = self.dispatch(data)
        except (ValueError, TypeError, OverflowError, OSError, RecursionError) as exc:
            code, result = 400, {"error": str(exc)}
        self.reply(code, result)

    def dispatch(self, data):
        state = self.server.state
        if self.path == "/api/event":
            return 200, {"ok": True, "session": state.ingest(data)}
        if self.path == "/api/mcp-event":
            return 200, {"ok": True, "session": state.ingest_mcp(data)}
        if self.path == "/api/ack":
            if isinstance(data.get("session_id"), str):
                count = state.mark_read(data["session_id"])
            elif data.get("harness") in HARNESSES:
                count = state.mark_harness_read(data["harness"])
            else:
                raise ValueError("session_id or harness required")
            return 200, {"ok": True, "marked": count}
        if self.path == "/api/mood":
            state.set_mood(data.get("harness"), data.get("mood"), data.get("speech", ""), data.get("duration_sec", 8))
            return 200, {"ok": True}
        if self.path == "/api/focus":
            session_id = data.get("session_id")
            if not isinstance(session_id, str):
                raise ValueError("session_id required")
            result = self.server.focus.focus(session_id)
            return (200, result) if result is not None else (404, {"error": "session not found"})
        if self.path == "/api/focus-queue/ack":
            request_id = data.get("request_id")
            if not isinstance(request_id, str):
                raise ValueError("request_id required")
            return 200, {"ok": state.ack_focus(request_id)}
        return 404, {"error": "unknown endpoint"}
