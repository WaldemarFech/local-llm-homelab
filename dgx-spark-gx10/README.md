# Track A: NVIDIA DGX Spark / ASUS Ascent GX10 (`GB10`, 128 GB UMA)

**Active Champions (`2026-12-28`):** **`basalt v0.11.0`** / **`basalt main` (`18fa5d9d34`, `DGX-2` `w701+704` live `30m` A/B at `20:40Z`)** serving **`Muse-Glimmer-1.5-30B-NVFP4.basalt`** (`DFlash-2` block-16, `--kv int8` [avoiding `#4722` `--kv nvfp4` accuracy drop `9.3 → 5.0`], **`--reasoning-wrap-up bare`**, `48 GiB` conv-cache, `--conversation-cache-slots 48`, `--conversation-cache-min-tokens 4096`, `idle=600`, `ckpt=12800`, `evict=value`). After `V-AI-35B-A3B-Basalt-NVFP4` dropped to **`2/5` (`40%`)** on `change` cards with `3` runaway thinking loops over `43 min` (`w675` `REVERT`, `18:09Z–18:52Z`, despite `31/31` on `plan/propose/review`), `DGX-2` drained cleanly (`0` kills) back to **`Muse-Glimmer-1.5-30B-NVFP4.basalt`** (`97.7%` `change ok`, `211/216` — previously mislabeled by a stale `qwen4-35b-a3b-nvfp4-basalt` alias). In `Waves 681–702`, switching `--reasoning-wrap-up model → bare` fixed `jesdga95/basalt#2189` prompt echoing (`13 → 0` echoes, **`476` `end=stop`**, **`0` prod `end=length`**, `461` assistant msgs / `681` tool calls, `0` JSON/self-loop errors across `4/4` live `2048`-token cutoffs) and promoted cleanly to both DGX Spark units (noting honestly that `model_benchmarks` `avg_tok_s` included KV-cache prompt reads while genuine per-stream `gen_tok_s` is `~2.4–7.1 tok/s`); meanwhile `Qwen3.8-27B` was skipped (`w681`, Terminal-Bench v4.1 `5.6` vs `Qwen4` `21.2` vs `Muse-Glimmer-1.5` `34.9`; DeepSWE v1.1 `49.1` vs `63.0` vs `74.1`), and the `basalt main` (`18fa5d9d34`) sidecar recorded an early *n=1* cold `17.6K`-token prefill of **`3,531 tok/s`** (`dl=6.85`, `40.4 tok/s` decode) vs `v0.11.0`'s `2,483 tok/s` (`30m` A/B still running). *Multimodal:* **native VLM** (`Muse-Glimmer` 1.8B ViT-G/14, `--vision dynamic` in `basalt`; currently launched text-only in coding pool).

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
