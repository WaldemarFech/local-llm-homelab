#!/usr/bin/env python3
"""Portable deployer for Qwen4-35B-A3B-UD-IQ1_M + DFlash2 on Splash 1.9.1 (macOS Apple Silicon)."""

from __future__ import annotations

import argparse
import os
import pathlib
import plistlib
import shutil
import subprocess
import sys
import time
import urllib.request

HOME = pathlib.Path.home()
UID = os.getuid()
LA_DIR = HOME / "Library" / "LaunchAgents"
SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent


def atomic_write_bytes(path: pathlib.Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".new")
    tmp.write_bytes(data)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def ensure_weights(models_root: pathlib.Path, hf_bin: str) -> tuple[pathlib.Path, pathlib.Path]:
    d_iq1m = models_root / "qwen4-35b-a3b-ud-iq1-m"
    d_draft = models_root / "qwen4-dflash2-original"
    d_iq1m.mkdir(parents=True, exist_ok=True)
    d_draft.mkdir(parents=True, exist_ok=True)

    gguf_1 = d_iq1m / "UD-IQ1_M" / "Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf"
    gguf_2 = d_iq1m / "UD-IQ1_M" / "Qwen4-35B-A3B-UD-IQ1_M-00002-of-00002.gguf"
    if not gguf_1.exists():
        print("[deploy] Downloading unsloth/Qwen4-35B-A3B-GGUF UD-IQ1_M (part 1, 10.83 GB)...")
        subprocess.run(
            [hf_bin, "download", "unsloth/Qwen4-35B-A3B-GGUF",
             "UD-IQ1_M/Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf", "--local-dir", str(d_iq1m)],
            check=True,
        )
    if not gguf_2.exists():
        print("[deploy] Downloading unsloth/Qwen4-35B-A3B-GGUF UD-IQ1_M (part 2 PLE table, 11 GB)...")
        subprocess.run(
            [hf_bin, "download", "unsloth/Qwen4-35B-A3B-GGUF",
             "UD-IQ1_M/Qwen4-35B-A3B-UD-IQ1_M-00002-of-00002.gguf", "--local-dir", str(d_iq1m)],
            check=True,
        )
    if not (d_draft / "config.json").exists():
        print("[deploy] Downloading incoai/Qwen4-35B-A3B-DFlash2 draft (754 MB)...")
        subprocess.run(
            [hf_bin, "download", "incoai/Qwen4-35B-A3B-DFlash2", "--local-dir", str(d_draft)],
            check=True,
        )
    return gguf_1, d_draft


def install_scripts(runtime_dir: pathlib.Path) -> None:
    runtime_dir.mkdir(parents=True, exist_ok=True)
    for name in ("mac_model_manager.py", "mac_memory_watchdog.py"):
        src = SCRIPTS_DIR / name
        dst = runtime_dir / name
        shutil.copy2(src, dst)
        os.chmod(dst, 0o755)
        subprocess.run([sys.executable, "-m", "py_compile", str(dst)], check=True)
        print(f"[deploy] Installed {dst}")


def write_plists(
    sroot: pathlib.Path,
    runtime_dir: pathlib.Path,
    gguf_1: pathlib.Path,
    draft_dir: pathlib.Path,
    max_mem: str,
    wg_host: str,
    api_key: str,
    max_inflight: int,
) -> None:
    model_id = "Qwen4-35B-A3B-UD-IQ1_M"
    worker_doc = {
        "Label": "local.jarvis.mac-worker",
        "ProgramArguments": [
            f"{sroot}/python/bin/python3",
            "-m", "install.launcher", "serve",
            "--model", "unsloth/Qwen4-35B-A3B-GGUF:UD-IQ1_M",
            "--model-dir", str(gguf_1),
            "--draft-model", str(draft_dir),
            "--language-only",
            "--offline",
            "--host", "127.0.0.1",
            "--port", "11436",
            "--max-context", "262144",
            "--max-memory", max_mem,
            "--kv-format", "nvfp4",
            "--state-format", "bf16",
            "--max-cache-disk", "0",
            "--ple-memory", "auto",
            "--ple-file-cache", "auto",
            "--expert-memory", "auto",
            "--expert-file-cache", "on",
            "--max-concurrent-requests", "4",
            "--served-model-name", model_id,
            "--no-webui",
        ],
        "EnvironmentVariables": {"PYTHONPATH": str(sroot)},
        "KeepAlive": True,
        "RunAtLoad": True,
        "ThrottleInterval": 15,
        "StandardOutPath": "/tmp/jarvis-mac-worker.log",
        "StandardErrorPath": "/tmp/jarvis-mac-worker.err",
    }
    atomic_write_bytes(LA_DIR / "local.jarvis.mac-worker.plist", plistlib.dumps(worker_doc))

    mgr_args = [
        sys.executable,
        str(runtime_dir / "mac_model_manager.py"),
        "--host", "127.0.0.1",
        "--port", "11438",
        "--upstream", "http://127.0.0.1:11436",
        "--active-model", model_id,
        "--max-inflight", str(max_inflight),
    ]
    if wg_host:
        mgr_args.extend(["--wg-host", wg_host])
    mgr_doc: dict = {
        "Label": "local.jarvis.mac-model-manager",
        "ProgramArguments": mgr_args,
        "KeepAlive": True,
        "RunAtLoad": True,
        "StandardOutPath": "/tmp/mac-model-manager.log",
        "StandardErrorPath": "/tmp/mac-model-manager.err.log",
    }
    if api_key:
        mgr_doc["EnvironmentVariables"] = {"LOCAL_LLM_API_KEY": api_key}
    atomic_write_bytes(LA_DIR / "local.jarvis.mac-model-manager.plist", plistlib.dumps(mgr_doc))

    wd_doc = {
        "Label": "local.jarvis.mac-memory-watchdog",
        "ProgramArguments": [
            sys.executable,
            str(runtime_dir / "mac_memory_watchdog.py"),
            "--no-dry-run",
            "--max-rss-gib", "19.5",
        ],
        "RunAtLoad": True,
        "StartInterval": 60,
        "StandardOutPath": "/tmp/mac-memory-watchdog.log",
        "StandardErrorPath": "/tmp/mac-memory-watchdog.err.log",
    }
    atomic_write_bytes(LA_DIR / "local.jarvis.mac-memory-watchdog.plist", plistlib.dumps(wd_doc))
    print("[deploy] Wrote LaunchAgent plists")


def reload_services() -> None:
    labels = [
        "local.jarvis.mac-memory-watchdog",
        "local.jarvis.mac-model-manager",
        "local.jarvis.mac-worker",
    ]
    for lbl in labels:
        subprocess.run(["launchctl", "bootout", f"gui/{UID}/{lbl}"], capture_output=True)
    time.sleep(2)
    for lbl in ("local.jarvis.mac-worker", "local.jarvis.mac-model-manager"):
        plist = LA_DIR / f"{lbl}.plist"
        r = subprocess.run(["launchctl", "bootstrap", f"gui/{UID}", str(plist)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"Failed to bootstrap {lbl}: {r.stderr}")

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for i in range(45):
        try:
            with opener.open("http://127.0.0.1:11436/health", timeout=3) as resp:
                if resp.status == 200:
                    print(f"[deploy] Worker :11436/health OK after {(i + 1) * 2}s")
                    break
        except Exception:
            pass
        time.sleep(2)
    else:
        raise RuntimeError("Worker :11436/health timed out")

    strike_file = pathlib.Path("/tmp/mac-watchdog-strikes.json")
    if strike_file.exists():
        strike_file.unlink()
    r = subprocess.run(
        ["launchctl", "bootstrap", f"gui/{UID}", str(LA_DIR / "local.jarvis.mac-memory-watchdog.plist")],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"Failed to bootstrap watchdog: {r.stderr}")
    print("[deploy] All services online")


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy Mac Mini M4 24GB Splash 1.9.1 + Qwen4 UD-IQ1_M")
    parser.add_argument("--models-root", default=str(HOME / ".local/share/jarvis-mail-labeler/research-models"))
    parser.add_argument("--runtime-dir", default=str(HOME / "jarvis-mac-worker"))
    parser.add_argument("--splash-root", default="")
    parser.add_argument("--max-memory", default="16G")
    parser.add_argument("--wg-host", default="")
    parser.add_argument("--max-inflight", type=int, default=1)
    args = parser.parse_args()

    models_root = pathlib.Path(args.models_root)
    sroot = pathlib.Path(args.splash_root) if args.splash_root else (
        models_root / "splash-1.9.1/splash-1.9.1-arm64-macos26"
    )
    if not (sroot / "python/bin/python3").exists():
        raise FileNotFoundError(f"Splash 1.9.1 not found at {sroot}")

    hf_bin = shutil.which("hf") or shutil.which("huggingface-cli")
    if not hf_bin:
        raise FileNotFoundError("hf / huggingface-cli not found in PATH")

    api_key = os.environ.get("LOCAL_LLM_API_KEY", "").strip()
    gguf_1, draft_dir = ensure_weights(models_root, hf_bin)
    runtime_dir = pathlib.Path(args.runtime_dir)
    install_scripts(runtime_dir)
    write_plists(sroot, runtime_dir, gguf_1, draft_dir, args.max_memory, args.wg_host, api_key, args.max_inflight)
    reload_services()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
