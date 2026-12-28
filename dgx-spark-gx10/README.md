# Track A: NVIDIA DGX Spark / ASUS Ascent GX10 (`GB10`, 128 GB UMA)

**Active Champions (`2026-12-28`):** **`basalt v0.11.0`** (`--kv int8`, `48 GiB` conv-cache, `--conversation-cache-slots 48`, `--conversation-cache-min-tokens 4096`, `idle=600`, `ckpt=12800`, `evict=value`) — `DGX-1` runs **`Muse-Glimmer-1.5-30B-NVFP4.basalt`** (`DFlash-2` block-16, **`14` slots**, **`98–100%` prod pass**, **`54.5–92.6 ok/h`**, **`+60 GiB` RAM freed vs SGLang**, `oom=0`), while `DGX-2` is live in **`w667` `30m` extended trial (`KEEP_30M_TRIAL`)** on **`GoofyFarmer/V-AI-35B-A3B-Basalt-NVFP4`** (`DFlash-2 --spec 8`, `--ple-io direct`, **`206.3 tok/s` mean / `245–271 tok/s` 5m** [`~2×` baseline], **`10/10` `100%`**, **`119/119` `end=stop`**, **`52.5 cards/h`**, **`91.3%` peak cache hit**, **`71.6 GiB` free RAM** at `34–53 W`, verifying `change`/verifier accept rate before final sign-off). *Multimodal:* **native VLM** (`Muse-Glimmer` 1.8B ViT-G/14, `V-AI-35B` `--vision dynamic` in `basalt v0.11.0`; currently launched text-only in coding pool).

> **Previous Champion (`2026-12-22`):** **`Basalt main (e32af24)`** serving **`Mistral-5-Nano` (`MXFP4`, `FP8` KV, `high-1024`)** — **23/23 (100%) pass**, **360.4 Tasks/h (`C=1`)**, **1,353.0 Tasks/h (`C=8`)**, **0.0% loop fail**, **54.7% RAM**, **39.5 W** median power.

---

## 1. Hardware & Key Finding: `tok/s != SolvedTasks/h`

- **Hardware:** NVIDIA DGX Spark / ASUS Ascent GX10 (`GB10` Grace Blackwell SoC, **128 GB Unified Memory**).
- **Headline Lesson:** In our 4-way engine shootout (`Basalt` vs `spark.cu v7` vs `nosia-nano v10.1.0` vs `SGLang`), **`spark.cu v7-turbo` (2.25 bpw LDLQ)** achieved the fastest raw `tok/s` (**102.7 / 191.4 / 203.9 tok/s**), yet scored **41% fewer `SolvedTasks/h` at `C=1`** and **29% fewer at `C=8`** (`967.0` vs `1,353.0`) because aggressive quantization caused `2.5×` more wasted tokens (`1,646` vs `661 tok/solved`) and `json_strict` / `diff_gen` failures.
- **Full Benchmark Matrix:** See [SOTA_ENGINE_SHOOTOUT_REPORT.md](SOTA_ENGINE_SHOOTOUT_REPORT.md).

---

## 2. Entry Points & Control Architecture

| Endpoint / Port | Role | Auth |
|---|---|---|
| `127.0.0.1:18846` | Underlying inference container (`Basalt main` / `spark.cu` / `SGLang`) | Localhost only |
| `127.0.0.1:18080` (or WG `10.10.0.11:18080`) | **DGX Model Manager** (OpenAI-compatible `/v1/chat/completions`, `/v1/models`, `/health`, `/manager/state`) | Bearer token (via proxy/WireGuard) |
| `127.0.0.1:18082` | Telemetry `/stats` (`up`, `model`, `port`, `error`) | Localhost / monitoring |
| `POST /manager/control` | Lifecycle control (`stop_active`, `pause_until_reboot`, `resume_autoload`, `set_model_enabled`) | Header `X-DGX-Manager-Token` |

---

## 3. Production Design Highlights

1. **Single-Engine Policy + Explicit Errors:** At most one inference container runs at a time. Requesting a disabled/unknown model returns an explicit HTTP error (`403 model_disabled`, `404 unknown_model`, `429 engine_busy`, `503 manager_paused`) — never a silent fallback.
2. **Docker-Label OOM Watchdog:** Monitors only containers labeled `io.codex.dgx-manager=true` + matching model ID; stops the container cleanly if `MemAvailable` drops below threshold, swap delta spikes, or `oom_kill` increments.
3. **Prefix Caching + Per-Request Effort:** Both `Basalt main` and `spark.cu v7` support per-request `reasoning_effort` / `thinking_budget` without container restarts, and reuse KV prefix blocks across multi-turn agent sessions.
4. **Power & Thermal Efficiency:** `Basalt main` (`Mistral-5-Nano MXFP4`) runs in `P0 (~2,405 MHz)` at **`39.5 W` median (`69 °C`)** — less than half the power of dense/30B BF16 KV workloads (`~89.9 W` / `84 °C`).
