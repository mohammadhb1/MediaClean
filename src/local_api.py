"""Opt-in loopback bridge. Only the desktop can authorize a proposal.
No endpoints take file paths, commands, provider keys or output locations.
"""
import json
import re
import secrets
import socket
import socketserver
import threading
import time

TAGS = frozenset(("artist", "album", "title", "genre", "year", "composer"))
FILTERS = frozenset(("sites", "handles", "emails"))
TRIM = frozenset(("trimFirst", "trimLast"))
MAX_BODY = 16384


def proposal(data, shared):
    if not isinstance(data, dict) or set(data) != {"targets", "edits"}:
        raise ValueError
    targets, edits = data["targets"], data["edits"]
    if (not isinstance(targets, list) or not 1 <= len(targets) <= 100
            or any(type(i) is not int or i not in shared for i in targets)
            or len(set(targets)) != len(targets) or not isinstance(edits, dict) or not edits):
        raise ValueError
    if edits.keys() - FILTERS - TRIM - {"fields"}:
        raise ValueError
    for key in FILTERS & edits.keys():
        if type(edits[key]) is not bool:
            raise ValueError
    for key in TRIM & edits.keys():
        if type(edits[key]) is not int or not 0 <= edits[key] <= 10000:
            raise ValueError
    if "fields" in edits:
        fields = edits["fields"]
        if not isinstance(fields, dict) or not fields or fields.keys() - TAGS:
            raise ValueError
        for value in fields.values():
            if (not isinstance(value, str) or not value.strip() or len(value) > 256
                    or any(ch in value for ch in "{}") or
                    any(not c.isprintable() and c != "\u200c" for c in value)):
                raise ValueError
    return dict(id=secrets.token_hex(8), status="pending", targets=targets, edits=edits)


class Request(socketserver.StreamRequestHandler):
    timeout = 2

    def handle(self):
        try:
            status, body = self.read_request()
        except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
            status, body = 400, {"error": "Invalid request or unsupported edit"}
        except OSError:
            return
        raw = json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        reason = {200:"OK", 202:"Accepted", 400:"Bad Request", 401:"Unauthorized",
                  404:"Not Found", 409:"Conflict"}[status]
        headers = (f"HTTP/1.1 {status} {reason}\r\nConnection: close\r\n"
                   f"Content-Length: {len(raw)}\r\nContent-Type: application/json\r\n"
                   "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n\r\n")
        try:
            self.wfile.write(headers.encode("ascii") + raw)
        except OSError:
            pass

    def read_request(self):
        method, path, version = self.rfile.readline(512).decode("ascii").strip().split()
        if version != "HTTP/1.1":
            raise ValueError
        headers = {}
        deadline = time.monotonic() + 4
        for _ in range(32):
            if time.monotonic() > deadline:
                raise ValueError
            line = self.rfile.readline(2048)
            if line == b"\r\n":
                break
            key, value = line.decode("ascii").split(":", 1)
            key = key.lower()
            if key in headers or not re.fullmatch(r"[a-z0-9-]+", key):
                raise ValueError
            headers[key] = value.strip()
        else:
            raise ValueError
        server = self.server
        if (headers.get("host") != server.host or
                {"origin","transfer-encoding","expect"} & headers.keys() or
                not secrets.compare_digest(headers.get("authorization",""), "Bearer " + server.key)):
            return 401, {"error": "Unauthorized"}
        if method == "GET":
            if path == "/v1/context":
                return 200, server.context
            if re.fullmatch(r"/v1/proposals/[a-f0-9]{16}",path):
                pid = path.rsplit("/", 1)[1]
                with server.lock:
                    if pid in server.results:
                        return 200, dict(id=pid, status=server.results[pid])
        elif method == "POST" and path == "/v1/proposals":
            if headers.get("content-type","").split(";")[0].strip().lower() != "application/json":
                raise ValueError
            n = int(headers["content-length"])
            if not 0 < n <= MAX_BODY:
                raise ValueError
            raw = self.rfile.read(n)
            if len(raw) != n:
                raise ValueError
            p = proposal(json.loads(raw.decode("utf8")),server.shared)
            with server.lock:
                if server.pending:
                    return 409, {"error":"Review the previous suggestion in MediaClean first"}
                server.pending = p
                if len(server.results)>=128:
                    server.results.pop(next(iter(server.results)))
                server.results[p["id"]] = "pending"
            server.emit(event="bridgeNotice")
            return 202, dict(id=p["id"], status="pending")
        return 404, {"error":"Unknown route"}


class LocalServer(socketserver.TCPServer):
    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, rows, emit):
        self.shared = {row["id"] for row in rows}
        self.context = dict(items=rows, version=1, reviewRequired=True,
                            editableTags=sorted(TAGS), filters=sorted(FILTERS), lineCounts=sorted(TRIM))
        self.emit, self.key = emit, secrets.token_hex(32)
        self.lock = threading.Lock()
        self.pending = None
        self.results = {}
        super().__init__(("127.0.0.1", 0), Request)
        self.host = "127.0.0.1:" + str(self.server_address[1])
        self.thread = threading.Thread(target=self.serve_forever, args=(.12,), daemon=True)
        self.thread.start()

    def stop(self):
        self.shutdown()
        self.server_close()
        self.thread.join()
        self.key = ""

    def handle_error(self, request, client_address):
        # Never route a request or credential to a report or terminal.
        pass


class Bridge:
    def __init__(self):
        self.server = None

    def close(self):
        if self.server is not None:
            self.server.stop()
            self.server = None

    def request(self, req, emit):
        action = req.get("action")
        if action == "start":
            items = req.get("items")
            if req.get("confirmed") is not True or not isinstance(items,list) or not 1 <= len(items) <= 100:
                raise ValueError("Select up to 100 tracks and approve sharing.")
            rows = []
            for item in items:
                row = dict(id=int(item["id"]), format=str(item["format"])[:16])
                if "name" in item:
                    row["name"] = str(item["name"])[:260]
                if isinstance(item.get("tags"), dict):
                    row["tags"] = {k:str(v)[:512] for k,v in item["tags"].items() if k in TAGS}
                rows.append(row)
            new = LocalServer(rows,emit)
            self.close()
            self.server = new
        elif action == "stop":
            self.close()
        if not self.server:
            emit(event="bridge",active=False,action=action)
            return
        server = self.server
        with server.lock:
            if action == "decide":
                if not server.pending or server.pending["id"]!=req.get("id"):
                    raise ValueError("The suggestion has expired.")
                server.results[server.pending["id"]] = "accepted" if req.get("accept") is True else "rejected"
                server.pending = None
            emit(event="bridge", active=True, count=len(server.shared), action=action,
                 url="http://"+server.host, key=server.key, pending=server.pending)

