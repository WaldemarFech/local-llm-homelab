#!/usr/bin/env python3
"""Priority-aware HTTP health/status/fence proxy for Mac Mini M4 llama-server.

Stdlib-only Python 3.11+. Sits in front of llama-server (127.0.0.1:11436) and
provides /status, request_model_fence, and a 3-tier priority queue:
  0 = owner (web frontend / Telegram instant owner prompts)
  1 = mail  (incoming mail labeling / classification)
  2 = background (TW harness / batch tasks)
"""

from __future__ import annotations

import argparse
import heapq
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import itertools
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable

PRIORITY_MAP = {
    "0": 0, "owner": 0, "owner_instant": 0, "instant": 0, "telegram": 0, "high_owner": 0,
    "1": 1, "mail": 1, "label": 1, "inbox": 1, "high": 1,
    "2": 2, "background": 2, "tw": 2, "harness": 2, "normal": 2, "low": 2,
}
PRIORITY_NAMES = {0: "owner", 1: "mail", 2: "background"}


def parse_priority(raw: str | None) -> int:
    if not raw:
        return 2
    return PRIORITY_MAP.get(raw.strip().lower(), 2)


def probe_memory_pressure() -> dict[str, Any]:
    """Return macOS memory_pressure summary if available, else a safe stub."""
    if sys.platform != "darwin":
        return {"available": False, "free_pct": None, "platform": sys.platform}
    try:
        out = subprocess.check_output(
            ["memory_pressure"], stderr=subprocess.STDOUT, text=True, timeout=3
        )
        free_pct: int | None = None
        for line in out.splitlines():
            if "System-wide memory free percentage:" in line:
                val = line.split(":", 1)[1].strip().rstrip("%")
                free_pct = int(val)
                break
        return {"available": True, "free_pct": free_pct, "platform": "darwin"}
    except Exception as exc:
        return {"available": False, "free_pct": None, "error": str(exc)}


class ManagerState:
    """Thread-safe priority admission and fence state for a single local model."""

    def __init__(
        self,
        upstream_url: str,
        active_model: str,
        max_inflight: int = 1,
        request_model_fence: bool = True,
        queue_timeout: float = 180.0,
        max_queued: int = 64,
        api_key: str = "",
        memory_probe: Callable[[], dict[str, Any]] = probe_memory_pressure,
    ) -> None:
        self.upstream_url = upstream_url.rstrip("/")
        self.active_model = active_model
        self.max_inflight = max(1, int(max_inflight))
        self.request_model_fence = bool(request_model_fence)
        self.queue_timeout = float(queue_timeout)
        self.max_queued = int(max_queued)
        self.api_key = api_key.strip()
        self.memory_probe = memory_probe
        self._cond = threading.Condition()
        self._inflight = 0
        self._active_priority: int | None = None
        self._seq = itertools.count()
        self._waiters: list[tuple[int, int, threading.Event]] = []
        self._counts = {"owner": 0, "mail": 0, "background": 0}
        self._ctx_cache: tuple[float, int] = (0.0, 32768)

    def probe_upstream_ctx(self) -> int:
        now = time.monotonic()
        ts, cached = self._ctx_cache
        if ts > 0 and (now - ts) < 60.0:
            return cached
        n_ctx = cached or 32768
        try:
            req = urllib.request.Request(f"{self.upstream_url}/props", method="GET")
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=3) as resp:
                props = json.loads(resp.read().decode("utf-8"))
            val = int(((props.get("default_generation_settings") or {}).get("n_ctx")) or 0)
            if val > 0:
                n_ctx = val
        except Exception:
            pass
        self._ctx_cache = (now, n_ctx)
        return n_ctx

    @property
    def inflight(self) -> int:
        with self._cond:
            return self._inflight

    def acquire(self, priority: int) -> bool:
        """Wait in priority order for a model slot; returns False on timeout or queue full."""
        with self._cond:
            if self._inflight < self.max_inflight and not self._waiters:
                self._inflight += 1
                self._active_priority = priority
                self._counts[PRIORITY_NAMES[priority]] += 1
                return True
            if len(self._waiters) >= self.max_queued:
                return False
            seq = next(self._seq)
            ticket = (priority, seq)
            ev = threading.Event()
            heapq.heappush(self._waiters, (priority, seq, ev))
            deadline = time.monotonic() + self.queue_timeout
            while True:
                if (
                    self._inflight < self.max_inflight
                    and self._waiters
                    and self._waiters[0][:2] == ticket
                ):
                    heapq.heappop(self._waiters)
                    self._inflight += 1
                    self._active_priority = priority
                    self._counts[PRIORITY_NAMES[priority]] += 1
                    return True
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._waiters = [w for w in self._waiters if w[:2] != ticket]
                    heapq.heapify(self._waiters)
                    self._cond.notify_all()
                    return False
                self._cond.wait(timeout=min(remaining, 1.0))

    def release(self) -> None:
        with self._cond:
            if self._inflight > 0:
                self._inflight -= 1
            if self._inflight == 0:
                self._active_priority = None
            self._cond.notify_all()

    def set_max_inflight(self, value: int) -> int:
        clamped = max(1, min(16, int(value)))
        with self._cond:
            self.max_inflight = clamped
            self._cond.notify_all()
        return clamped

    def status_payload(self) -> dict[str, Any]:
        with self._cond:
            q_depth = {"owner": 0, "mail": 0, "background": 0}
            for prio, _, _ in self._waiters:
                q_depth[PRIORITY_NAMES[prio]] += 1
            inflight = self._inflight
            active_prio = PRIORITY_NAMES.get(self._active_priority) if self._active_priority is not None else None
            served = dict(self._counts)
            max_inflight = self.max_inflight
        return {
            "status": "ok",
            "active_model": self.active_model,
            "n_ctx": self.probe_upstream_ctx(),
            "inflight": inflight,
            "active_priority": active_prio,
            "max_inflight": max_inflight,
            "queue_depth": q_depth,
            "served_counts": served,
            "priority_lanes": ["owner", "mail", "background"],
            "request_model_fence": self.request_model_fence,
            "autoload_on_request": False,
            "memory_pressure": self.memory_probe(),
            "upstream_url": self.upstream_url,
        }


def make_handler(state: ManagerState) -> type[BaseHTTPRequestHandler]:
    """Create a request handler bound to the given ManagerState."""

    class MacModelManagerHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _check_auth(self) -> bool:
            if not state.api_key:
                return True
            auth = (self.headers.get("Authorization") or "").strip()
            expected = f"Bearer {state.api_key}"
            if hmac.compare_digest(auth, expected):
                return True
            self._send_json(401, {"error": {"message": "unauthorized", "type": "auth_error", "code": 401}})
            return False

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/status", "/health", "/manager/state"):
                self._send_json(200, state.status_payload())
                return
            if not self._check_auth():
                return
            if self.path == "/v1/models":
                self._serve_v1_models()
                return
            if self.path == "/manager/control":
                try:
                    data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                except Exception:
                    self._send_json(400, {"error": {"message": "invalid_json", "code": 400}})
                    return
                action = str(data.get("action") or ("set_max_inflight" if "max_inflight" in data else "")).strip()
                if action == "set_max_inflight":
                    try:
                        val = int(data["max_inflight"])
                    except Exception:
                        self._send_json(400, {"error": {"message": "invalid max_inflight", "code": 400}})
                        return
                    new_val = state.set_max_inflight(val)
                    self._send_json(200, {"ok": True, "max_inflight": new_val, **state.status_payload()})
                    return
                self._send_json(400, {"error": {"message": f"unsupported action: {action!r}", "code": 400}})
                return

            if self.path.startswith("/v1/"):
                self._forward_request("GET", b"")
                return
            self._send_json(404, {"error": {"message": "not_found", "code": 404}})

        def do_POST(self) -> None:  # noqa: N802
            if not self._check_auth():
                return
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            if self.path in ("/v1/chat/completions", "/v1/completions"):
                try:
                    data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                except Exception:
                    self._send_json(400, {"error": {"message": "invalid_json", "code": 400}})
                    return
                req_model = data.get("model")
                is_auto = (not req_model) or (req_model in ("auto", "mac/auto"))
                if state.request_model_fence and not is_auto and req_model != state.active_model:
                    self._send_json(
                        403,
                        {
                            "error": {
                                "message": (
                                    f"model_disabled: requested {req_model!r}, "
                                    f"active fenced model is {state.active_model!r}"
                                ),
                                "type": "model_fence_error",
                                "code": 403,
                            }
                        },
                    )
                    return
                prio = parse_priority(self.headers.get("X-Jarvis-Priority"))
                if not state.acquire(prio):
                    self._send_json(
                        429,
                        {
                            "error": {
                                "message": "engine_busy: priority queue full or timed out",
                                "type": "rate_limit_error",
                                "code": 429,
                            }
                        },
                    )
                    return
                if is_auto and data.get("model") != state.active_model:
                    data["model"] = state.active_model
                    raw_body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                try:
                    self._forward_request("POST", raw_body)
                finally:
                    state.release()
                return

            if self.path == "/manager/control":
                try:
                    data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                except Exception:
                    self._send_json(400, {"error": {"message": "invalid_json", "code": 400}})
                    return
                action = str(data.get("action") or ("set_max_inflight" if "max_inflight" in data else "")).strip()
                if action == "set_max_inflight":
                    try:
                        val = int(data["max_inflight"])
                    except Exception:
                        self._send_json(400, {"error": {"message": "invalid max_inflight", "code": 400}})
                        return
                    new_val = state.set_max_inflight(val)
                    self._send_json(200, {"ok": True, "max_inflight": new_val, **state.status_payload()})
                    return
                self._send_json(400, {"error": {"message": f"unsupported action: {action!r}", "code": 400}})
                return

            if self.path.startswith("/v1/"):
                self._forward_request("POST", raw_body)
                return
            self._send_json(404, {"error": {"message": "not_found", "code": 404}})

        def _serve_v1_models(self) -> None:
            models = []
            try:
                req = urllib.request.Request(f"{state.upstream_url}/v1/models", method="GET")
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(req, timeout=5) as resp:
                    up = json.loads(resp.read().decode("utf-8"))
                    if isinstance(up.get("data"), list):
                        models = list(up["data"])
            except Exception:
                models = []
            n_ctx = state.probe_upstream_ctx()
            auto_entry = {
                "id": "auto",
                "object": "model",
                "owned_by": "mac-model-manager",
                "active_model": state.active_model,
                "n_ctx": n_ctx,
            }
            out_data = [auto_entry] + [m for m in models if isinstance(m, dict) and m.get("id") != "auto"]
            self._send_json(200, {"object": "list", "data": out_data})

        def _forward_request(self, method: str, body: bytes) -> None:
            url = f"{state.upstream_url}{self.path}"
            headers = {}
            if "Content-Type" in self.headers:
                headers["Content-Type"] = self.headers["Content-Type"]
            req = urllib.request.Request(
                url,
                data=body if method == "POST" else None,
                headers=headers,
                method=method,
            )
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                with opener.open(req, timeout=300) as resp:
                    resp_body = resp.read()
                    self.send_response(resp.status)
                    ctype = resp.headers.get("Content-Type", "application/json")
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(resp_body)))
                    self.end_headers()
                    self.wfile.write(resp_body)
            except urllib.error.HTTPError as err:
                err_body = err.read()
                self.send_response(err.code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err_body)))
                self.end_headers()
                self.wfile.write(err_body)
            except Exception as exc:
                self._send_json(
                    502,
                    {"error": {"message": f"upstream_unreachable: {exc}", "code": 502}},
                )

    return MacModelManagerHandler


def create_server(
    host: str,
    port: int,
    state: ManagerState,
) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(state))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mac Mini M4 single-model priority manager proxy")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--wg-host", default="")
    parser.add_argument("--port", type=int, default=11438)
    parser.add_argument("--upstream", default="http://127.0.0.1:11436")
    parser.add_argument("--active-model", default="Qwen4-35B-A3B-UD-IQ1_M")
    parser.add_argument("--max-inflight", type=int, default=1)
    parser.add_argument("--api-key", default=os.environ.get("LOCAL_LLM_API_KEY", ""))
    parser.add_argument("--no-fence", action="store_true")
    args = parser.parse_args(argv)

    state = ManagerState(
        upstream_url=args.upstream,
        active_model=args.active_model,
        max_inflight=args.max_inflight,
        request_model_fence=not args.no_fence,
        api_key=args.api_key,
    )
    servers = [create_server(args.host, args.port, state)]
    if args.wg_host and args.wg_host != args.host:
        servers.append(create_server(args.wg_host, args.port, state))
    threads = [threading.Thread(target=srv.serve_forever, daemon=True) for srv in servers[1:]]
    for t in threads:
        t.start()
    print(
        f"mac_model_manager listening on {[s.server_address for s in servers]} "
        f"-> {args.upstream} (model={args.active_model}, lanes=owner>mail>background)",
        flush=True,
    )
    try:
        servers[0].serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for srv in servers:
            srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

