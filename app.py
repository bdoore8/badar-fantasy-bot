#!/usr/bin/env python3
"""Webhook version for free hosting (Render). Token from TELEGRAM_BOT_TOKEN env."""
import os, json, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
import bot as fpl

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
fpl.TOKEN = TOKEN

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/check"):
            try: msg = fpl.check_deadline_alerts()
            except Exception as e: msg = f"error: {e}"
            self.send_response(200); self.end_headers(); self.wfile.write(msg.encode()); return
        self.send_response(200); self.end_headers(); self.wfile.write(b"Badar Fantasy Bot is running")
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            update = json.loads(self.rfile.read(length) or b"{}")
            msg = update.get("message") or {}
            if msg.get("text"):
                fpl.handle(msg["chat"]["id"], msg["text"])
            cb = update.get("callback_query") or {}
            if cb.get("data"):
                fpl.handle(cb["message"]["chat"]["id"], cb["data"])
        except Exception as e:
            print("error:", e)
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def log_message(self, *a): pass

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    external = os.environ.get("RENDER_EXTERNAL_URL", "")
    if external:
        url = f"https://api.telegram.org/bot{TOKEN}/setWebhook?url={external}/webhook"
        try:
            print(urllib.request.urlopen(url, timeout=20).read().decode())
        except Exception as e:
            print("setWebhook failed:", e)
    print(f"Listening on {port}")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
