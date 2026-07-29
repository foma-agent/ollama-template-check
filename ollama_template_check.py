#!/usr/bin/env python3
"""Check whether Ollama's saved and active prompt templates agree."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional, Sequence


class CheckError(ValueError):
    """An invalid response or failed request."""


_TEMPLATE = re.compile(r"^[ \t]*TEMPLATE[ \t]+", re.IGNORECASE | re.MULTILINE)


def extract_saved_template(modelfile: str) -> str:
    """Extract the first TEMPLATE value from Ollama's serialized Modelfile."""
    match = _TEMPLATE.search(modelfile)
    if match is None:
        raise CheckError("Modelfile contains no TEMPLATE instruction")

    value = modelfile[match.end() :]
    if value.startswith('"""'):
        end = value.find('"""', 3)
        if end < 0:
            raise CheckError("Modelfile TEMPLATE has no closing triple quote")
        return value[3:end]

    if value.startswith('"'):
        try:
            decoded, _ = json.JSONDecoder().raw_decode(value)
        except json.JSONDecodeError as exc:
            raise CheckError(f"cannot parse quoted Modelfile TEMPLATE: {exc.msg}") from exc
        if not isinstance(decoded, str):
            raise CheckError("Modelfile TEMPLATE is not a string")
        return decoded

    template = value.splitlines()[0].strip()
    if not template:
        raise CheckError("Modelfile TEMPLATE is empty")
    return template


def fingerprint(template: str) -> str:
    return "sha256:" + hashlib.sha256(template.encode("utf-8")).hexdigest()


def validate_response(value: Any) -> tuple[str, str]:
    if not isinstance(value, dict):
        raise CheckError("/api/show response must be a JSON object")
    modelfile = value.get("modelfile")
    active = value.get("template")
    if not isinstance(modelfile, str):
        raise CheckError("/api/show response has no string modelfile field")
    if not isinstance(active, str):
        raise CheckError("/api/show response has no string template field")
    return extract_saved_template(modelfile), active


def normalize_host(host: str) -> str:
    host = host.strip().rstrip("/")
    if "://" not in host:
        host = "http://" + host
    parsed = urllib.parse.urlsplit(host)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise CheckError(f"invalid Ollama host: {host!r}")
    return host


def fetch_show(model: str, host: str, timeout: float) -> Any:
    url = normalize_host(host) + "/api/show"
    body = json.dumps({"model": model}).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "ollama-template-check/0.1"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        suffix = f": {detail}" if detail else ""
        raise CheckError(f"Ollama returned HTTP {exc.code}{suffix}") from exc
    except urllib.error.URLError as exc:
        raise CheckError(f"cannot reach Ollama at {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise CheckError(f"Ollama request timed out after {timeout:g}s") from exc

    try:
        return json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise CheckError("Ollama returned invalid JSON") from exc


def load_response(path: str) -> Any:
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        return json.loads(text)
    except OSError as exc:
        raise CheckError(f"cannot read response fixture: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CheckError(f"invalid response JSON: {exc.msg}") from exc


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="Fail when an Ollama model's saved Modelfile TEMPLATE differs from its active template."
    )
    result.add_argument("model", help="Ollama model name passed to /api/show")
    result.add_argument(
        "--host",
        default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"),
        help="Ollama base URL (default: OLLAMA_HOST or http://127.0.0.1:11434)",
    )
    result.add_argument("--timeout", type=float, default=10.0, help="request timeout in seconds")
    result.add_argument(
        "--response",
        metavar="FILE",
        help="check a saved /api/show JSON response instead of making HTTP request; use - for stdin",
    )
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.timeout <= 0:
            raise CheckError("timeout must be greater than zero")
        response = load_response(args.response) if args.response else fetch_show(args.model, args.host, args.timeout)
        saved, active = validate_response(response)
    except CheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    saved_hash = fingerprint(saved)
    active_hash = fingerprint(active)
    verdict = "OK" if saved == active else "DRIFT"
    print(f"{verdict} {args.model} saved={saved_hash} active={active_hash}")
    return 0 if saved == active else 1


if __name__ == "__main__":
    raise SystemExit(main())
