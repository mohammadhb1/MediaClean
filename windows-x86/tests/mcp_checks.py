"""MCP stdio smoke and policy checks. A disposable loopback HTTP server stands in for F10."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading


ADAPTER = Path(__file__).resolve().parents[1] / "tools" / "mediaclean_mcp.py"
SECRET = "local-only-fake-key"
PROPOSAL = "abc123456789dead"
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}
EDIT = {"targets": [2, 1], "edits": {"fields": {"artist": "هنرمند", "year": "2025"},
                                    "sites": True, "trimFirst": 0, "trimLast": 2}}


class API(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, code=200):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        if code==302:
            self.send_header("Location", "/never-follow")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_api(self):
        if self.headers.get("Authorization") != "Bearer " + SECRET:
            return self.reply({"error": SECRET}, 401)
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.calls.append((self.command, self.path, json.loads(data) if data else None))
        if self.server.redirect:
            return self.reply({"error": SECRET}, 302)
        if self.command=="GET" and self.path=="/v1/context":
            return self.reply({"items": [{"id": 1, "format": "mp3", "name": "قطعه.mp3",
                                          "tags": {"album": "قدیمی", "lyrics": SECRET}},
                                         {"id": 2, "format": "wav", "path": SECRET}], "key": SECRET})
        if self.command=="POST" and self.path=="/v1/proposals":
            return self.reply({"id": PROPOSAL, "status": "pending"}, 202)
        if self.command=="GET" and self.path=="/v1/proposals/"+PROPOSAL:
            return self.reply({"id": PROPOSAL, "status": "accepted"})
        return self.reply({}, 404)

    do_GET = do_POST = handle_api


def request(method, **params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


def call(name, **args):
    return request("tools/call", name=name, arguments=args)


def exchange(url, messages, key=SECRET):
    lines = []
    for i, message in enumerate(messages):
        if isinstance(message, dict):
            if "id" in message:
                message["id"] = i
            message = json.dumps(message, ensure_ascii=False)
        lines.append(message)
    test_env = {**os.environ, "MEDIACLEAN_URL": url, "MEDIACLEAN_KEY": key,
                "HTTP_PROXY": "http://127.0.0.1:1", "NO_PROXY": ""}
    proc = subprocess.run([sys.executable, "-I", "-B", ADAPTER], env=test_env,
                          input=("\n".join(lines)+"\n").encode("utf-8"),
                          capture_output=True, timeout=15, check=True)
    assert not proc.stderr and SECRET.encode() not in proc.stdout and (not key or key.encode() not in proc.stdout)
    return [json.loads(line) for line in proc.stdout.splitlines()]


def check(server):
    url = f"http://127.0.0.1:{server.server_port}"
    legacy = [
        request("initialize", protocolVersion="2025-11-25", capabilities={}),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        request("ping"), request("tools/list"), call("list_context"),
        call("propose_edits", **EDIT), call("proposal_status", id=PROPOSAL),
    ]
    results = exchange(url, legacy)
    assert [r["id"] for r in results]==[0, 2, 3, 4, 5, 6]
    hello, ping, tools, context, proposal, status = (r["result"] for r in results)
    assert hello["protocolVersion"]=="2025-11-25" and ping=={}
    assert [x["name"] for x in tools["tools"]]==["list_context", "propose_edits", "proposal_status"]
    assert context["structuredContent"]["items"][0]["tags"]=={"album": "قدیمی"}
    assert proposal["structuredContent"]=={"id": PROPOSAL, "status": "pending"}
    assert status["structuredContent"]["status"]=="accepted"
    assert server.calls==[("GET", "/v1/context", None)]*2+[
        ("POST", "/v1/proposals", EDIT), ("GET", "/v1/proposals/"+PROPOSAL, None)]
    print("PASS stdio lifecycle, shared context, Persian edit and review status")

    server.calls.clear()
    bad = [call("propose_edits", targets=[True], edits={"sites": True}),
           call("propose_edits", targets=[1]*101, edits={"sites": True}),
           call("propose_edits", targets=[1, 1], edits={"sites": True}),
           call("proposal_status", id="../context"), call("list_context", path="user")]
    for patch in ({}, {"fields": {}}, {"fields": {"artist": "{path}"}}, {"fields": {"genre": "a\nb"}},
                  {"fields": {"title": "x"*257}}, {"fields": {"unknown": "x"}}, {"sites": 1},
                  {"trimLast": -1}, {"trimFirst": 10001}, {"path": "user"}, {"run": True}):
        bad.append(call("propose_edits", targets=[1], edits=patch))
    assert all(r["result"]["isError"] for r in exchange(url, bad))
    assert not server.calls
    bad_target = call("propose_edits", targets=[99], edits={"sites": True})
    assert exchange(url, [bad_target])[0]["result"]["isError"]
    assert server.calls==[("GET", "/v1/context", None)]
    server.calls.clear()

    modern = [request("server/discover", _meta=META), request("tools/list", _meta=META),
              request("tools/call", _meta=META, name="list_context"), request("server/discover"),
              request("server/discover", _meta={**META, "io.modelcontextprotocol/protocolVersion": "unknown"}),
              call("write_files"), request("unknown"), "not-json"]
    discovery, tools, context, *errors = exchange(url, modern)
    assert discovery["result"]["supportedVersions"][0]=="2026-07-28"
    assert tools["result"]["resultType"]=="complete" and not context["result"]["isError"]
    assert [r["error"]["code"] for r in errors]==[-32602, -32022, -32602, -32601, -32700]
    print("PASS discovery, protocol errors, target and edit validation")
    server.calls.clear()
    for endpoint in (url+"/other", url+"@example.invalid", url.replace("127.0.0.1","localhost"),
                     url.replace("127.0.0.1","example.invalid"), "http://127.0.0.1:65536"):
        assert exchange(endpoint, [call("list_context")])[0]["result"]["isError"]
    for key in ("", "wrong", "invalid\r\nHeader:X"):
        assert exchange(url, [call("list_context")], key)[0]["result"]["isError"]
    assert not server.calls
    server.redirect = True
    assert exchange(url, [call("list_context")])[0]["result"]["isError"]
    assert server.calls==[("GET", "/v1/context", None)]
    print("PASS loopback-only transport, bearer protection, proxy bypass and redirect rejection")


def local_bridge():
    sys.path.insert(0, str(ADAPTER.parents[1] / "src"))
    from local_api import Bridge

    events = []
    bridge = Bridge()
    try:
        rows = [{"id": 1, "format": "mp3"}, {"id": 2, "format": "flac", "tags": {"album": "قدیمی"}}]
        bridge.request({"action": "start", "confirmed": True, "items": rows}, lambda **data: events.append(data))
        url, key = events[-1]["url"], events[-1]["key"]
        for approved in (False, True):
            batch = [call("list_context"), call("propose_edits", **EDIT), call("propose_edits", **EDIT)]
            current, first, second = exchange(url, batch, key)
            assert current["result"]["structuredContent"]["items"]==rows
            assert first["result"]["structuredContent"]["status"]=="pending"
            pid = first["result"]["structuredContent"]["id"]
            assert second["result"]["isError"] and events[-1]["event"]=="bridgeNotice"
            bridge.request({"action": "decide", "id": pid, "accept": approved}, lambda **data: events.append(data))
            response = exchange(url, [call("proposal_status", id=pid)], key)
            expected = "accepted" if approved else "rejected"
            assert response[0]["result"]["structuredContent"]=={"id": pid, "status": expected}
        print("PASS MediaClean F10 bridge, one outstanding proposal, accept and reject")
    finally:
        bridge.close()


if __name__=="__main__":
    with HTTPServer(("127.0.0.1", 0), API) as server:
        server.calls = []
        server.redirect = False
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            check(server)
        finally:
            server.shutdown()
            worker.join()
    local_bridge()
