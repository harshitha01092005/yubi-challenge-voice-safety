import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path

from .batch import audit_records, status_counts


ASSETS = Path(__file__).resolve().with_name("web_assets")
DEMO = ASSETS.parents[2] / "samples/policy_calls.jsonl"
MAX_BYTES = 1024 * 1024
MAX_RECORDS = 1_000
CSP = (
    "default-src 'none'; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)
FILES = {
    "/": (ASSETS / "index.html", "text/html; charset=utf-8"),
    "/styles.css": (ASSETS / "styles.css", "text/css; charset=utf-8"),
    "/app.js": (ASSETS / "app.js", "text/javascript; charset=utf-8"),
    "/demo.jsonl": (DEMO, "application/x-ndjson; charset=utf-8"),
}


class AuditInputError(ValueError):
    pass


def audit_payload(payload: bytes) -> dict:
    if len(payload) > MAX_BYTES:
        raise AuditInputError("Use a JSON Lines file smaller than 1 MiB.")
    if not payload.strip():
        raise AuditInputError("Add or load a JSON Lines batch first.")
    if payload.count(b"\n") + int(not payload.endswith(b"\n")) > MAX_RECORDS:
        raise AuditInputError("Audit up to 1,000 records in the browser. Use the CLI for larger batches.")

    counts = status_counts()
    results = []
    for row in audit_records(BytesIO(payload), all_policies=True):
        counts[row["status"]] += 1
        results.append(row)
    return {"total_records": len(results), "counts": counts, "results": results}


class AuditHandler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def _is_local_host(self):
        port = self.server.server_port
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        if port == 80:
            hosts.update(("localhost", "127.0.0.1"))
        return self.headers.get("Host") in hosts

    def _send(self, status, content_type, data):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status, value):
        self._send(status, "application/json; charset=utf-8", json.dumps(value).encode("utf-8"))

    def do_GET(self):
        if not self._is_local_host():
            self._json(HTTPStatus.FORBIDDEN, {"error": "Open the reviewer interface at its local address."})
            return
        resource = FILES.get(self.path)
        if resource is None:
            self._json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        path, content_type = resource
        try:
            data = path.read_bytes()
        except OSError:
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Could not load the reviewer resource."})
            return
        self._send(HTTPStatus.OK, content_type, data)

    def do_POST(self):
        if not self._is_local_host():
            self._json(HTTPStatus.FORBIDDEN, {"error": "Open the reviewer interface at its local address."})
            return
        if self.path != "/api/audit":
            self._json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
            return
        if self.headers.get_content_type() != "application/x-ndjson":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Upload a JSON Lines batch."})
            return
        try:
            length = int(self.headers["Content-Length"])
            if length < 0 or self.headers.get("Transfer-Encoding"):
                raise ValueError
        except (TypeError, ValueError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "Send a batch with a valid content length."})
            return
        if length > MAX_BYTES:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Use a JSON Lines file smaller than 1 MiB."})
            return
        try:
            payload = self.rfile.read(length)
            if len(payload) != length:
                raise AuditInputError("The batch upload was incomplete.")
            result = audit_payload(payload)
        except TimeoutError:
            self._json(HTTPStatus.REQUEST_TIMEOUT, {"error": "The upload timed out."})
            return
        except AuditInputError as error:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        self._json(HTTPStatus.OK, result)

    def log_message(self, _format, *args):
        # The interface keeps neither call data nor request logs.
        pass


def main():
    parser = argparse.ArgumentParser(description="Open a local voice-agent audit reviewer.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), AuditHandler)
    except OSError as error:
        parser.error(f"could not start the reviewer: {error.strerror}")
    print(f"Reviewer dashboard at http://127.0.0.1:{args.port}", flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
