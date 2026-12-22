#!/usr/bin/env python3
"""macOS memory + HTTP liveness watchdog for local.jarvis.mac-worker & mac-model-manager.

Stdlib-only Python 3.11+. Checks vm_stat / memory_pressure, llama-server RSS, AND
127.0.0.1:11436 / :11438 /health liveness (3-strike consecutive failure guard so normal
inference load never false-triggers a restart).
Defaults to --dry-run for safe testing; pass --no-dry-run to execute
`launchctl kickstart -k` when thresholds are breached.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

STRIKE_FILE = Path("/tmp/mac-watchdog-strikes.json")
HTTP_STRIKE_LIMIT = 3


def parse_vm_stat(output: str) -> dict[str, int]:
    """Parse macOS `vm_stat` output into page counts and page_size_bytes."""
    page_size = 16384
    m = re.search(r"page size of (\d+) bytes", output)
    if m:
        page_size = int(m.group(1))
    stats: dict[str, int] = {"page_size_bytes": page_size}
    for line in output.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        val_clean = val.strip().rstrip(".")
        if val_clean.isdigit():
            norm_key = key.strip().strip('"').lower().replace(" ", "_").replace("-", "_")
            stats[norm_key] = int(val_clean)
    return stats


def parse_memory_pressure(output: str) -> int | None:
    """Extract System-wide memory free percentage from `memory_pressure` output."""
    m = re.search(r"System-wide memory free percentage:\s*(\d+)%", output)
    return int(m.group(1)) if m else None


def parse_ps_rss_kb(output: str, process_substring: str = "llama-server") -> int:
    """Sum RSS in KiB for processes matching `process_substring` from `ps -eo pid,rss,comm`."""
    total_kb = 0
    for line in output.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        _pid, rss_str, comm = parts
        if process_substring in comm and rss_str.isdigit():
            total_kb += int(rss_str)
    return total_kb


def evaluate_health(
    free_pct: int | None,
    rss_kb: int,
    swapouts: int | None,
    min_free_pct: int = 8,
    max_rss_gib: float = 16.0,
) -> tuple[bool, list[str]]:
    """Return (should_restart, reasons) based on configured safety thresholds."""
    reasons: list[str] = []
    rss_gib = rss_kb / (1024 * 1024)
    if free_pct is not None and free_pct < min_free_pct:
        reasons.append(f"memory_free_pct={free_pct}% < min_free_pct={min_free_pct}%")
    if rss_gib > max_rss_gib:
        reasons.append(f"llama_rss_gib={rss_gib:.2f} > max_rss_gib={max_rss_gib:.2f}")
    return (len(reasons) > 0, reasons)


def probe_http_health(url: str, timeout: float = 4.0) -> tuple[bool, str]:
    """Check /health returning HTTP 200 and JSON status=='ok'."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False, f"http_{resp.status}"
            body = resp.read().decode("utf-8", errors="replace").strip()
            try:
                data = json.loads(body)
                if isinstance(data, dict):
                    st = str(data.get("status") or "").lower()
                    if st in ("ok", "ready", "healthy") or data.get("ok") is True or data.get("ready") is True:
                        return True, "ok"
            except Exception:
                if body.lower() in ("ok", "ready", "healthy"):
                    return True, "ok"
            return False, f"bad_status:{body[:40]}"
    except Exception as exc:
        return False, str(exc)[:80]


def _load_strikes(path: Path = STRIKE_FILE) -> dict[str, int]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): int(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_strikes(data: dict[str, int], path: Path = STRIKE_FILE) -> None:
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


def run_once(
    label: str = "local.jarvis.mac-worker",
    uid: int | None = None,
    min_free_pct: int = 8,
    max_rss_gib: float = 16.0,
    dry_run: bool = True,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    http_checks: bool = True,
) -> dict[str, Any]:
    """Collect macOS memory + HTTP liveness metrics, evaluate thresholds, and optionally kickstart."""
    target_uid = os.getuid() if (uid is None and hasattr(os, "getuid")) else (uid or 501)

    vm_res = runner(["vm_stat"], capture_output=True, text=True, check=False)
    mp_res = runner(["memory_pressure"], capture_output=True, text=True, check=False)
    ps_res = runner(["ps", "-eo", "pid,rss,comm"], capture_output=True, text=True, check=False)

    vm_stats = parse_vm_stat(vm_res.stdout or "")
    free_pct = parse_memory_pressure(mp_res.stdout or "")
    rss_kb = (
        parse_ps_rss_kb(ps_res.stdout or "", "llama-server")
        + parse_ps_rss_kb(ps_res.stdout or "", "engine/splash")
        + parse_ps_rss_kb(ps_res.stdout or "", "omlx")
    )
    swapouts = vm_stats.get("swapouts")

    should_restart, reasons = evaluate_health(
        free_pct=free_pct,
        rss_kb=rss_kb,
        swapouts=swapouts,
        min_free_pct=min_free_pct,
        max_rss_gib=max_rss_gib,
    )

    restarted_labels: list[str] = []
    if should_restart:
        restarted_labels.append(label)

    http_status: dict[str, str] = {}
    if http_checks:
        strikes = _load_strikes()
        targets = [
            ("worker", label, "http://127.0.0.1:11436/health"),
            ("manager", "local.jarvis.mac-model-manager", "http://127.0.0.1:11438/health"),
        ]
        for key, tgt_label, url in targets:
            ok, msg = probe_http_health(url)
            http_status[key] = msg
            if ok:
                strikes[key] = 0
            else:
                strikes[key] = strikes.get(key, 0) + 1
                if strikes[key] >= HTTP_STRIKE_LIMIT:
                    reasons.append(f"{key}_health_failed_x{strikes[key]}: {msg}")
                    if tgt_label not in restarted_labels:
                        restarted_labels.append(tgt_label)
                    if not dry_run:
                        strikes[key] = 0
        _save_strikes(strikes)

    action = "none"
    cmds = [["launchctl", "kickstart", "-k", f"gui/{target_uid}/{lbl}"] for lbl in restarted_labels]
    if restarted_labels:
        if dry_run:
            action = "dry_run_restart"
        else:
            for c in cmds:
                runner(c, capture_output=True, text=True, check=True)
            action = "restarted:" + ",".join(restarted_labels)

    return {
        "t": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "free_pct": free_pct,
        "rss_gib": round(rss_kb / (1024 * 1024), 2),
        "swapouts": swapouts,
        "http": http_status,
        "should_restart": bool(restarted_labels),
        "reasons": reasons,
        "action": action,
        "cmds": cmds,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="macOS memory + HTTP liveness watchdog")
    parser.add_argument("--label", default="local.jarvis.mac-worker")
    parser.add_argument("--min-free-pct", type=int, default=8)
    parser.add_argument("--max-rss-gib", type=float, default=16.0)
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--no-dry-run", dest="dry_run", action="store_false")
    args = parser.parse_args(argv)

    if sys.platform != "darwin":
        print(f"WARN: mac_memory_watchdog targets darwin (current: {sys.platform})", file=sys.stderr)
        return 0

    result = run_once(
        label=args.label,
        min_free_pct=args.min_free_pct,
        max_rss_gib=args.max_rss_gib,
        dry_run=args.dry_run,
    )
    print(result, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
