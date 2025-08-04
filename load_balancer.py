# load_balancer.py
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import itertools
import socket
import threading
from urllib.parse import urlsplit

# --- backends to balance across ---
BACKENDS = [
    ("localhost", 9001),
    ("localhost", 9002),
    ("localhost", 9003),
]

# hop-by-hop headers must not be forwarded by proxies
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}

# conditional request headers that trigger cached 304 responses
CONDITIONAL_REQ_HEADERS = {
    "if-modified-since",
    "if-none-match",
    "if-match",
    "if-unmodified-since",
}

class RoundRobin:
    def __init__(self, backends):
        self.backends = list(backends)
        self._cycle = itertools.cycle(self.backends)
        self._lock = threading.Lock()

    def next(self):
        with self._lock:
            return next(self._cycle)

rr = RoundRobin(BACKENDS)

def is_healthy(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # methods we support
    def do_GET(self):    self._forward()
    def do_HEAD(self):   self._forward()
    def do_POST(self):   self._forward(with_body=True)
    def do_PUT(self):    self._forward(with_body=True)
    def do_DELETE(self): self._forward()
    def do_OPTIONS(self): self._forward()

    def log_message(self, fmt, *args):
        # terser logs
        print(f"[lb] {self.client_address[0]} - {self.command} {self.path} -> {args}")

    def _forward(self, with_body: bool = False):
        # choose the next healthy backend
        target = None
        for _ in range(len(BACKENDS)):
            cand = rr.next()
            if is_healthy(*cand):
                target = cand
                break
        if not target:
            self.send_error(502, "No healthy backends")
            return

        host, port = target

        # read body if present
        length = int(self.headers.get("Content-Length", 0)) if with_body else 0
        body = self.rfile.read(length) if length else None

        # prepare outbound request path (strip scheme/host if absolute)
        path = self.path
        parsed = urlsplit(path)
        if parsed.scheme and parsed.netloc:
            path = parsed.path or "/"
            if parsed.query:
                path += f"?{parsed.query}"

        # copy headers, removing hop-by-hop + conditional cache headers
        fwd_headers = {}
        for k, v in self.headers.items():
            lk = k.lower()
            if lk in HOP_BY_HOP or lk in CONDITIONAL_REQ_HEADERS:
                continue
            fwd_headers[k] = v

        # ensure Host matches the upstream
        fwd_headers["Host"] = f"{host}:{port}"
        # be explicit: do not keep connections alive across hops
        fwd_headers["Connection"] = "close"
        if not body and "Content-Length" in fwd_headers:
            del fwd_headers["Content-Length"]

        try:
            conn = http.client.HTTPConnection(host, port, timeout=5)
            conn.request(self.command, path, body=body, headers=fwd_headers)
            resp = conn.getresponse()

            # relay status
            self.send_response(resp.status, resp.reason)

            # relay headers but drop hop-by-hop and cache validators
            for k, v in resp.getheaders():
                lk = k.lower()
                if lk in HOP_BY_HOP:
                    continue
                if lk in ("etag", "last-modified", "expires", "cache-control", "pragma"):
                    # strip backend cache hints; we will set our own
                    continue
                self.send_header(k, v)

            # add our own no-cache policy so each refresh hits a backend
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")

            self.end_headers()

            # stream body
            data = resp.read()
            if data:
                self.wfile.write(data)
            conn.close()
        except Exception as e:
            print(f"[lb] upstream error {host}:{port} -> {e}")
            self.send_error(502, f"Upstream error: {e}")

def run(port: int = 9000):
    addr = ("0.0.0.0", port)
    httpd = ThreadingHTTPServer(addr, ProxyHandler)
    print(f"[lb] Load balancer listening on http://localhost:{port} -> {BACKENDS}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[lb] Shutting down...")
    finally:
        httpd.server_close()

if __name__ == "__main__":
    run()
