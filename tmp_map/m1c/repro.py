"""python3 mcp.py КЛЮЧИ -- ИНСТРУМЕНТ JSON [ИНСТРУМЕНТ JSON …]   вместо JSON можно «-»: вызов без arguments"""
import http.server, json, os, subprocess as sp, sys, threading, time, urllib.parse as u
i = sys.argv.index("--"); args, calls, log = sys.argv[1:i], sys.argv[i + 1:], []
if os.path.exists("replies.json"):  # поддельная база: отвечает по таблице и запоминает запросы
    T = json.load(open("replies.json", encoding="utf-8"))
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(s):
            k = s.command + " " + u.unquote(s.path); b = s.rfile.read(int(s.headers.get("Content-Length") or 0)).decode()
            if "/version" not in k: log.append("в 1С ушло: " + k + " " + (json.dumps(json.loads(b), ensure_ascii=False) if b else ""))
            c, r = T.get(k, [404, "<html></html>"]); d = (r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)).encode()
            s.send_response(c); s.send_header("Content-Type", "text/html" if isinstance(r, str) else "application/json")
            s.send_header("Content-Length", str(len(d))); s.end_headers(); s.wfile.write(d)
        do_POST = do_GET
        def log_message(s, *a): pass
    S = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=S.serve_forever, daemon=True).start()
    args += ["--base", f"http://127.0.0.1:{S.server_port}"]
BIN = os.environ.get("BIN", "mcp-1c"); h = sp.run([BIN, "--help"], capture_output=True, text=True, encoding="utf-8").stderr
p = sp.Popen([BIN, *(["--stdio", "--no-mcp-env"] if "-stdio" in h else []), "--cache-dir", "cache", *args], stdin=sp.PIPE, stdout=sp.PIPE, stderr=open("stderr.txt", "w"))
def edit(path):  # меняет файл выгрузки, пока сервер запускается
    text = open(path, encoding="utf-8").read(); t = time.time()
    while time.time() - t < 1: open(path, "w", encoding="utf-8").write(f"{text}// {time.time()}\n"); time.sleep(0.02)
if os.environ.get("EDIT"): edit(os.environ["EDIT"])
def ask(n, method, params):
    try: p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}).encode() + b"\n"); p.stdin.flush()
    except OSError: pass
    while True:
        line = p.stdout.readline()
        if not line: sys.stdout.buffer.write(f"СЕРВЕР ЗАВЕРШИЛСЯ, код {p.wait()}: {open('stderr.txt').read()[:200]}\n".encode()); sys.exit(1)
        r = json.loads(line)
        if r.get("id") == n: return r
ask(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
p.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
for n, (tool, a) in enumerate(zip(calls[::2], calls[1::2]), 2):
    del log[:]; r = ask(n, "tools/call", {"name": tool, **({} if a == "-" else {"arguments": json.loads(a)})})
    text = r["result"]["content"][0]["text"] if "result" in r else json.dumps(r["error"], ensure_ascii=False)
    sys.stdout.buffer.write(("### " + tool + " " + a + "\n" + "".join(x.rstrip() + "\n" for x in log) + text.strip() + "\n\n").encode())
p.stdin.close(); p.wait()
