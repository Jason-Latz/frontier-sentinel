"""Local HTTP stand-ins for the smoke checker; no GPU or live credentials."""

from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread

if __package__:
    from .check import AUDIO, ONLINE_VILLAGE, SEED_VILLAGE, synthetic_record
else:
    from check import AUDIO, ONLINE_VILLAGE, SEED_VILLAGE, synthetic_record


@contextmanager
def mock_server(*, seed_status=405, include_draft=True, fire_alert=True, seed_villages=(SEED_VILLAGE,)):
    records = {}
    audio = AUDIO.read_bytes()
    coordinates = {SEED_VILLAGE: (8.62235, -10.06454), ONLINE_VILLAGE: (8.56165, -10.13282),
                   "Bandalo": (8.45, -10.11)}

    def store(record):
        name = record["village"]["name"]
        lat, lon = coordinates[name]
        records[record["record_id"]] = {**record, "village": {"name": name, "lat": lat, "lon": lon}}

    def state():
        linked = [rid for rid, r in records.items() if r["village"]["name"] == SEED_VILLAGE and r["signals"]]
        level = "alert" if len(linked) >= 5 and fire_alert else "watch" if len(linked) >= 3 else "quiet"
        clusters = []
        if level != "quiet":
            clusters.append({"level": level, "size": len(linked), "record_ids": linked, "villages": seed_villages,
                             "fired": {"fired_at_record": linked[4]} if level == "alert" else None})
        return {"records": list(records.values()),
                "alert": {"level": level, "settings": {"alert_size": 5}, "clusters": clusters}}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, result, status=200, content_type="application/json"):
            body = json.dumps(result).encode() if content_type == "application/json" else result
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/state":
                self.reply(state())
            elif self.path == "/results_page/":
                self.reply(b"<title>Mock speech results</title>", content_type="text/html")
            else:
                self.reply({}, 404)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.path == "/reset":
                records.clear()
                self.reply({"ok": True})
            elif self.path == "/demo/seed":
                if seed_status == 200:
                    for _ in range(4):
                        store(synthetic_record(SEED_VILLAGE, "synthetic-mock-seed"))
                self.reply({}, seed_status)
            elif self.path == "/records":
                row = json.loads(body)
                store(row)
                self.reply({"record_id": row["record_id"]}, 201)
            elif self.path == "/consult":
                self.consult(body)
            else:
                self.reply({}, 404)

        def consult(self, body):
            message = BytesParser(policy=policy.default).parsebytes(
                f'Content-Type: {self.headers["Content-Type"]}\r\n\r\n'.encode() + body)
            parts = {p.get_param("name", header="Content-Disposition"): p for p in message.iter_parts()}
            upload = parts.get("audio")
            if (upload is None or upload.get_filename() != AUDIO.name or upload.get_content_type() != "audio/mp4"
                    or upload.get_payload(decode=True) != audio):
                self.reply({"error": "expected bundled audio file"})
                return
            if "record" in parts:
                row = json.loads(parts["record"].get_payload(decode=True))
                row["model_id"] = "mock-corrected"
            else:
                row = synthetic_record(parts["village"].get_payload(decode=True).decode(), "mock-online")
            row["transcript"] = "The report is from Meliandou."
            if include_draft:
                row["transcript_draft"] = "The report is from Miliandao."
            store(row)
            self.reply({"record": row, "transcript": row["transcript"]})

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=lambda: server.serve_forever(poll_interval=0.05), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()
