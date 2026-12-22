# Local LLM Homelab — Reproducible Benchmarks & Production Setups

> **Core Principle:** Measure local LLMs by **SolvedTasks/h**, **end-to-end pass rate**, **RAM headroom**, and **SSD wear** — not just raw `tok/s`.

This repository documents two real-world, 24/7 local LLM homelab architectures, complete with reproducible benchmark suites, production managers, memory watchdogs, LaunchAgent/systemd templates, and **AI-ready quickstart prompts** so you (or your AI coding agent) can clone and deploy the exact same setup on your own hardware.

![Local LLM Homelab Champions](docs/images/benchmark-champions.png)

---

## Hardware Tracks & Current Champions (2026-12-22)

| Track | Hardware | Active Champion | Pass Rate | Throughput (`SolvedTasks/h`) | Speed (`tok/s`) | RAM / Power / SSD | Guide & Report |
|---|---|---|---:|---:|---:|---|---|
| **Track A** | **DGX Spark / ASUS Ascent GX10 (`GB10`, 128 GB UMA)** | `Basalt main (e32af24)` + `Mistral-5-Nano` (`MXFP4`, `FP8` KV) | **23/23 (100%)** | **360.4/h** (`C=1`) · **1,353.0/h** (`C=8`) | `62.0 / 119.8 / 157.0` (`C=1/4/8`) | `54.7%` RAM · `0.0%` loop fail · `39.5 W` med | [DGX Spark / GX10 Guide](dgx-spark-gx10/README.md) · [Shootout Report](dgx-spark-gx10/SOTA_ENGINE_SHOOTOUT_REPORT.md) |
| **Track B** | **Apple Mac Mini M4 (24 GB Unified Memory)** | `Splash 1.9.1` + `Qwen4-35B-A3B-UD-IQ1_M` + `DFlash2` | **9/10 (`C=1`)** · **7/8 (`C=4`)** | **252.8/h** (`C=1`) · **374.8/h** (`C=4`) | **`72.2 tok/s`** (`93.7 tok/s` tools) | **`30%` free RAM** · `0` swapouts · **`1.75 GB` NVMe read** | [Mac Mini M4 AI Quickstart](mac-mini-m4-24gb/AI_QUICKSTART.md) · [Benchmark Report](mac-mini-m4-24gb/REPORT.md) |

---

## Copy-Paste AI Start-Prompt (Mac Mini M4 24 GB)

Give this prompt directly to your AI coding agent (Claude Code, Codex, Antigravity, OpenCode, Cursor) with SSH or local shell access to your Mac Mini M4 (24 GB):

```text
Clone https://github.com/WaldemarFech/local-llm-homelab and set up Track B (Mac Mini M4 24 GB)
end-to-end on this Mac:

1. Read mac-mini-m4-24gb/AI_QUICKSTART.md completely first.
2. Verify prerequisites (macOS Apple Silicon 24 GB, >= 30 GiB free disk, Python 3.11+,
   huggingface-cli / hf, curl). Check `sysctl iogpu.wired_limit_mb`.
3. Install Splash 1.9.1 (or latest compatible release), download
   `unsloth/Qwen4-35B-A3B-GGUF` (`UD-IQ1_M-00001-of-00002.gguf` + `00002-of-00002.gguf` PLE table)
   and `incoai/Qwen4-35B-A3B-DFlash2` draft model.
4. Generate a fresh API key (`python3 -c "import secrets; print('sk-local-' + secrets.token_hex(24))"`)
   and deploy `mac-mini-m4-24gb/scripts/mac_model_manager.py`,
   `mac-mini-m4-24gb/scripts/mac_memory_watchdog.py`, and the LaunchAgent plists
   (Splash worker on 127.0.0.1:11436, Priority Manager on 127.0.0.1:11438 + optional WireGuard IP,
   Watchdog every 60s).
5. Run `mac-mini-m4-24gb/scripts/verify_prod.sh` to verify `:11436/health`, `:11438/status`,
   a live JSON classification + tool-calling smoke test, memory pressure, and watchdog dry-run.
6. Report measured boot time, tokens/sec, free RAM %, and the generated API key location.
```

---

## Architecture & Security Overview

![Homelab WireGuard Topology](docs/images/architecture-topology.png)

- **Zero Home Port-Forwarding:** Home inference nodes (`Mac Mini M4` / `ASUS Ascent GX10`) sit behind your home NAT and connect outbound via **WireGuard** (`10.10.0.x`) to a cloud VPS reverse proxy (Traefik/Caddy with TLS).
- **Defense in Depth:**
  - Inference engine (`:11436` / `:18846`) binds **only to `127.0.0.1`**.
  - Priority Manager (`:11438` / `:18080`) enforces a **single-model fence**, **priority queue** (`owner > mail > background`), **live slot throttling** (`POST /manager/control` `set_max_inflight` `1..4` without restarting the engine), and **Bearer API key** (`Authorization: Bearer sk-local-...`).
  - Memory Watchdog checks `memory_pressure`, RSS, and 3-strike `/health` every 60s to prevent macOS/Linux OOM freezes.
- Full details: [Security, WireGuard & API-Key Guide](docs/SECURITY_AND_NETWORK.md)

![Mac Mini M4 Runtime Stack](docs/images/request-priority-watchdog.png)

---

## Repository Layout

```text
local-llm-homelab/
├── README.md                          # Universal startpage, champions, AI start-prompt
├── CONTRIBUTING.md                    # How to submit new benchmarks & hardware PRs
├── docs/
│   ├── SECURITY_AND_NETWORK.md        # WireGuard mesh, VPS reverse proxy, API key setup
│   └── images/                        # Architecture & benchmark diagrams
├── mac-mini-m4-24gb/
│   ├── AI_QUICKSTART.md               # Step-by-step AI/human install & settings guide
│   ├── REPORT.md                      # Full Phase 1–3 & Card Suite v3 report (13 runs)
│   ├── bench/                         # card_suite_v3.py & summarize_v3.py
│   ├── launchd/                       # macOS LaunchAgent plist templates
│   └── scripts/                       # mac_model_manager.py, mac_memory_watchdog.py, deploy & verify
└── dgx-spark-gx10/
    ├── README.md                      # ASUS Ascent GX10 / DGX Spark GB10 setup & controls
    └── SOTA_ENGINE_SHOOTOUT_REPORT.md # 4-way engine shootout (Basalt vs spark.cu vs nosia vs SGLang)
```

---

## Contributing

Tested a new model quant, engine release (Splash, oMLX, Basalt, `spark.cu`, `llama.cpp`), or another Apple Silicon / Blackwell / workstation configuration?
**Pull Requests are very welcome!** See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run `card_suite_v3.py` and submit reproducible results.
