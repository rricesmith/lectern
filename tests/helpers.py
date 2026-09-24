"""HTTP helpers for tests: a running server and raw requests with explicit headers."""
from __future__ import annotations

import contextlib
import http.client
import json
import threading

from lectern.http.server import make_server


@contextlib.contextmanager
def running_server(ctx):
    srv = make_server(ctx, port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


def raw_request(port, method, path, headers=None, body=b""):
    """(status, headers, body) with fully explicit headers (no urllib inference).
    status is None when the server dropped the connection without answering -- which is what
    an unguarded handler crash looks like, so it stays a countable test failure."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        hdrs = {"Host": f"127.0.0.1:{port}"}
        hdrs.update(headers or {})
        if method == "POST" and "Content-Length" not in hdrs:
            hdrs["Content-Length"] = str(len(body))
        for key, value in hdrs.items():
            if value is not None:
                conn.putheader(key, value)
        conn.endheaders()
        if body:
            conn.send(body)
        resp = conn.getresponse()
        return resp.status, dict(resp.getheaders()), resp.read()
    except (OSError, http.client.HTTPException):
        return None, {}, b""
    finally:
        conn.close()


def get_json(port, path):
    status, _headers, body = raw_request(port, "GET", path)
    return status, json.loads(body.decode("utf-8")) if body else None


def post_json(port, path, obj, headers=None):
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    status, _headers, body = raw_request(port, "POST", path, hdrs,
                                         json.dumps(obj).encode("utf-8"))
    try:
        return status, json.loads(body.decode("utf-8")) if body else None
    except ValueError:
        return status, None
