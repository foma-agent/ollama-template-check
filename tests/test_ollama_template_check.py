from __future__ import annotations

import json
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "ollama_template_check", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


class TemplateCheckTests(unittest.TestCase):
    def test_matching_multiline_template_passes(self) -> None:
        result = run_cli("fixture-model", "--response", str(FIXTURES / "matching-show.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OK fixture-model", result.stdout)
        self.assertIn("saved=sha256:", result.stdout)
        self.assertIn("active=sha256:", result.stdout)

    def test_mismatching_template_fails_with_both_fingerprints(self) -> None:
        result = run_cli("drifted-model", "--response", str(FIXTURES / "mismatching-show.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("DRIFT drifted-model", result.stdout)
        fields = dict(part.split("=", 1) for part in result.stdout.split() if "=" in part)
        self.assertNotEqual(fields["saved"], fields["active"])

    def test_posts_model_to_show_endpoint(self) -> None:
        payload = json.loads((FIXTURES / "matching-show.json").read_text())
        seen: dict[str, object] = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                seen["path"] = self.path
                seen["body"] = json.loads(self.rfile.read(length))
                body = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = run_cli("qwen-test", "--host", f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(seen, {"path": "/api/show", "body": {"model": "qwen-test"}})

    def test_missing_saved_template_is_an_input_error(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "ollama_template_check", "bad", "--response", "-"],
            cwd=ROOT,
            input='{"modelfile":"FROM model\\n","template":"{{ .Prompt }}"}',
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("no TEMPLATE instruction", result.stderr)


if __name__ == "__main__":
    unittest.main()
