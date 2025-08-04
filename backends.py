# backends.py
import http.server
import socketserver
import threading
from pathlib import Path
from functools import partial

BASE = Path(__file__).resolve().parent
SITES = [
    (BASE / "backends" / "server1", 9001),
    (BASE / "backends" / "server2", 9002),
    (BASE / "backends" / "server3", 9003),
]

class ThreadedTCPServer(socketserver.TCPServer):
    allow_reuse_address = True

def start_site(directory: Path, port: int):
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    with ThreadedTCPServer(("0.0.0.0", port), handler) as httpd:
        print(f"[backend] Serving {directory} on port {port}")
        httpd.serve_forever()

def main():
    threads = []
    for directory, port in SITES:
        t = threading.Thread(target=start_site, args=(directory, port), daemon=True)
        t.start()
        threads.append(t)
    print("[backend] All three servers started. Press Ctrl+C to stop.")
    for t in threads:
        t.join()

if __name__ == "__main__":
    main()
