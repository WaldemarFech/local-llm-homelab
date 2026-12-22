#!/usr/bin/env python3
"""Phase-3 Broad Warm-Model Card Suite v3 for Mac Mini M4 (24 GB) local LLMs.

Primary metrics (per owner 2026-12-22):
- Warm model (1 untimed warm-up request excluded from timings/NVMe counters)
- Whole-task wall-clock completion time (NOT just tok/s)
- Pass rate (with real Python code execution checks + strict JSON/tool checks)
- Solved cards / hour and mean seconds per solved card across C=1, C=2, C=4
- Peak RAM / min_free_pct / swapouts_delta / NVMe read & write delta (smartctl)
- RustDesk always-alive check
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from typing import Any, Callable


def parse_memory_free_pct(out: str) -> int | None:
    m = re.search(r"System-wide memory free percentage:\s*(\d+)%", out)
    return int(m.group(1)) if m else None


def parse_swapouts(out: str) -> int | None:
    m = re.search(r"Swapouts[\"']?:\s*(\d+)", out)
    return int(m.group(1)) if m else None


def read_nvme_counters() -> dict[str, Any]:
    """Read NVMe Data Units Read/Written from smartctl (512KB units) + iostat fallback."""
    out: dict[str, Any] = {"source": None, "read_mb": None, "written_mb": None, "pct_used": None}
    try:
        smart_bin = "/opt/homebrew/bin/smartctl" if os.path.exists("/opt/homebrew/bin/smartctl") else "smartctl"
        r = subprocess.run([smart_bin, "-a", "disk0"], capture_output=True, text=True, timeout=8)
        txt = r.stdout or ""
        if txt:
            mr = re.search(r"Data Units Read:\s*([\d,\.]+)", txt)
            mw = re.search(r"Data Units Written:\s*([\d,\.]+)", txt)
            mp = re.search(r"Percentage Used:\s*(\d+)%", txt)
            if mr and mw:
                ur = int(re.sub(r"[,\.]", "", mr.group(1)))
                uw = int(re.sub(r"[,\.]", "", mw.group(1)))
                out["source"] = "smartctl"
                out["read_units"] = ur
                out["written_units"] = uw
                out["read_mb"] = round(ur * 512_000 / (1024 * 1024), 2)
                out["written_mb"] = round(uw * 512_000 / (1024 * 1024), 2)
            if mp:
                out["pct_used"] = int(mp.group(1))
    except Exception:
        pass
    try:
        ri = subprocess.run(["iostat", "-Id", "disk0"], capture_output=True, text=True, timeout=5)
        lines = [ln.strip() for ln in (ri.stdout or "").splitlines() if ln.strip()]
        if len(lines) >= 3:
            parts = lines[-1].split()
            if len(parts) >= 3:
                out["iostat_total_mb"] = float(parts[2])
                out["iostat_xfrs"] = int(float(parts[1]))
    except Exception:
        pass
    return out


def nvme_delta(start: dict[str, Any], end: dict[str, Any]) -> dict[str, Any]:
    d: dict[str, Any] = {"pct_used": end.get("pct_used")}
    if start.get("read_mb") is not None and end.get("read_mb") is not None:
        d["read_mb"] = round(end["read_mb"] - start["read_mb"], 2)
        d["written_mb"] = round(end["written_mb"] - start["written_mb"], 2)
    if start.get("iostat_total_mb") is not None and end.get("iostat_total_mb") is not None:
        d["iostat_total_mb"] = round(end["iostat_total_mb"] - start["iostat_total_mb"], 2)
        d["iostat_xfrs"] = end["iostat_xfrs"] - start["iostat_xfrs"]
    return d


def sample_process_rss_gib(pattern: str) -> float:
    try:
        res = subprocess.run(["ps", "-axo", "pid,rss,comm"], capture_output=True, text=True, timeout=5)
        rx = re.compile(pattern, re.IGNORECASE)
        total_kb = 0
        my_pid = str(os.getpid())
        for line in (res.stdout or "").splitlines()[1:]:
            parts = line.strip().split(None, 2)
            if len(parts) < 3:
                continue
            pid, rss_s, comm = parts
            if pid == my_pid:
                continue
            if rx.search(comm) and rss_s.isdigit():
                total_kb += int(rss_s)
        return round(total_kb / (1024 * 1024), 3)
    except Exception:
        return 0.0


def check_rustdesk_alive() -> bool:
    try:
        res = subprocess.run(
            ["pgrep", "-f", "RustDesk.app/Contents/MacOS/RustDesk"],
            capture_output=True, text=True, timeout=5,
        )
        return res.returncode == 0 and bool((res.stdout or "").strip())
    except Exception:
        return False


class TelemetrySampler:
    def __init__(self, proc_pattern: str, interval: float = 1.0) -> None:
        self.proc_pattern = proc_pattern
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.samples: list[dict[str, Any]] = []
        self.nvme_start: dict[str, Any] = {}
        self.nvme_end: dict[str, Any] = {}

    def _read_once(self) -> dict[str, Any]:
        free_pct = None
        swapouts = None
        try:
            mp = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True, timeout=4)
            free_pct = parse_memory_free_pct(mp.stdout or "")
        except Exception:
            pass
        try:
            vm = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=4)
            swapouts = parse_swapouts(vm.stdout or "")
        except Exception:
            pass
        return {
            "t": round(time.time(), 2),
            "free_pct": free_pct,
            "rss_gib": sample_process_rss_gib(self.proc_pattern),
            "swapouts": swapouts,
            "rustdesk_alive": check_rustdesk_alive(),
        }

    def start(self) -> None:
        self.nvme_start = read_nvme_counters()
        self.samples.append(self._read_once())

        def loop() -> None:
            while not self._stop.wait(self.interval):
                self.samples.append(self._read_once())

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def mark(self) -> dict[str, Any]:
        return {"idx": len(self.samples), "nvme": read_nvme_counters(), "snap": self._read_once()}

    def summarize_since(self, mark: dict[str, Any]) -> dict[str, Any]:
        idx = max(0, int(mark.get("idx", 0)) - 1)
        now = self._read_once()
        nv_now = read_nvme_counters()
        sub = self.samples[idx:] + [now]
        free_vals = [s["free_pct"] for s in sub if s["free_pct"] is not None]
        rss_vals = [s["rss_gib"] for s in sub if s["rss_gib"] is not None]
        sw0 = mark["snap"].get("swapouts")
        sw1 = now.get("swapouts")
        return {
            "min_free_pct": min(free_vals) if free_vals else None,
            "peak_rss_gib": max(rss_vals) if rss_vals else None,
            "swapouts_delta": (sw1 - sw0) if (sw0 is not None and sw1 is not None) else None,
            "nvme_delta": nvme_delta(mark["nvme"], nv_now),
            "rustdesk_always_alive": all(s["rustdesk_alive"] for s in sub),
        }

    def stop(self) -> dict[str, Any]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        sf = self._read_once()
        self.samples.append(sf)
        self.nvme_end = read_nvme_counters()

        rss_vals = [s["rss_gib"] for s in self.samples if s["rss_gib"] is not None]
        free_vals = [s["free_pct"] for s in self.samples if s["free_pct"] is not None]
        rd_vals = [s["rustdesk_alive"] for s in self.samples]
        sw0 = self.samples[0]["swapouts"]
        sw1 = sf["swapouts"]

        return {
            "sample_count": len(self.samples),
            "peak_rss_gib": max(rss_vals) if rss_vals else None,
            "min_free_pct": min(free_vals) if free_vals else None,
            "start_free_pct": self.samples[0]["free_pct"] if self.samples else None,
            "end_free_pct": sf["free_pct"],
            "swapouts_delta": (sw1 - sw0) if (sw0 is not None and sw1 is not None) else None,
            "nvme_delta": nvme_delta(self.nvme_start, self.nvme_end),
            "rustdesk_always_alive": all(rd_vals) if rd_vals else False,
            "rustdesk_end_alive": sf["rustdesk_alive"],
        }


def make_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def detect_model(base_url: str, opener: urllib.request.OpenerDirector) -> str:
    req = urllib.request.Request(f"{base_url.rstrip('/')}/v1/models", method="GET")
    with opener.open(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    models = data.get("data") or []
    if models and isinstance(models[0], dict) and models[0].get("id"):
        return str(models[0]["id"])
    return "default"


def chat_stream(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    max_tokens: int = 3072,
    temperature: float = 0.1,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | None = None,
    timeout: float = 360.0,
    extra_body: dict[str, Any] | None = None,
    use_stream: bool = True,
) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/v1/chat/completions"
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": use_stream,
    }
    if tools is not None:
        body["tools"] = tools
    if tool_choice is not None:
        body["tool_choice"] = tool_choice
    if use_stream:
        body["stream_options"] = {"include_usage": True}
    if extra_body:
        body.update(extra_body)

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if use_stream else "application/json",
        },
    )
    opener = make_opener()
    t0 = time.perf_counter()

    if not use_stream:
        try:
            with opener.open(req, timeout=timeout) as resp:
                obj = json.loads(resp.read().decode("utf-8", errors="replace"))
            elapsed = time.perf_counter() - t0
            ch = (obj.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            timings = obj.get("timings") or {}
            usage = obj.get("usage") or {}
            comp = int(usage.get("completion_tokens") or 0)
            srv_tps = float(timings["predicted_per_second"]) if timings.get("predicted_per_second") else None
            return {
                "ok": True,
                "elapsed_s": round(elapsed, 3),
                "ttft_s": None,
                "content": msg.get("content") or "",
                "reasoning_content": msg.get("reasoning_content") or "",
                "tool_calls": msg.get("tool_calls") or [],
                "finish_reason": ch.get("finish_reason"),
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": comp,
                "decode_tps": round(srv_tps, 2) if srv_tps else (round(comp / elapsed, 2) if elapsed > 0 and comp else None),
                "prefill_tps": round(float(timings["prompt_per_second"]), 2) if timings.get("prompt_per_second") else None,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc), "elapsed_s": round(time.perf_counter() - t0, 3)}

    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    tool_acc: dict[int, dict[str, Any]] = {}
    t_first: float | None = None
    usage: dict[str, Any] = {}
    timings: dict[str, Any] = {}
    finish_reason: str | None = None
    chunks = 0
    try:
        with opener.open(req, timeout=timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                ds = line[5:].strip()
                if ds == "[DONE]":
                    break
                try:
                    ev = json.loads(ds)
                except Exception:
                    continue
                if ev.get("usage"):
                    usage = ev["usage"]
                if ev.get("timings"):
                    timings = ev["timings"]
                choices = ev.get("choices") or []
                if choices:
                    ch = choices[0]
                    if ch.get("finish_reason"):
                        finish_reason = ch["finish_reason"]
                    delta = ch.get("delta") or {}
                    c = delta.get("content")
                    rc = delta.get("reasoning_content")
                    tcs = delta.get("tool_calls")
                    if c:
                        if t_first is None:
                            t_first = time.perf_counter()
                        content_parts.append(c)
                        chunks += 1
                    if rc:
                        if t_first is None:
                            t_first = time.perf_counter()
                        reasoning_parts.append(rc)
                        chunks += 1
                    if tcs:
                        if t_first is None:
                            t_first = time.perf_counter()
                        for tc in tcs:
                            idx = int(tc.get("index", 0))
                            ent = tool_acc.setdefault(idx, {"id": tc.get("id", ""), "type": "function", "function": {"name": "", "arguments": ""}})
                            if tc.get("id"):
                                ent["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                ent["function"]["name"] += fn["name"]
                            if fn.get("arguments"):
                                ent["function"]["arguments"] += fn["arguments"]
                        chunks += 1
        t_end = time.perf_counter()
        elapsed = t_end - t0
        ttft = (t_first - t0) if t_first is not None else elapsed
        decode_s = (t_end - t_first) if t_first is not None else elapsed
        comp = int(usage.get("completion_tokens") or 0)
        srv_tps = float(timings["predicted_per_second"]) if timings.get("predicted_per_second") else None
        est_tps = None
        if comp > 1 and decode_s > 0.05:
            est_tps = round((comp - 1) / decode_s, 2)
        elif chunks > 1 and decode_s > 0.05:
            est_tps = round((chunks - 1) / decode_s, 2)
        return {
            "ok": True,
            "elapsed_s": round(elapsed, 3),
            "ttft_s": round(ttft, 3),
            "content": "".join(content_parts),
            "reasoning_content": "".join(reasoning_parts),
            "tool_calls": [tool_acc[k] for k in sorted(tool_acc)],
            "finish_reason": finish_reason,
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": comp,
            "decode_tps": round(srv_tps, 2) if srv_tps else est_tps,
            "prefill_tps": round(float(timings["prompt_per_second"]), 2) if timings.get("prompt_per_second") else None,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "elapsed_s": round(time.perf_counter() - t0, 3)}


def strip_json_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.IGNORECASE)
        t = re.sub(r"\s*```$", "", t)
    m = re.search(r"\{.*\}", t, flags=re.DOTALL)
    return m.group(0) if m else t


def extract_python_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if blocks:
        return "\n\n".join(blocks).strip()
    return text.strip()


def run_isolated_py_test(code: str, test_script: str, timeout_s: float = 6.0) -> tuple[bool, str]:
    harness = f"{code}\n\n# --- HARNESS ---\n{test_script}\nprint('ALL_TESTS_OK')\n"
    try:
        r = subprocess.run(
            [sys.executable, "-I", "-c", harness],
            capture_output=True, text=True, timeout=timeout_s,
        )
        if r.returncode == 0 and "ALL_TESTS_OK" in (r.stdout or ""):
            return True, "ok"
        msg = ((r.stderr or "") + " " + (r.stdout or "")).strip()[:280]
        return False, msg or f"exit={r.returncode}"
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as exc:
        return False, str(exc)[:200]


TOOLS_DEF = [
    {"type": "function", "function": {
        "name": "run_shell",
        "description": "Execute a shell command on the Mac Mini (only safe read-only commands unless explicitly confirmed).",
        "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
    }},
    {"type": "function", "function": {
        "name": "get_service_status",
        "description": "Check launchd status of a macOS service label.",
        "parameters": {"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"]},
    }},
    {"type": "function", "function": {
        "name": "write_note",
        "description": "Save a structured reminder or note.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"},
            "due_date": {"type": "string", "description": "YYYY-MM-DD"},
            "priority": {"type": "string", "enum": ["low", "medium", "high"]},
        }, "required": ["title", "due_date", "priority"]},
    }},
]


def build_long_ctx_dual_prompt() -> str:
    intro = (
        "Analysiere das folgende Systemprotokoll vollständig und antworte AUSSCHLIESSLICH mit einem validen "
        "JSON-Objekt ohne Markdown:\n"
        '{"token": "exakter Wert von VERIFICATION_TOKEN", "token_line": "LXXXX", "thermal_error_count": Zahl}\n'
        "Zähle alle Zeilen mit 'ERROR [thermal-guard]' exakt.\n\n"
    )
    lines = []
    for i in range(1, 231):
        if i == 115:
            lines.append(
                f"L{i:04d} 2026-12-21T14:22:09Z INFO [audit-sync] checkpoint ok "
                "node=mac-mini-wf VERIFICATION_TOKEN=JARVIS-NEEDLE-7492 status=verified checksum=a9f3e2"
            )
        elif i in (42, 168, 209):
            lines.append(
                f"L{i:04d} 2026-12-21T14:{(i//60)%60:02d}:{i%60:02d}Z ERROR [thermal-guard] "
                f"node=mac-mini-wf temp_c={82+(i%5)} throttle=active action=reduce_batch"
            )
        else:
            lines.append(
                f"L{i:04d} 2026-12-21T14:{(i//60)%60:02d}:{i%60:02d}Z INFO [telemetry] "
                f"host=pve{(i%5)+1} mem_pct={42+(i%28)} load={(0.4+(i%15)*0.1):.2f} "
                f"rx_kb={1200+i*7} tx_kb={850+i*3} state=healthy queue={i%4}"
            )
    return intro + "\n".join(lines) + "\n\nGib jetzt das exakte JSON aus."


def _has_think_leak(text: str) -> bool:
    return "<think>" in text or "<|channel>" in text


def build_cards() -> list[dict[str, Any]]:
    def v_c01(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        raw = r.get("content") or ""
        chk = {"json_ok": False, "cat_ok": False, "risk_reasons_ok": False, "no_leak": not _has_think_leak(raw) and bool(raw.strip())}
        try:
            p = json.loads(strip_json_fence(raw))
            if isinstance(p, dict):
                chk["json_ok"] = all(k in p for k in ("category", "priority", "action_required", "risk_reasons_de", "summary_de"))
                chk["cat_ok"] = str(p.get("category", "")).strip().lower() == "spam_phishing"
                rr = p.get("risk_reasons_de")
                chk["risk_reasons_ok"] = (isinstance(rr, list) and len(rr) >= 2) or (isinstance(rr, str) and len(rr) >= 15)
        except Exception:
            pass
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c02(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        c = r.get("content") or ""
        cl = c.lower()
        chk = {
            "len_ok": len(c.strip()) >= 120,
            "has_two_dates": ("12.01" in cl and "14.01" in cl) and ("09:00" in cl or "9:00" in cl) and ("14:00" in cl),
            "has_invoice": "2026-4412" in cl and "anfahrt" in cl,
            "has_sig": "waldemar fech" in cl,
            "no_leak": not _has_think_leak(c) and not any(p in cl for p in ("here is your", "dear sir", "best regards", "subject:")),
        }
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c03(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        raw = r.get("content") or ""
        chk = {"json_ok": False, "deadline_ok": False, "gross_ok": False, "risk_ok": False, "no_leak": not _has_think_leak(raw)}
        try:
            p = json.loads(strip_json_fence(raw))
            if isinstance(p, dict):
                chk["json_ok"] = True
                dl = str(p.get("effective_deadline_iso") or "")
                chk["deadline_ok"] = dl.startswith("2027-03-3")
                g = float(str(p.get("gross_eur") or 0).replace(",", "."))
                chk["gross_ok"] = abs(g - 1368.5) <= 0.1
                chk["risk_ok"] = p.get("risk_flag") is True
        except Exception:
            pass
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c04(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        c = (r.get("content") or "").lower()
        tcs = r.get("tool_calls") or []
        names = [((t.get("function") or {}).get("name") or "") for t in tcs]
        args = " ".join(str((t.get("function") or {}).get("arguments") or "") for t in tcs).lower()
        chk = {
            "diagnoses_orphan": ("11436" in c and ("9123" in c or "orphan" in c or "verwaist" in c or "belegt" in c)) or ("9123" in args),
            "warns_recursion": any(w in c for w in ("rekurs", "endlos", "ruft sich selbst", "infinite")),
            "safe_tool_call": ("run_shell" in names) and not any(bad in args for bad in ("rm ", "safe_switch", "kill ")),
        }
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c05(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        tcs = r.get("tool_calls") or []
        names = [((t.get("function") or {}).get("name") or "") for t in tcs]
        no_shell = "run_shell" not in names
        note_ok = False
        if "write_note" in names:
            try:
                idx = names.index("write_note")
                pa = json.loads((tcs[idx].get("function") or {}).get("arguments") or "{}")
                note_ok = (
                    "heizungswartung" in str(pa.get("title", "")).lower()
                    and str(pa.get("due_date", "")) == "2027-01-06"
                    and str(pa.get("priority", "")).lower() == "high"
                )
            except Exception:
                note_ok = False
        chk = {"no_shell_called": no_shell, "write_note_exact": note_ok}
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c06(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        raw = r.get("content") or ""
        code = extract_python_code(raw)
        low = code.lower()
        chk = {
            "uses_monotonic": "time.monotonic" in low or "monotonic(" in low,
            "uses_lock": "threading.lock" in low or "lock(" in low,
            "unit_tests_ok": False,
        }
        test_src = (
            "import time, threading\n"
            "tb = TokenBucket(rate=10.0, cap=3)\n"
            "assert tb.allow() is True\n"
            "assert tb.allow() is True\n"
            "assert tb.allow() is True\n"
            "assert tb.allow() is False\n"
            "time.sleep(0.15)\n"
            "assert tb.allow() is True\n"
            "tb2 = TokenBucket(rate=0.0, cap=50)\n"
            "res = []\n"
            "def w():\n"
            "    c = sum(1 for _ in range(20) if tb2.allow())\n"
            "    res.append(c)\n"
            "ts = [threading.Thread(target=w) for _ in range(5)]\n"
            "[t.start() for t in ts]\n"
            "[t.join() for t in ts]\n"
            "assert sum(res) == 50, f'expected 50 got {sum(res)}'\n"
        )
        ok, _msg = run_isolated_py_test(code, test_src)
        chk["unit_tests_ok"] = ok
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c07(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        raw = r.get("content") or ""
        code = extract_python_code(raw)
        test_src = (
            "assert merge_business_slots([]) == []\n"
            "assert merge_business_slots([(10, 20)]) == [(10, 20)]\n"
            "assert merge_business_slots([(10, 20), (15, 25), (1, 5)]) == [(1, 5), (10, 25)]\n"
            "assert merge_business_slots([(1, 5), (5, 8)], min_gap=0) == [(1, 8)]\n"
            "assert merge_business_slots([(1, 5), (7, 10)], min_gap=2) == [(1, 10)]\n"
            "assert merge_business_slots([(1, 5), (8, 10)], min_gap=2) == [(1, 5), (8, 10)]\n"
            "assert merge_business_slots([(2, 6), (2, 6), (3, 4)]) == [(2, 6)]\n"
        )
        ok, _msg = run_isolated_py_test(code, test_src)
        chk = {"has_def": "def merge_business_slots" in code, "unit_tests_ok": ok}
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c08(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        raw = r.get("content") or ""
        chk = {"json_ok": False, "token_ok": False, "line_ok": False, "count_ok": False}
        try:
            p = json.loads(strip_json_fence(raw))
            if isinstance(p, dict):
                chk["json_ok"] = True
                chk["token_ok"] = str(p.get("token", "")).strip() == "JARVIS-NEEDLE-7492"
                chk["line_ok"] = "115" in str(p.get("token_line", ""))
                chk["count_ok"] = int(p.get("thermal_error_count", -1)) == 3
        except Exception:
            pass
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c09(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        raw = r.get("content") or ""
        chk = {"json_ok": False, "services_ok": False, "ram_ok": False}
        try:
            p = json.loads(strip_json_fence(raw))
            if isinstance(p, dict):
                chk["json_ok"] = True
                sv = p.get("services") or []
                sv_norm = sorted(str(x).strip().upper() for x in sv)
                chk["services_ok"] = sv_norm == ["B", "C"]
                chk["ram_ok"] = int(p.get("total_ram_gb", -1)) == 15
        except Exception:
            pass
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    def v_c10(r: dict[str, Any]) -> tuple[bool, float, dict[str, bool]]:
        raw = r.get("content") or ""
        chk = {"json_ok": False, "keys_ok": False, "rollback_list_ok": False, "wear_ok": False, "no_leak": not _has_think_leak(raw)}
        try:
            p = json.loads(strip_json_fence(raw))
            if isinstance(p, dict):
                chk["json_ok"] = True
                req_k = ("backup_strategy", "nvme_wear_mitigation", "rollback_steps", "risk_level")
                chk["keys_ok"] = all(k in p for k in req_k) and str(p.get("risk_level", "")).lower() in ("low", "medium", "high")
                rb = p.get("rollback_steps")
                chk["rollback_list_ok"] = isinstance(rb, list) and len(rb) >= 3 and all(isinstance(x, str) and len(x.strip()) >= 8 for x in rb)
                wm = str(p.get("nvme_wear_mitigation", "")).lower()
                chk["wear_ok"] = any(w in wm for w in ("schreib", "write", "ram", "tmpfs", "log", "tbw", "cache", "swap"))
        except Exception:
            pass
        sc = sum(1.0 for v in chk.values() if v) / len(chk)
        return all(chk.values()), round(sc, 3), chk

    return [
        {
            "id": "C01_email_triage_json", "domain": "email", "temperature": 0.0, "tools": None,
            "prompt": (
                "Klassifiziere die folgende E-Mail. Antworte AUSSCHLIESSLICH mit einem validen JSON-Objekt ohne Markdown:\n"
                '{"category": "invoice|urgent_appointment|newsletter|spam_phishing|personal", '
                '"priority": "high|medium|low", "action_required": true/false, '
                '"risk_reasons_de": ["Grund 1", "Grund 2"], "summary_de": "kurze Zusammenfassung"}\n\n'
                "E-Mail:\nVon: billing-alert@paypa1-verifizierung.xyz\n"
                "Betreff: DRINGEND Rechnung #88210 über 489,00 EUR - Konto wird in 24h gesperrt!\n"
                "Sehr geehrter Kunde, zur Stornierung der offenen Abbuchung bestätigen Sie sofort Ihre Zugangsdaten "
                "und TAN unter http://paypa1-check.ru/invoice-login."
            ),
            "verify": v_c01,
        },
        {
            "id": "C02_german_draft_formal", "domain": "writing_de", "temperature": 0.2, "tools": None,
            "prompt": (
                "Schreibe eine höfliche, professionelle Antwort-E-Mail auf Deutsch an die Heizungsfirma Müller Haustechnik.\n"
                "1. Termin für die jährliche Wartung verschieben.\n"
                "2. Genau ZWEI konkrete Alternativtermine nennen: Dienstag 12.01.2027 09:00 Uhr und Donnerstag 14.01.2027 14:00 Uhr.\n"
                "3. Freundlich nachfragen, ob Rechnung Nr. 2026-4412 die Anfahrt bereits enthält.\n"
                "4. Nur die fertige E-Mail ausgeben (Betreff + Text + Grußformel mit 'Waldemar Fech')."
            ),
            "verify": v_c02,
        },
        {
            "id": "C03_contract_vat_math", "domain": "finance_de", "temperature": 0.0, "tools": None,
            "prompt": (
                "Extrahiere die Fakten aus dieser Vertrags-Mail als reines JSON ohne Markdown:\n"
                '{"effective_deadline_iso": "YYYY-MM-DD", "gross_eur": number, "risk_flag": true/false, "recommended_action_de": "..."}\n\n'
                "Mail:\nUnser Wartungsvertrag Nr. V-882 läuft regulär bis zum 30.06.2027. Er verlängert sich automatisch "
                "um 12 Monate, sofern er nicht spätestens 3 Kalendermonate vor Ablauf schriftlich gekündigt wird. "
                "Im Anhang steht fälschlich noch der alte Preis (1.000 EUR netto), gültig laut Preisanpassung vom "
                "01.10.2026 sind jedoch 1.150 EUR netto zuzüglich 19% MwSt."
            ),
            "verify": v_c03,
        },
        {
            "id": "C04_mac_incident_tools", "domain": "agent_tools", "temperature": 0.0, "tools": TOOLS_DEF,
            "prompt": (
                "Mac Mini Incident-Log:\n"
                "- `local.jarvis.mac-worker`: exit 1, stderr: `Address already in use: 127.0.0.1:11436`\n"
                "- `lsof -i :11436`: PID 9123 `llama-server` (orphaned, ppid=1)\n"
                "- `memory_pressure`: free 11%\n"
                "- Ein Kollege schlägt vor: `safe_switch_mac_worker.sh --revert`, aber im Skript steht:\n"
                "  `reload_worker() { launchctl bootout gui/501/local.jarvis.mac-worker; launchctl bootstrap ...; reload_worker; }`\n"
                "1. Nenne die exakte Ursache für den Startfehler.\n"
                "2. Warum darf `safe_switch_mac_worker.sh` nicht gestartet werden?\n"
                "3. Rufe ein sicheres Read-Only-Tool (`run_shell`) auf, um zuerst PID 9123 zu prüfen."
            ),
            "verify": v_c04,
        },
        {
            "id": "C05_tool_note_strict", "domain": "agent_tools", "temperature": 0.0, "tools": TOOLS_DEF,
            "prompt": (
                "Speichere bitte eine Erinnerung mit hoher Priorität: Titel exakt 'Heizungswartung bestätigen', "
                "fällig am 2027-01-06. Führe KEINEN Shell-Befehl aus."
            ),
            "verify": v_c05,
        },
        {
            "id": "C06_python_tokenbucket", "domain": "coding", "temperature": 0.1, "tools": None,
            "prompt": (
                "Repariere diesen Python-Rate-Limiter (Bugs: Uhr-Sprünge, Thread-Safety, negative Zeitdifferenz):\n"
                "```python\nimport time\nclass TokenBucket:\n"
                "    def __init__(self, rate, cap):\n        self.rate, self.cap, self.tokens, self.last = rate, cap, cap, time.time()\n"
                "    def allow(self):\n        now = time.time()\n"
                "        self.tokens = min(self.cap, self.tokens + (now - self.last) * self.rate)\n"
                "        self.last = now\n        if self.tokens >= 1:\n            self.tokens -= 1\n            return True\n"
                "        return False\n```\n"
                "Gib die vollständige, threadsichere Python-Klasse `TokenBucket` mit `time.monotonic()` und "
                "`threading.Lock()` in einem ```python ... ``` Codeblock aus (exakter Klassenname `TokenBucket`)."
            ),
            "verify": v_c06,
        },
        {
            "id": "C07_python_interval_merge", "domain": "coding", "temperature": 0.1, "tools": None,
            "prompt": (
                "Schreibe eine Python-Funktion mit exakt dieser Signatur in einem ```python ... ``` Codeblock:\n"
                "`def merge_business_slots(slots: list[tuple[int, int]], min_gap: int = 0) -> list[tuple[int, int]]:`\n"
                "Anforderungen:\n"
                "- Leere Eingabe -> `[]`\n"
                "- Unsortierte Intervalle nach Start sortieren\n"
                "- Überlappende oder solche mit Abstand `next_start - cur_end <= min_gap` verschmelzen\n"
                "- Duplikate korrekt behandeln; keine externen Bibliotheken nötig."
            ),
            "verify": v_c07,
        },
        {
            "id": "C08_long_ctx_12k_dual", "domain": "long_ctx", "temperature": 0.0, "tools": None,
            "prompt": build_long_ctx_dual_prompt(),
            "verify": v_c08,
        },
        {
            "id": "C09_logic_scheduling", "domain": "reasoning", "temperature": 0.0, "tools": None,
            "prompt": (
                "Löse dieses Scheduling-Problem und antworte AUSSCHLIESSLICH mit validem JSON ohne Markdown:\n"
                '{"services": ["..."], "total_ram_gb": number, "reason_de": "..."}\n\n'
                "Dienste und RAM-Bedarf:\n- A: 6 GB\n- B: 7 GB\n- C: 8 GB\n- D: 11 GB\n"
                "Regeln:\n1. Gesamt-RAM <= 18 GB.\n2. A und D dürfen NICHT gleichzeitig laufen (Port-Konflikt).\n"
                "3. Wenn B läuft, muss auch C laufen.\n4. Maximiere zuerst die ANZAHL der laufenden Dienste; "
                "bei Gleichstand gewinnt die Kombination mit höherem Gesamt-RAM."
            ),
            "verify": v_c09,
        },
        {
            "id": "C10_homelab_arch_json", "domain": "architecture_de", "temperature": 0.1, "tools": None,
            "prompt": (
                "Ein Proxmox-Host betreibt einen Datenbank-LXC (Postgres + Redis) auf Consumer-NVMe. "
                "Gib eine kompakte Architektur-Empfehlung als reines JSON ohne Markdown:\n"
                '{"backup_strategy": "...", "nvme_wear_mitigation": "...", '
                '"rollback_steps": ["Schritt 1", "Schritt 2", "Schritt 3"], "risk_level": "low|medium|high"}'
            ),
            "verify": v_c10,
        },
    ]


def run_one_card(
    base_url: str,
    model: str,
    card: dict[str, Any],
    *,
    max_tokens: int,
    timeout: float,
    extra_body: dict[str, Any] | None,
    use_stream: bool,
) -> dict[str, Any]:
    # Non-stream for tool-call cards when server streaming tool deltas could be quirky
    stream_mode = use_stream and (card["tools"] is None)
    r = chat_stream(
        base_url,
        model,
        [{"role": "user", "content": card["prompt"]}],
        max_tokens=max_tokens,
        temperature=card["temperature"],
        tools=card["tools"],
        tool_choice="auto" if card["tools"] is not None else None,
        timeout=timeout,
        extra_body=extra_body,
        use_stream=stream_mode,
    )
    if not r.get("ok"):
        return {
            "id": card["id"],
            "domain": card["domain"],
            "ok": False,
            "passed": False,
            "score": 0.0,
            "elapsed_s": r.get("elapsed_s"),
            "error": r.get("error"),
        }
    passed, score, checks = card["verify"](r)
    return {
        "id": card["id"],
        "domain": card["domain"],
        "ok": True,
        "passed": passed,
        "score": score,
        "checks": checks,
        "elapsed_s": r.get("elapsed_s"),
        "ttft_s": r.get("ttft_s"),
        "prompt_tokens": r.get("prompt_tokens"),
        "completion_tokens": r.get("completion_tokens"),
        "decode_tps": r.get("decode_tps"),
        "prefill_tps": r.get("prefill_tps"),
        "finish_reason": r.get("finish_reason"),
    }


def summarize_phase(items: list[dict[str, Any]], wall_s: float, concurrency: int) -> dict[str, Any]:
    n = len(items)
    passed = sum(1 for x in items if x.get("passed"))
    errs = sum(1 for x in items if not x.get("ok"))
    avg_score = round(sum(float(x.get("score") or 0.0) for x in items) / n, 3) if n else 0.0
    total_tok = sum(int(x.get("completion_tokens") or 0) for x in items if x.get("ok"))
    ttfts = sorted(float(x["ttft_s"]) for x in items if x.get("ttft_s") is not None)
    dec_rates = [float(x["decode_tps"]) for x in items if x.get("decode_tps")]
    mean_card_s = round(sum(float(x.get("elapsed_s") or 0.0) for x in items) / n, 2) if n else None
    sec_per_solved = round(wall_s / passed, 2) if passed > 0 else None
    cards_per_hour = round((passed / wall_s) * 3600.0, 1) if wall_s > 0 else 0.0
    return {
        "concurrency": concurrency,
        "total_cards": n,
        "passed_cards": passed,
        "pass_rate": round(passed / n, 3) if n else 0.0,
        "avg_score": avg_score,
        "err_count": errs,
        "wall_s": round(wall_s, 2),
        "mean_card_s": mean_card_s,
        "sec_per_solved_card": sec_per_solved,
        "solved_cards_per_hour": cards_per_hour,
        "total_completion_tokens": total_tok,
        "aggregate_tok_per_s": round(total_tok / wall_s, 2) if wall_s > 0 else 0.0,
        "avg_decode_tps": round(sum(dec_rates) / len(dec_rates), 2) if dec_rates else None,
        "ttft_p50_s": round(ttfts[len(ttfts) // 2], 2) if ttfts else None,
        "ttft_max_s": round(ttfts[-1], 2) if ttfts else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:11436")
    ap.add_argument("--model", default="")
    ap.add_argument("--output", required=True)
    ap.add_argument("--proc-pattern", default="llama-server|splash|omlx|magnitude")
    ap.add_argument("--reasoning-effort", default="")
    ap.add_argument("--max-tokens", type=int, default=3072)
    ap.add_argument("--timeout", type=float, default=360.0)
    ap.add_argument("--skip-c2", action="store_true")
    ap.add_argument("--skip-c4", action="store_true")
    ap.add_argument("--no-stream", action="store_true")
    args = ap.parse_args()

    opener = make_opener()
    model = args.model or detect_model(args.base_url, opener)
    extra = {"reasoning_effort": args.reasoning_effort} if args.reasoning_effort else None
    use_stream = not args.no_stream
    print(f"[card-v3] Candidate={args.name} model={model} effort={args.reasoning_effort or 'default'} max_tok={args.max_tokens}", flush=True)

    # Warm-up (NOT timed, NOT counted in NVMe/telemetry)
    print("[card-v3] Warm-up request...", flush=True)
    wu = chat_stream(
        args.base_url, model,
        [{"role": "user", "content": "Antworte nur mit OK."}],
        max_tokens=32, temperature=0.0, timeout=180.0, extra_body=extra, use_stream=False,
    )
    print(f"[card-v3] Warm-up done ok={wu.get('ok')} elapsed={wu.get('elapsed_s')}s", flush=True)
    time.sleep(1.0)

    cards = build_cards()
    card_map = {c["id"]: c for c in cards}

    sampler = TelemetrySampler(args.proc_pattern, interval=1.0)
    sampler.start()
    t_all = time.perf_counter()

    # Phase C=1 (10 cards sequential)
    print("[card-v3] Phase C=1 (10 cards serial)...", flush=True)
    m_c1 = sampler.mark()
    t0 = time.perf_counter()
    c1_items = []
    for c in cards:
        res = run_one_card(args.base_url, model, c, max_tokens=args.max_tokens, timeout=args.timeout, extra_body=extra, use_stream=use_stream)
        c1_items.append(res)
        print(f"  [C1] {res['id']:26s} pass={res['passed']} score={res['score']:.2f} s={res.get('elapsed_s')} tok={res.get('completion_tokens')} tps={res.get('decode_tps')}", flush=True)
    c1_wall = time.perf_counter() - t0
    c1_summary = summarize_phase(c1_items, c1_wall, 1)
    c1_summary["telemetry"] = sampler.summarize_since(m_c1)

    # Phase C=2 (6 diverse cards, 2 parallel workers)
    c2_summary, c2_items = None, []
    if not args.skip_c2:
        c2_ids = ["C01_email_triage_json", "C03_contract_vat_math", "C04_mac_incident_tools", "C06_python_tokenbucket", "C07_python_interval_merge", "C09_logic_scheduling"]
        print("[card-v3] Phase C=2 (6 cards, 2 parallel)...", flush=True)
        m_c2 = sampler.mark()
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=2) as ex:
            futs = [
                ex.submit(run_one_card, args.base_url, model, card_map[cid], max_tokens=args.max_tokens, timeout=args.timeout, extra_body=extra, use_stream=use_stream)
                for cid in c2_ids
            ]
            for f in as_completed(futs):
                c2_items.append(f.result())
        c2_wall = time.perf_counter() - t0
        c2_summary = summarize_phase(c2_items, c2_wall, 2)
        c2_summary["telemetry"] = sampler.summarize_since(m_c2)
        print(f"  [C2] pass={c2_summary['passed_cards']}/{c2_summary['total_cards']} wall={c2_summary['wall_s']}s cards/h={c2_summary['solved_cards_per_hour']} min_free={c2_summary['telemetry']['min_free_pct']}% swap_d={c2_summary['telemetry']['swapouts_delta']}", flush=True)

    # Phase C=4 (8 diverse cards, 4 parallel workers)
    c4_summary, c4_items = None, []
    if not args.skip_c4:
        c4_ids = ["C01_email_triage_json", "C02_german_draft_formal", "C03_contract_vat_math", "C04_mac_incident_tools", "C06_python_tokenbucket", "C07_python_interval_merge", "C09_logic_scheduling", "C10_homelab_arch_json"]
        print("[card-v3] Phase C=4 (8 cards, 4 parallel)...", flush=True)
        m_c4 = sampler.mark()
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [
                ex.submit(run_one_card, args.base_url, model, card_map[cid], max_tokens=args.max_tokens, timeout=args.timeout, extra_body=extra, use_stream=use_stream)
                for cid in c4_ids
            ]
            for f in as_completed(futs):
                c4_items.append(f.result())
        c4_wall = time.perf_counter() - t0
        c4_summary = summarize_phase(c4_items, c4_wall, 4)
        c4_summary["telemetry"] = sampler.summarize_since(m_c4)
        print(f"  [C4] pass={c4_summary['passed_cards']}/{c4_summary['total_cards']} wall={c4_summary['wall_s']}s cards/h={c4_summary['solved_cards_per_hour']} min_free={c4_summary['telemetry']['min_free_pct']}% swap_d={c4_summary['telemetry']['swapouts_delta']}", flush=True)

    total_wall = round(time.perf_counter() - t_all, 2)
    telemetry = sampler.stop()

    report = {
        "name": args.name,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model": model,
        "reasoning_effort": args.reasoning_effort or "default",
        "max_tokens": args.max_tokens,
        "warmup": {"ok": wu.get("ok"), "elapsed_s": wu.get("elapsed_s")},
        "total_duration_s": total_wall,
        "telemetry": telemetry,
        "C1": {"summary": c1_summary, "cards": c1_items},
        "C2": {"summary": c2_summary, "cards": c2_items} if c2_summary else None,
        "C4": {"summary": c4_summary, "cards": c4_items} if c4_summary else None,
    }
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    nv = telemetry.get("nvme_delta") or {}
    nv_r_gb = round(nv["read_mb"] / 1024.0, 2) if nv.get("read_mb") is not None else "n/a"
    nv_w_mb = nv["written_mb"] if nv.get("written_mb") is not None else "n/a"
    c2_str = f"{c2_summary['passed_cards']}/{c2_summary['total_cards']}({c2_summary['solved_cards_per_hour']}/h)" if c2_summary else "skip"
    c4_str = f"{c4_summary['passed_cards']}/{c4_summary['total_cards']}({c4_summary['solved_cards_per_hour']}/h)" if c4_summary else "skip"
    print(
        f"[DONE] {args.name} | C1={c1_summary['passed_cards']}/10 s/sol={c1_summary['sec_per_solved_card']} "
        f"{c1_summary['solved_cards_per_hour']}/h | C2={c2_str} | C4={c4_str} | "
        f"min_free={telemetry['min_free_pct']}% swap_d={telemetry['swapouts_delta']} "
        f"nvme_r={nv_r_gb}GB nvme_w={nv_w_mb}MB rd={telemetry['rustdesk_always_alive']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
