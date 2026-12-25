"""Runs scan.py with a listener on localhost:8080 and fails when anything reached it. argv: keys of scan.py."""
import http.server, socketserver, subprocess, sys, threading, urllib.request
got = []
class H(http.server.BaseHTTPRequestHandler):
    def any(self): got.append(f"{self.command} {self.path}"); self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    do_GET = do_POST = any
    def log_message(self, *a): pass
class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
threading.Thread(target=S(("127.0.0.1", 8080), H).serve_forever, daemon=True).start()
urllib.request.urlopen("http://localhost:8080/probe", timeout=5).read()
assert got == ["GET /probe"], got
got.clear()
code = subprocess.run([sys.executable, "tests/release_scan/scan.py", *sys.argv[1:]], stdout=subprocess.DEVNULL).returncode
print(f"=== код {code}, запросов на localhost:8080: {len(got)}", got[:5])
sys.exit(bool(got) or code != 0)
