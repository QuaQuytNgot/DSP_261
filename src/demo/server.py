"""Serve the local DSP 261 IMU viewer."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile

import yaml

from src.demo.data import DEMO_CONFIG, DemoData
from src.imu_data import PROJECT_CONFIG


STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/index-en.html": ("index-en.html", "text/html; charset=utf-8"),
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
}


def _optional_float(query, key):
    return float(query[key]) if key in query else None


def make_handler(data, plotly_bundle):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, content_type, cache="no-store"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload, status=200):
            self._send(status, json.dumps(payload, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            url = urlsplit(self.path)
            try:
                if url.path in ASSETS:
                    filename, content_type = ASSETS[url.path]
                    self._send(200, (STATIC / filename).read_bytes(), content_type)
                elif url.path == "/plotly.min.js":
                    self._send(200, plotly_bundle, "text/javascript; charset=utf-8", cache="private, max-age=3600")
                elif url.path == "/api/catalog":
                    self._json(data.catalog())
                elif url.path == "/api/view":
                    query = {key: values[-1] for key, values in parse_qs(url.query).items()}
                    self._json(data.view(
                        case=query.get("case", ""),
                        axis=query.get("axis", "acc_z"),
                        primary=query.get("primary", ""),
                        comparison=query.get("comparison", ""),
                        start=_optional_float(query, "start"),
                        end=_optional_float(query, "end"),
                        spectrum=query.get("spectrum", "residual"),
                    ))
                else:
                    self._json({"error": "Không tìm thấy tài nguyên này"}, 404)
            except (BrokenPipeError, ConnectionResetError):
                return
            except (OSError, KeyError, TypeError, ValueError, BadZipFile, yaml.YAMLError) as error:
                self._json({"error": str(error)}, 400)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/baseline/generated"))
    parser.add_argument("--config", type=Path, default=DEMO_CONFIG)
    parser.add_argument("--project-config", type=Path, default=PROJECT_CONFIG)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8051)
    args = parser.parse_args()
    try:
        import plotly
    except ImportError:
        parser.exit(2, "Install the demo dependencies with python -m pip install -r requirements-demo.txt\n")
    try:
        bundle = (Path(plotly.__file__).parent / "package_data" / "plotly.min.js").read_bytes()
        data = DemoData(args.data_dir, args.config, args.project_config)
        with ThreadingHTTPServer((args.host, args.port), make_handler(data, bundle)) as server:
            print(f"DSP 261 IMU demo at http://{args.host}:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return
    except OSError as error:
        parser.exit(2, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
