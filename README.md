# Local LLM Homelab — Reproducible Benchmarks & Production Setups

> **Core Principle:** Measure local LLMs by **SolvedTasks/h**, **end-to-end pass rate**, **RAM headroom**, and **SSD wear** — not just raw `tok/s`.
>
> **Last Updated:** `2026-12-29` (`W763`/`W765`/`W766`/`W773`/`W778`: Proxmox-to-LXC direct atomic rootfs telemetry cut collector CPU `17×–31×` and RAM `15×–16×` with `0` `pct` spawns while `/proc/stat` deltas revealed `~56–58%` true host CPU; safe disk hygiene freed `~273 GiB` across inference nodes with zero downtime; dynamic CPU/RAM-aware MPPT + live quota telemetry + deterministic `auto`-model routing integrated an external desktop agent engine [`30.89s` first planning card]; and SOTA checks kept `basalt v0.11.0` [`--kv int8`] + `Splash 1.9.3` pinned while tracking `vLLM v0.36.0` — building on the `2026-12-28` `Wave 705` baseline below).
>
> **Maintenance Rule (`Stand: 2026-12-29`):** Always audit & update `README.md` with explicit dates of information on every push/update.

![Local LLM Homelab Champions (2026-12-22 Shootout)](docs/images/benchmark-champions.png)

> **Historical & Innovation Timelines (`2026-12-28`, 84 Days):** See the interpreted **[Harness Innovation & Evolution Timeline](docs/HARNESS_INNOVATION_TIMELINE.md)** (plain-language lessons, wins, and honest failures), the [DGX-to-Today Evolution Timeline](docs/DGX_EVOLUTION_TIMELINE.md), and the [Mac mini M4 Evolution Timeline](docs/MAC_EVOLUTION_TIMELINE.md) — embedded directly below under [Evolution Charts](#evolution-charts-2026-10-06--2026-12-28).

---

## `2026-12-29` Update / TL;DR

- **Host & Collector Optimization (`2026-12-29`, `W766`):** Replacing Proxmox `pct exec` and `pct push` subprocess polling into the LXC control container with direct atomic rootfs writes eliminated container-attach overhead entirely—cutting `pct` spawns to `0`, reducing collector CPU time by `17×–31×` (`~800 ms → ~48 ms` and `~1.63 s → ~52 ms`), and lowering peak collector RAM by `15×–16×` (`~135 MiB → ~8–9 MiB`). Switching Proxmox host CPU utilization from a clamped `load1/cores` ratio (which triggered false `100%` alarms) to real `/proc/stat` deltas revealed true host load sits at `~56–58%`.
- **Safe Disk Hygiene (`2026-12-28`, `W765`):** Scheduled storage cleanup freed `~273 GiB` across inference nodes with zero downtime and without disrupting active model pools—bringing GB10 node 2 down from `86%` to `64%` disk usage (`195.8 GiB` freed) and the M4 24GB node down from `85%` to `67%` (`77.2 GiB` freed).
- **Hybrid Fleet Integration (`2026-12-29`, `W763` / `W773`):** Adding dynamic CPU/RAM-aware slot MPPT, live quota telemetry, and deterministic family/tier `auto`-model routing brought an external desktop agent engine cleanly into the dispatch queue through the desktop agent bridge. Its first real planning card completed end-to-end in `30.89s` (`30.7k` input / `4.8k` output tokens).
- **SOTA Status Note (`2026-12-29`, `W778`):** Upstream checks confirmed no new `basalt` release past `v0.11.0`, so `--kv int8` stays pinned across the GB10 nodes, and Mac `Splash 1.9.3` remains the latest runtime. We are tracking `vLLM v0.36.0` (`CAKE` FMHA + `NVFP4+FP8 SWA KV`) as the next A/B evaluation candidate.

---

## Hardware Tracks & Active Champions (Verified `2026-12-29`; Active Since `2026-12-28`)

| Track | Hardware | Active Champion | Active Since | Multimodal (Images / PDF) | Pass Rate (Prod 60m–2h) | Throughput / Median Latency | RAM / Swap Headroom | Guide & Report |
|---|---|---|---|---|---|---|---|---|
| **Track A** | **2× DGX Spark / GX10 (`GB10`, 128 GB UMA each)** | **`Muse-Glimmer-1.5-30B-NVFP4.basalt`** (`DFlash-2` block-16, `--kv int8`, **`--reasoning-wrap-up bare`**, `48 GiB` / `48`-slot conv-cache): `DGX-1` on `basalt v0.11.0` (`14` slots); **`DGX-2` rolled back from `w675` `V-AI-35B` (`REVERT`) and running `w701+704` `basalt main` (`18fa5d9d34`) `30m` live A/B** | `2026-12-28` | **Native VLM** (`Muse-Glimmer` 1.8B ViT-G/14, `--vision dynamic`; **currently launched text-only** in coding pool) | **`97.7%` `change ok`** (`211/216` baseline) · **`476` `end=stop` / `0` prod `end=length`** (`bare` fix) · afternoon fleet `153/153` & `149/149` | Genuine per-stream `gen_tok_s` **`~2.4–7.1 tok/s`** (`avg_tok_s` caveat; `basalt main` early *n=1* `17.6K` cold prefill **`3,531 tok/s`** vs `2,483`) · plan `181–208s` · review `560–635s` | `DGX-1` `51–80 GiB` free, `DGX-2` `~52+ GiB` free, `oom=0` | [DGX Spark / GX10 Guide](dgx-spark-gx10/README.md) · [Shootout Report](dgx-spark-gx10/SOTA_ENGINE_SHOOTOUT_REPORT.md) |
| **Track B** | **Apple Mac Mini M4 (24 GB Unified Memory)** | **`Splash 1.9.3`** (`w690` live `19:42Z`) + `Inkling-2-Mini-GSQ-RCO-GGUF:Q2_K_XL` (`9.79 GB`) + `DFlash-2` (`0.99 GB`) + `mmproj-BF16` (`641.8 MB`) | `2026-12-28` | **Native VLM (active `w569 KEEP`)** (`/v1/models` `"vision": true`, `["text","image","pdf"]`, up to 50 imgs/req) | **`100%`** (`1.9.3` 1st hour **`6/6`**, monitoring; `16/16` eval, `10/10` no-resume `w585`) · `ka_vlm_bench` `5/5` schema (`mc=1.00`, `pts_mae=0.30`, `unsicher=1.00`) | `1.9.3` smoke **`79.6 tok/s` / `5.8 tok/cycle`** (`0.2s` TTFT); **1st hour `8.4 gen tok/s`, `5.0 cards/h`** (vs `1.9.2` `h24` `5.5` / `3.3`); `w543` plan **`204.8s`** (`r_med 79`) | **`22%` free RAM** w/ `--mmproj`, **`0%` SSD spill**, encrypted SSD cache (`w690`), swap `2369.9M → 1178.6M` (`−1191 MB`) | [Mac Mini M4 AI Quickstart](mac-mini-m4-24gb/AI_QUICKSTART.md) · [Mac Evolution Timeline](docs/MAC_EVOLUTION_TIMELINE.md) |

---

## Multimodal / Vision & OCR Capability Matrix (`2026-12-28`)

| Model | Target Hardware | Active Mode Here | Native Multimodal (Images / PDF via raster) | Vision Notes & Recommended Role |
|---|---|---|---|---|
| `Muse-Glimmer-1.5-30B-NVFP4` | `DGX Spark` (`128 GB`) | Text (`basalt v0.11.0`) | **Yes** (1.8B ViT-G/14, `--vision dynamic`) | Strong on UI screenshots (~80 MMMU-Pro); not OCR-specialized |
| `Inkling-2-Mini GSQ-RCO Q2_K_XL` | `Mac Mini M4` (`24 GB`) | **Multimodal (`--mmproj BF16`)** | **Yes** (`mmproj-Inkling-2-Mini-BF16.gguf` `641.8 MB` via `Splash 1.9.2 --mmproj`) | `w569`/`w579`/`w597` **`KEEP` for exam grading** (`["text","image","pdf"]`, `22%` free RAM, text `24.3–34.6 tok/s`); `ka_vlm_bench` `schema_valid=5/5 (1.00)`, `mc=1.00`, `points_mae=0.30`, `unsicher=1.00` (`02` `pts_mae=0.00`, `04` `pts_mae=1.00`) — preserves original student misspellings that OCR models silently normalize |
| `Qwen4-35B-A3B` (`NVFP4` / `UD-IQ1_M`) | `DGX` (`46.9 GB`) / `M4` | Replaced | **Yes** (needs `mmproj` in GGUF) | GlotOCR Latin `93.8%`, MMMU-Pro `~76%` |
| `LeanQwen-35B-A3B-NVFP4` | `DGX Spark` (`128 GB`) | Replaced | **Yes** (retains vision tower) | Tuned strictly for text coding agents |
| `Mistral-5-Nano` (`MXFP4`, `~63 GB`) | `DGX Spark` (`128 GB`) | Previous Champ | **Yes** (multimodal) | `23/23`, `1,353 Tasks/h` (`C=8`), `39.5 W` med |
| **`datalab-to/chandra-ocr-2`** (`~4B`, `jwindle47/chandra-ocr-2-8bit-mlx` `4.80 GiB`) | `M4` (`6.77 GiB` peak RAM, `21.3 tok/s`) / `DGX` | **Tested `w597` — DO NOT replace `Inkling-2-Mini`** | **Yes** (Dedicated OCR / layout / forms) | Precise spatial diagram captioning (`9V +/-`, open switch, `R1`/`R2`/`L`, arrows) and clean raw text syntax (`0.022` CER after stripping HTML/loop), **but silently autocorrects 5 of 6 real student spelling errors** and hits a `mlx_vlm` `<|im_end|>` stop-token loop (`106s/image` until `max_tokens=2048`) |
| **`zai-org/GLM-OCR`** (`0.9B`, `~2.5 GB`) | `M4` / `DGX` sidecar | **OCR Candidate** | **Yes** (Lightweight OCR) | `94.62` OmniDocBench v1.5, `94.0` OCRBench (weaker on heavy cursive) |
| **`Qwen/Qwen3.5-9B`** (`~6–7 GB` Q4) | `Mac Mini M4` (`24 GB`) | **VLM Candidate** | **Yes** (Early-fusion VLM) | `87.7` OmniDocBench v1.5, `85.7+` MathVista |
| **`Qwen/Qwen3.5-122B-A10B-NVFP4`** (`~75 GB`) | `DGX Spark` (`128 GB`) | **VLM Candidate** | **Yes** (Early-fusion VLM) | `90%+` OmniDocBench v1.5, `~90%` MathVista — leaves `~46 GiB` for KV + OCR sidecar |
| **`google/gemma-4-31B`** (`~20 GB` Q4 / `~61 GB` BF16) | `DGX Spark` (`128 GB`) | **VLM Candidate** | **Yes** (STEM & handwriting VLM) | `89.2%` AIME26, `85.6%` MATH-Vision, strong Latin handwriting |

> **Exam-Grading Lesson (`w597`, `2026-12-28` — `KEEP Inkling-2-Mini --mmproj`, DO NOT replace with `Chandra-OCR-2`):** Testing `jwindle47/chandra-ocr-2-8bit-mlx` (`4.80 GiB`, `6.77 GiB` peak RAM, `21.3 tok/s`) on German handwriting and circuit-sketch fixtures during a clean Splash pause/restore window (`10s` restore, `0 MiB` swap delta) showed why raw OCR benchmarks do not equal grading accuracy. Although Chandra parses German handwriting syntax cleanly (`0.022` raw text CER after stripping HTML/loop) and captions circuit layouts with high spatial precision (`9V +/-`, open switch, `R1`/`R2`/`L`, arrows), it **silently autocorrects 5 of 6 real student spelling errors** (`Gleichstrohm → Gleichstrom`, `imer → immer`, `änderrt → ändert`, `solte → sollte`, `nasen → nassen`) and gets stuck in a `mlx_vlm` `<|im_end|>` stop-token loop (`106s/image` until `max_tokens=2048`). Because spelling-error grading depends on seeing what the student actually wrote, `Inkling-2-Mini --mmproj` stays the active champion (`0.00` points MAE while keeping student errors intact), and larger multimodal VLMs (`Qwen3.5-122B-A10B` / `Gemma-4-31B`) remain the preferred path when both original page images and verbatim faithfulness are required.

---

## Measured Improvement Timeline (Dated, `2026-12-27 → 2026-12-28`)

| Active Since (UTC) | ID | Node | Change | Verdict | Measured Delta |
|---|---|---|---|---|---|
| `2026-12-28 01:37` | `w514` | `DGX-2` | `LeanQwen-35B` → `Muse-Glimmer-1.5` (`basalt v0.11.0`) | **`KEEP`** | `44/44 OK`, **`+32.5%` ok/h**, plan **`3.02×`** faster |
| `2026-12-28 02:46` | `w516` | `DGX-2` | Conv-cache `16 → 48 GiB` | **`KEEP`** | `57/57 OK`, median `419.0 → 385.7s` (`−7.9%`) |
| `2026-12-28 03:38` | `w521` | `DGX-1` | `SGLang` → `basalt v0.11.0` (`idle=600, ckpt=12800, evict=value`) | **`KEEP`** | **`61.2 → 92.6 ok/h` (`+51.3%`)**, **`+60 GiB` RAM free** |
| `2026-12-28 04:37` | `w526` | `DGX-2` | Aligned `basalt v0.11.0` flags with `w521` | **`KEEP`** | `34/34 OK`, `74.2 GiB` free, `oom=0` |
| `2026-12-28 05:08` | `w533` | `Mac mini` | `Inkling-2-Mini UD-Q3_K_XL` (`13.63 GB`) | **`REVERT`** | `43%` SSD spill → **`2.2 tok/s`** (`0/1 OK`) |
| `2026-12-28 06:38` | `w539` | `DGX-1` | `max_inflight 16 → 14` | **`KEEP`** | **`79.2% → 100% OK`**, **`+76.9%` ok/h**, review **`3.73×`** faster |
| `2026-12-28 06:47` | `w543` | `Fleet` | Live per-mode `reasoning_effort` + `Pass-Stop Nudge` (`arXiv:2611.22901`) | **`KEEP`** | Plan **`−39%` to `−53%`**, review **`−26%` to `−46%`**, Mac `r_med` **`894 → 79`** |
| `2026-12-28 07:38` | `w537` | `Mac mini` | `Qwen4-IQ1_M` → `Inkling-2-Mini GSQ-RCO Q2_K_XL` (`100%` RAM) | **`KEEP`** | `16/16 OK`, DFlash-2 acc **`33.2% → 61.5%`**, **`0 MB` swap Δ** |
| `2026-12-28 08:40` | `w556` / `w565` | `DGX-2` & `DGX-1` | `--conversation-cache-slots 4 → 48` + `--conversation-cache-min-tokens 4096` | **`KEEP`** | Eliminated `528`/`769` evictions (`0`/`23` steady-state), active RAM cache `29.5 GiB`, `96.9%` hit rate, TTFT `11.09 → 2.2s` (`−80%`) |
| `2026-12-28 10:23` | `w569` + `w579` | `Mac mini` | Enable `--mmproj` (`mmproj-Inkling-2-Mini-BF16.gguf`, `641.8 MB`) + `3000`-tok VLM bench | **`KEEP`** | `/v1/models` `["text","image","pdf"]`, `free_pct=22%`, swap `−1191 MB`, text `24.3–34.6 tok/s`; `ka_vlm_bench` (`02/04 @ 3000` in `w579` + `01/03/05 @ 1500`): `schema_valid=5/5 (1.00)`, `mc=1.00`, `pts_mae=0.30` (was `1.50`), `unsicher=1.00` (was `0.60`), `err_f1=0.6154` (was `0.4211`), `y_mae=160.45` (was `320.09`), `wall_s=504.2s` (OCR caveat `cer=1.64, wer=1.65`) |
| `2026-12-28` | `w597` | `Mac mini` | `jwindle47/chandra-ocr-2-8bit-mlx` (`4.80 GiB`) vs `Inkling-2-Mini --mmproj` (`02_german_handwriting` & `04_sketch_circuit`) | **`KEEP Inkling`** | `6.77 GiB` peak RAM, `21.3 tok/s`, clean `10s` Splash restore (`0 MiB` swap delta); Chandra achieves `0.022` raw text CER & precise spatial diagram captions (`9V +/-`, open switch, `R1`/`R2`/`L`, arrows), **but** silently autocorrects 5/6 student spelling errors (`Gleichstrohm→Gleichstrom`, `imer→immer`, `änderrt→ändert`, `solte→sollte`, `nasen→nassen`) and hits a `mlx_vlm` `<|im_end|>` loop (`106s/image`) — `Inkling-2-Mini --mmproj` preserves errors and holds `0.00` points MAE |
| `2026-12-28` | `w571` / `w560` / `w582` | `Fleet` | Quality & reliability audit + harness upgrades (`#2355`, `#2357`, `#2363`, `#2368`) | **`AUDITED`** | Caught `8.9%` 24h `change` first-pass rate (`0%` UI/UX w/o test tooling), `3/3` Mac resumed-session stalls vs `9/10` fresh OK, and `grant_paths` `retry_cap_24h` bounce — see [Harness Innovation Timeline](docs/HARNESS_INNOVATION_TIMELINE.md) |
| `2026-12-28 (PM)` | `w585` | `Mac mini` | Disable conversation resume on Splash (`no-resume`) | **`KEEP`** | Eliminated zero-output stalls (`10/10` fresh runs OK, `0` stalls) |
| `2026-12-28 (PM)` | `w594` + `w598` | `Fleet` | Send `reasoning_effort="none"` across local backends + tune `deputy-ceo` failover wall-cap (`12 s` sidecar / `55 s` total) | **`KEEP`** | `deputy-ceo` timeouts `−73%` (`67 → 18` over 13 cycles), `0` endpoint outages; back-to-back `100.0%` fleet windows (`153/153`, then `149/149`, `>96%` overall 60m OK, `0` timeouts, backlog down `>1/3`) |
| `2026-12-28 (PM)` | `w577` + `w595` + `w600` | `Harness` | Recursive `**` glob sandbox extraction fix + opt-in `allowed_paths` preflight + compact `RETRACE` verifier prompt | **`KEEP`** | Stopped `already exists in index` drift discards; `40/40` engine-OK `change` runs, verifier swing to `13` accept / `3` rework / `6` escalate (24h first-pass vs rework audit pending) |
| `2026-12-28 (PM)` | `w613` | `DGX-2 (GB10)` | Live `vLLM` benchmark of `Nemotron-Labs-Cascade-3-30B-A3B-NVFP4-ModelOpt` (`18.02 GiB`) vs active `basalt` | **`TESTED` (`basalt` restored)** | `60.5 tok/s` (`C=1`) → **`354.1 tok/s`** (`C=16`, `16/16 OK`, `0` preemptions) at **`32.4 W` / `58 °C`** (vs `basalt` `71 W` / `75 °C`), `2.84×` prefix cache (`77.3%`), `3/3` valid JSON tools; `basalt` restored pending capped-KV (`~30–40 GiB`) long-context A/B |
| `2026-12-28 (PM)` | `w621` | `DGX-2 (GB10)` | Extended `vLLM` sweep of `Nemotron-Labs-Cascade-3-30B-A3B-NVFP4` (`--kv-cache-memory-bytes 42949672960`, `40 GiB` KV-cap): `C=16..40` + `16K`/`32K` | **`TESTED` (superseded by `w626 REVERT`)** | `9.86M` KV-tokens (`75.2×` @ `131K`), **`46.6–48.2 GiB` RAM free**; `359.4 tok/s` (`C=16`) → **`572.7 tok/s`** (`C=40`, `38.4 W` / `60 °C`, KV `6.05%`), `16K`/`32K` warm `0.49s`/`0.48s` (`3.60×`/`5.66×`), `74.3%` prefix cache, `3/3` tools, `0` errors / `0` preemptions; led into `w626` live trial |
| `2026-12-28 (PM)` | `w626` | `DGX-2 (GB10)` | 10-min live agentic harness trial of `Cascade-3` (`vLLM`, `40 GiB` KV-cap) | **`REVERT` (`basalt` restored)** | **`0/12` OK** despite rock-solid hardware (`46.6+ GiB` free RAM, `79.4 W`, `67 °C`, `0` preemptions, `72.4%` prefix-cache hit): `4/12` `ContextOverflowError` (`131K` vs `262K`), `3/12` empty answers (forced `<think>` + ignored `reasoning_effort` + `reasoning_tokens: 0` bug + no wrap-up), `5/12` runaway outputs (`2` policy, `1` stall, `1` timeout, `1` `length`); also **`PR #2402`** (`v1/v2` adapter) merged for `v2.6.7` canary |
| `2026-12-28 (PM)` | `w628`/`w634`/`w637`/`w646` | `Harness + Remotes` | OpenCode `v1/v2` adapter (`v2.6.7`) + controlled datacenter vs. residential IP A/B + pool cleanup | **`KEEP`** | Datacenter `v2.6.7` hit `0/3` (`429`), whereas residential `v2.6.7` unlocked **`3/8` working free models** (`2.55–4.65 s`) and executed real multi-tool sessions (`13` msgs, `26` tool calls, `0` `429`s) once legacy `1.19.x`/datacenter runners left the shared `opencode/` breaker pool |
| `2026-12-28 (PM)` | `62/62` PRs | `Harness` | Systemic quality & guardrails (`state_since` cache fix, HOL open-PR exempt, contract preflight, `flock`+`nice=5`, `w607`, `deputy-ceo` churn, UI parity) | **`MERGED` (`0` reverts)** | Eliminated post-accept `merge_ready` bounces, guaranteed-red protected-contract PRs, CI starvation (`59 s` runs), `231×/6h` `deputy-ceo` Stage-1 churn, and stale UI counts (`owner_approval_count` `3 → 1`, live `Free ×0` + `1h` stats) |
| `2026-12-28 (PM)` | `w663` | `Fleet` (Research) | Honest `Cascade-3` benchmark synthesis (`r/LocalLLaMA` 144 real-repo bug runs, HF `#10`/`#12`/`#20`, `w626` root causes, `ahostbr`/`Emerald` forks) | **`SYNTHESIZED`** | Real-repo bug pass **`1%`** vs `Muse Glimmer 1.5` **`77%`** (`Qwen4` `36%`) due to `51k–65k+` overthinking & read loops; isolated `w626` config + Mamba-2 `time_step_min` clamp (`#3851`) + `ahostbr`/`Emerald` forks |
| `2026-12-28 18:10` | `w667` | `DGX-2 (GB10)` | Live 10m A/B of `GoofyFarmer/V-AI-35B-A3B-Basalt-NVFP4` (`31.902 GiB`, `basalt v0.11.0`, `DFlash-2` `spec=8`, `--kv int8`, `--ple-io direct`) | **`KEEP_30M_TRIAL`** *(later **`REVERT`** in `w675`)* | `206.3 tok/s` mean (`245–271` 5m), `10/10` (`9` `plan`, `1` `review`), `119/119` `end=stop`, `52.5 cards/h`, `71.6 GiB` free; `change` rate unverified in 11m slice |
| `2026-12-28 18:52` | **`w675`** | **`DGX-2 (GB10)`** | Extended 43m eval (`18:09Z–18:52Z`) of `V-AI-35B-A3B-Basalt-NVFP4` & graceful rollback (`0` kills) | **`REVERT`** (`Muse-Glimmer-1.5` restored) | `plan/propose/review` finished **`31/31` (`100%`)**, **but `change` fell to `2/5` (`40%`)** with `3` `slow_run` thinking loops; rolled back to `Muse-Glimmer-1.5-30B-NVFP4.basalt` (**`97.7%` `change ok`, `211/216`**) |
| `2026-12-28` | **`w681`** | `DGX` (Research) | `Qwen3.8-27B` vs `Qwen4-35B-A3B` vs `Muse-Glimmer-1.5-30B` benchmark synthesis | **`SKIPPED` (`Qwen3.8-27B`)** | Skipped dense `27B` on DGX Spark (bandwidth wall + overthinking): Terminal-Bench v4.1 `5.6` vs `Qwen4` `21.2` vs **`Muse-Glimmer-1.5` `34.9`**; DeepSWE v1.1 `49.1` vs `63.0` vs **`74.1`** |
| `2026-12-28` | **`w681–w702`** | **`DGX-1 & DGX-2`** | `--reasoning-wrap-up model → bare` on `basalt v0.11.0` (`jesdga95/basalt#2189` / `serve/models/museglimmer.py`) | **`KEEP`** (promoted to both) | Eliminated `13` reasoning prompt echoes: **`476` `end=stop`**, **`0` prod `end=length`**, `461` assistant msgs / `681` tool calls, `0` JSON errors, `0` `to=self` loops across **`4/4` live `2048`-token cutoffs**; audited `avg_tok_s` caveat (`~2.4–7.1 tok/s` genuine per-stream `gen_tok_s`) |
| `2026-12-28 19:42` | **`w690`** | **`Mac mini M4`** | Upgrade **`Splash 1.9.2 → 1.9.3`** (`0`-kill drain `800/800` in `80.5s`, `56s` warmup) | **`LIVE` (`MONITORING`)** | ANE calibration fix + `>500`-tool-call prep `<0.1s` + encrypted SSD cache; smoke **`79.6 tok/s` / `5.8 tok/cycle`** (`TTFT 0.2s`); **1st live hour `6/6` (`100%`)**, **`8.4 gen tok/s`**, **`5.0 cards/h`** vs `1.9.2` `h24` `5.5` / `3.3` *(early window)* |
| `2026-12-28 20:40` | **`w701 + w704`** | **`DGX-2 (GB10)`** | Build (`3m 38s`, `[668/668]`) & start `30m` live A/B of **`basalt main` (`18fa5d9d34`, post-`v0.11.0`)** with `--kv int8` | **`30M_AB_RUNNING`** | Keeps `--kv int8` (avoiding `#4722` `--kv nvfp4` drop `9.3 → 5.0`); adds CUDA-graphed `DFlash-2`, `+4.3–4.5%` 128K prefill (`0-ULP`), Muse-Glimmer & slot/GBNF/UTF-16 fixes; **early *n=1* `17.6K` cold prefill `3,531 tok/s`** (`dl=6.85`, `40.4 tok/s` decode) vs `v0.11.0` `2,483 tok/s` (`+42%` hint) |

### Afternoon Fleet Stability & Change-Quality Breakthroughs (`2026-12-28`)

Across two consecutive 60-minute windows in the afternoon, all three local engines ran completely error-free (`153/153` and then `149/149` across both GB10 hosts and the M4 Mac mini), pushing the overall 60-minute engine OK rate above `96%` with zero timeouts and cutting the open backlog by more than a third since morning. Turning off conversation resume on the M4 Splash engine (`w585`, `KEEP`) eliminated the earlier zero-output stalls (`10/10` fresh runs OK, `0` stalls), while passing `reasoning_effort="none"` across local backends and tuning the `deputy-ceo` failover wall-cap (`12 s` sidecar / `55 s` total in `w594` + `w598`) reduced `deputy-ceo` timeouts by `73%` (`67 → 18` over identical 13-cycle windows) with zero total endpoint outages. On the code-change side (`w577` `KEEP` + `w595` + `w600`), fixing recursive `**` glob matching in sandbox extraction stopped `already exists in index` drift discards, and compact opt-in preflight/`RETRACE` verifier prompts coincided with `40/40` engine-OK `change` runs and `13` accepts vs `3` rework / `6` escalate alongside live opt-in `allowed_paths` preflight enforcement (with a full 24h audit still required to separate pure first-pass from rework accepts).

### `Nemotron-Labs-Cascade-3-30B-A3B-NVFP4` (`vLLM`) GB10 Live Benchmark (`w613`, `2026-12-28`)

In `w613` (`2026-12-28`), `vroomfondel/Nemotron-Labs-Cascade-3-30B-A3B-NVFP4-ModelOpt` (`18.02 GiB`, 21 files) booted in `157.4 s` (including FlashInfer `fp4_gemm` JIT) on `vLLM` with `triton_attn`, `auto` BF16-KV, `--mamba-cache-mode align`, `--gpu-memory-utilization 0.72`, `nano_v3_reasoning_parser.py`, and `qwen3_coder` tool parsing after primary `fp8`+`FLASH_ATTN` failed startup on SM121. On short synthetic coding prompts (`max_tokens=256`), it scaled from `60.5 tok/s` (`C=1`, TTFT `69.6 ms`, consuming all 256 tokens inside `<think>`) to `354.1 tok/s` aggregate at `C=16` (`16/16 OK`, `0` preemptions) while drawing only `32.4 W` at `58 °C` (less than half of live `basalt`'s `71 W` / `75 °C`), delivering a `2.84×` prefix-cache speedup (`535 → 189 ms`, `77.3%` cached tokens) and `3/3` valid JSON `tool_calls` with clean `reasoning_content`. Because short synthetic prompts (`~50–5.5K` tok) are not 1:1 comparable with live `basalt` (`16K–86K` tok, `262K` context, `48` conversation-cache slots, `178.5 tok/s` aggregate, `~52 GiB` free RAM vs. `27.2 GiB` free with `62.5 GiB` reserved KV / `15.4M` token capacity), we restored `basalt` cleanly and next will run a real long-context + task-quality A/B with capped `--kv-cache-memory` (`~30–40 GiB`) before replacing `basalt`.

| Run / Baseline (`w613`, `2026-12-28`) | Throughput (Agg / Slot) | TTFT | Thermals / Memory | Notes |
|---|---|---|---|---|
| **`Cascade-3` `C=1` (`max_tokens=256`)** | `60.5 tok/s` | `69.6 ms` | — | Used all `256` tokens inside `<think>` |
| **`Cascade-3` `C=4`** | `166.7 tok/s` (`42.6 / slot`) | `p50 176 ms` | — | `4/4 OK`, `0` errors |
| **`Cascade-3` `C=12`** | `313.0 tok/s` (`26.5 / slot`) | `p50 206 ms` | — | `12/12 OK`, `0` errors |
| **`Cascade-3` `C=16`** | **`354.1 tok/s`** (`22.6 / slot`) | `p50 241 ms` / `p90 310 ms` | **`32.4 W` / `58 °C`**, `27.2 GiB` free (`62.5 GiB` KV = `15.4M` tok) | `16/16 OK`, `0` preemptions |
| **Prefix Cache (`~5.46K` tok) & Tools** | `2.84×` warm speedup | `535 → 189 ms` | `77.3%` cached tokens (Prometheus) | **`3/3` valid JSON `tool_calls`**, clean `reasoning_content` |
| **Live `basalt` Baseline (Restored)** | `178.5 tok/s` agg (`16K–86K` tok) | — | `71 W` / `75 °C`, **`~52 GiB` free RAM** | **`262K` ctx, `48` conv slots**; pending capped-KV (`~30–40 GiB`) A/B |

### `Nemotron-Labs-Cascade-3-30B-A3B-NVFP4` (`vLLM`) Extended GB10 Sweep (`w621`, `2026-12-28`)

Capping `vLLM`'s KV pool at `40 GiB` (`--kv-cache-memory-bytes 42949672960`) retained `9.86M` KV-token capacity (`75.2×` @ `131K`) while holding **`46.6–48.2 GiB` RAM free** across the entire extended sweep (`0` errors, `0` preemptions throughout). Under `max_tokens=256` coding prompts, throughput scaled cleanly from `359.4 tok/s` (`C=16`) to **`572.7 tok/s`** at **`C=40`** (`14.6/slot`, TTFT `0.40/0.51s`, **`38.4 W`**, **`60 °C`**, KV `6.05%`), while `16K`/`32K` long-context prompts hit `0.49s` (`3.60×` vs `1.76s` cold) and `0.48s` (`5.66×` vs `2.72s` cold) warm TTFT alongside `124.9–125.7 tok/s` at `C=4`. Prometheus recorded a `74.3%` prefix-cache hit rate (`223,872 / 301,239` tokens) and `3/3` valid JSON tool calls with `0` leaks, setting up the `w626` live agentic harness trial below (which subsequently reverted to `basalt`).

| Run / Profile (`w621`, `2026-12-28`) | Throughput (Agg / Slot) | TTFT (Cold / p50 / p90) | Power / Temp / KV | Free RAM & Status |
|---|---|---|---|---|
| **KV-Cap (`40 GiB`)** | — | — | `9.86M` KV-tok (`75.2×` @ `131K`) | **`46.6–48.2 GiB` free** throughout sweep |
| **`C=16` (`max_tokens=256`)** | `359.4 tok/s` (`23.3 / slot`) | `0.45s` (`p50`) | `32.6 W` / `58 °C` / KV `2.4%` | `0` errors, `0` preemptions |
| **`C=20`** | `402.1 tok/s` (`20.9 / slot`) | `0.51s` (`p50`) | `33.3 W` / `59 °C` / KV `3.0%` | `0` errors, `0` preemptions |
| **`C=24`** | `439.0 tok/s` (`18.7 / slot`) | `0.36s` (`p50`) | `35.1 W` / `59 °C` / KV `3.6%` | `0` errors, `0` preemptions |
| **`C=32`** | `509.0 tok/s` (`16.2 / slot`) | `0.38s` (`p50`) | `36.5 W` / `59 °C` / KV `4.8%` | `0` errors, `0` preemptions |
| **`C=40`** | **`572.7 tok/s`** (`14.6 / slot`) | `0.40s` / `0.51s` | **`38.4 W` / `60 °C` / KV `6.05%`** | `0` errors, `0` preemptions |
| **`16K` (`C=1` / `C=4`)** | `59.8` decode / **`124.9 tok/s`** (`37.2 / slot`) | `1.76s → 0.49s` (**`3.60×`**) | `64.2 W` (`C=4`) | `0` errors, `0` preemptions |
| **`32K` (`C=1` / `C=4`)** | `58.9` decode / **`125.7 tok/s`** (`37.9 / slot`) | `2.72s → 0.48s` (**`5.66×`**) | `74.2 W` (`C=4`) | `0` errors, `0` preemptions |
| **Prefix Cache & Tools** | `74.3%` hit (`223,872 / 301,239` tok) | — | — | **`3/3` valid JSON tools**, `0` leaks; followed by **`w626` (`REVERT`)** |

### `Cascade-3` Live 10-Min Harness Trial (`w626` — `REVERT`, `2026-12-28`) & OpenCode `v1/v2` Adapter (`PR #2402`)

Following the [`w613`](#nemotron-labs-cascade-3-30b-a3b-nvfp4-vllm-gb10-live-benchmark-w613-2026-12-28) baseline and [`w621`](#nemotron-labs-cascade-3-30b-a3b-nvfp4-vllm-extended-gb10-sweep-w621-2026-12-28) synthetic sweep (where `C=40` reached `572.7 tok/s`), `w626` put `Cascade-3` on `DGX-2` into a real 10-minute live agentic harness trial and cleanly **reverted** back to `basalt v0.11.0` after **`0/12` runs succeeded**. While hardware stability on the GB10 was rock-solid throughout—holding **`46.6+ GiB` free RAM**, **`79.4 W`**, **`67 °C`**, **`0` preemptions**, and a **`72.4%` prefix-cache hit rate**—live multi-turn agent sessions exposed three blocking runtime mismatches: a `max-model-len` gap (`131K` configured vs `262K` announced, causing `4/12` `ContextOverflowError` failures), missing thinking-budget wrap-up combined with `chat_template.jinja` forcing `<think>` while ignoring `reasoning_effort` and reporting a `reasoning_tokens: 0` telemetry bug (`3/12` empty answers), and runaway generations (`2` policy violations, `1` stall, `1` timeout, `1` `length`). The clear lesson is that synthetic `tok/s` sweeps never replace real agentic harness trials; `Cascade-3` remains promising once `max-model-len 262144` and thinking-budget wrap-up (or native `basalt` support) are in place, while on the remote-runner side **`PR #2402`** (OpenCode `v1/v2` HTTP adapter from `w624`) merged cleanly for the `v2.6.7` canary.

### Late-Afternoon Breakthrough: OpenCode `v2.6.7` Residential Unlock, `62/62` PRs & SOTA #42 (`2026-12-28`)

- **OpenCode `v1/v2` Adapter & Datacenter vs. Residential IP Test (`w628`/`w634`/`w637`/`w646`):** Our clean `v1/v2` HTTP adapter worked end-to-end against OpenCode `v2.6.7`, and a controlled A/B test proved that client version alone was not the blocker: the datacenter IP still hit `0/3` (`429 FreeUsageLimitError` even on `v2.6.7`), whereas a residential IP running `v2.6.7` immediately unlocked **`3/8` working free models** (`flint-v1.1-free`, `iceman-free`, and `nemotron-3.5-lightning-free` with `2.55–4.65 s` replies). Once legacy `1.19.x` and datacenter runners were removed from the shared `opencode/` route breaker pool, the `v2.6.7` residential runner immediately executed real multi-tool harness sessions (`13` messages, `26` tool calls) with zero `429`s.
- **Systemic Harness Quality Wins (`62/62` PRs merged, `0` reverts):** Across `62` cleanly merged PRs with zero reverts, we fixed a silent mutated-cache bug in card persistence that suppressed `state_since` updates and caused premature `merge_ready` bounces right after verifier accept, while exempting active open PRs from the head-of-line guard. A grounded design-contract preflight in the PR bridge now prevents opening guaranteed-red protected-contract PRs, and CI guards run under POSIX `flock` with `nice=5`, single-thread environment caps, and parent→child lock propagation so full checks finish in `59 s` without starving co-located router or loop workloads. Additional fixes resolved `w607` release-snapshot repo lookups, eliminated `deputy-ceo` Stage-1 precondition churn (`231×/6h`), and aligned live dashboard parity (`owner_approval_count` `3 → 1` live plus clickable `Free ×0` with `1h` stats).
- **SOTA Discovery #42 (Next Candidate):** Because `Cascade-3` already proved `572.7 tok/s` hardware throughput on Blackwell GB10 before failing `0/12` on unbudgeted thinking in our older `vLLM` build, the clearest next retry path is upgrading to `vLLM >= 0.25.1` with native `thinking_token_budget` (or `SGLang --enable-strict-thinking`) so reasoning pauses and wraps up cleanly inside context limits. In parallel, `JevCoder` (`arXiv:2610.19596`) introduces a calibrated decision-model routing path that achieved `21.6–50.6%` token reduction in literature, making it a strong candidate to pair with our local effort and pass-stop controls.

### Wave 663 (`2026-12-28`): Honest `Cascade-3` Benchmark Synthesis (`1%` Real-Repo vs. `Muse Glimmer 1.5` `77%`, `ahostbr` / `Emerald` Forks)

Synthesizing independent community evaluations alongside our `w626` logs showed that while `Cascade-3`'s hybrid Mamba-2 + MoE architecture delivers standout raw speed and tiny KV footprint (`~1.5 GiB` at `256K`), it suffers from a severe post-training overthinking and read-looping defect in open multi-file coding (`1%` across `144` real-repo bug runs vs. **`77%` for `Muse Glimmer 1.5`** and `36%` for `Qwen4-35B-A3B`). That dual finding matters because even after fixing our `w626` configuration mistakes (`131K` vs `262K` context cap, unbudgeted `<think>` leaving empty `final_content`, prose-calibrated NVFP4, and missing `FLASH_ATTN` / `VLLM_USE_DEEP_GEMM=0`) and upstream `NemotronH` bugs (BOS/EOS mismatches plus `time_step_min` clamping past `12K` context), `Cascade-3` is not a replacement for `Muse-Glimmer-1.5` or `V-AI-35B-A3B` on autonomous coding cards. Upstream `basalt` rejected `NemotronH` (`PR #2338` and `Issue #3851` closed), leaving community forks **`ahostbr/basalt` (`t1488-nemotronh`)** and **`BenGoldfeder17/Emerald` (`v1.3.0`)**—or strictly budgeted `enable_thinking=false` / `SGLang --enable-strict-thinking` / `llama.cpp --reasoning-budget-message` configs—only for bounded tasks like SQL, security audits, or context compaction.

### Wave 667 → Wave 675 (`2026-12-28`): `V-AI-35B-A3B-Basalt-NVFP4` Live A/B (`18:09Z–18:52Z`) & Final `REVERT`

In an initial `11.43`-minute slice (`w667`, `18:09:57Z → 18:21:22Z`), `GoofyFarmer/V-AI-35B-A3B-Basalt-NVFP4` (`31.902 GiB`) on `basalt v0.11.0` looked promising on `plan` (`9`) and `review` (`1`), nearly doubling decode speed to `206.3 tok/s` mean (`245–271 tok/s` 5-min) with `10/10` (`100%`) and `71.6 GiB` free RAM. Once the full `43`-minute trial (`w675`, `18:09Z–18:52Z`) reached real multi-file coding edits, however, **`change` dropped to `2/5` (`40%`) with `3` runaway thinking loops (`slow_run`)**, even though `plan`/`propose`/`review` stayed `31/31` (`100%`). We drained the node gracefully (`0` forced kills) and rolled `DGX-2` back to the proven **`Muse-Glimmer-1.5-30B-NVFP4.basalt`** baseline (`97.7%` `change ok`, `211/216`)—noting honestly that a legacy `--alias` had previously labeled that baseline as `qwen4-35b-a3b-nvfp4-basalt` in telemetry.

| Metric (`w667` → `w675`, `2026-12-28`) | `Muse-Glimmer-1.5` Baseline (`Restored`) | `V-AI-35B-A3B` (`11.43m` Slice) | `V-AI-35B-A3B` (`43m` Full `w675` Trial) |
|---|---|---|---|
| **`plan` / `propose` / `review`** | High sustained pass | `10/10` (`100%`: `9` `plan`, `1` `review`) | **`31/31` (`100%`)** |
| **`change` Card Reliability** | **`211/216` (`97.7%` ok)** | `0` completed yet | **`2/5` (`40%`) — `3` `slow_run` thinking loops** |
| **Telemetry / Decode Snapshot** | `121–136 tok/s`, `~52.3 GiB` free *(note stale `qwen4` alias)* | `206.3 tok/s` mean (`245–271` 5m), `119/119` `end=stop`, `71.6 GiB` free | Drained gracefully (`0` kills) at `18:52Z` |
| **Final Verdict** | **Active Production Baseline** | `KEEP_30M_TRIAL` | **`REVERT` (`Muse-Glimmer-1.5` restored)** |

### Wave 681 (`2026-12-28`): Why We Skipped `Qwen3.8-27B` on DGX Spark

Before spending GPU hours on `Qwen3.8-27B`, a cross-check of agentic coding benchmarks (`Wave 681`) showed that a dense `27B` model hits both a unified-memory bandwidth wall on GB10 and severe overthinking on multi-step tool tasks. On **Terminal-Bench v4.1**, `Qwen3.8-27B` scored **`5.6`** versus **`21.2`** for `Qwen4-35B-A3B` and **`34.9`** for **`Muse-Glimmer-1.5-30B`**, while **DeepSWE v1.1** showed the same gap (**`49.1`** vs **`63.0`** vs **`74.1`**). Skipping `Qwen3.8-27B` kept both DGX Spark units focused on MoE and hybrid architectures that preserve real coding pass rates instead of chasing lower-tier dense baselines.

| Model (`Wave 681`, `2026-12-28`) | Architecture Fit on GB10 | Terminal-Bench v4.1 | DeepSWE v1.1 | Decision |
|---|---|---:|---:|---|
| **`Qwen3.8-27B`** | Dense `27B` (bandwidth wall + overthinking) | `5.6` | `49.1` | **`SKIPPED`** |
| **`Qwen4-35B-A3B`** | Sparse MoE (`3B` active) | `21.2` | `63.0` | Superseded baseline |
| **`Muse-Glimmer-1.5-30B`** | Sparse / hybrid (`NVFP4.basalt`) | **`34.9`** | **`74.1`** | **Active DGX Spark Champion** |

### Waves 681–683, 692, 697, 702 (`2026-12-28`): Proven `--reasoning-wrap-up model → bare` Fix & Honest `gen_tok_s` Caveat

Tracing reasoning cutoffs back to `jesdga95/basalt#2189` (`serve/models/museglimmer.py`) revealed that `--reasoning-wrap-up model` injects *"I have thought about this long enough; time to give my answer."* when a thinking budget expires—causing **`13` prompt echoes inside `reasoning`** on the control DGX over `~70 min`. In a controlled 1-variable test on `DGX-2`, switching to **`--reasoning-wrap-up bare`** eliminated the echo completely while keeping tool-calling rock-solid: across **`476` `end=stop` completions**, **`0` production `end=length`**, **`461` assistant messages / `681` tool calls**, **`0` JSON errors**, **`0` `to=self` loops**, and **`0` echoes across `4/4` live `2048`-token cutoffs**—so we promoted `bare` cleanly across **both DGX Spark units (`0` kills)**. Alongside this fix, an honest metric-hygiene audit established that `model_benchmarks` `avg_tok_s` includes KV-cache prompt reads; genuine per-stream generation speed (`gen_tok_s`) is **`~2.4–7.1 tok/s` per stream** depending on task mode mix, which should be cited separately from aggregate or cache-inflated numbers.

### Wave 701 + 704 (`2026-12-28 20:40Z`): `basalt main` (`18fa5d9d34`) Live A/B Sidecar Started

At `20:40Z`, we built a clean `basalt main` (`18fa5d9d34`, post-`v0.11.0`) sidecar in `3m 38s` (`[668/668]`) and started a `30m` live A/B test on `DGX-2` while explicitly keeping **`--kv int8`** because upstream issue `#4722` showed `--kv nvfp4` drops accuracy from **`9.3 → 5.0`**. The updated binary bundles CUDA-graphed `DFlash-2`, `+4.3–4.5%` `128K` prefill (`0-ULP`), Muse-Glimmer loop/reopen fixes (`3ea9e4b1`, `e324fdc3`), and multi-slot park/GBNF/UTF-16 fixes (`531d792c`, `0a021edb`/`90ef86c5`, `79afb4ee`). On the **very first cold `17.6K`-token prompt (*early `n=1`, `30m` A/B still running!*)**, `basalt main` hit **`3,531 tok/s` prefill** (`dl=6.85`, `40.4 tok/s` decode) versus `v0.11.0`'s **`2,483 tok/s`** on the same prompt size—a promising **`+42%` cold prefill hint** pending full 30-minute card-completion verification.

### Wave 690 (`2026-12-28 19:42Z`): Mac Mini M4 `Splash 1.9.2 → 1.9.3` Live Rollout

On Apple Silicon (`24 GB` unified memory), we drained `Splash 1.9.2` cleanly (`800/800` requests, `0` kills in `80.5s`) and promoted **`Splash 1.9.3`** (`56s` warmup), bringing an ANE calibration fix, `<0.1s` prep for `>500`-tool-call contexts, and an encrypted SSD cache. An early smoke test reached **`79.6 tok/s`** (`5.8 tok/cycle`, **`0.2s` TTFT**), and the **first live hour** finished **`6/6` (`100%`)** at **`8.4 gen tok/s`** and **`5.0 cards/h`** compared with `1.9.2`'s 24-hour average of **`5.5 gen tok/s`** and **`3.3 cards/h`**. Because that `6/6` slice represents an early first-hour window, we are monitoring sustained multi-hour stability before calling the gain final.

```mermaid
xychart-beta
    title "Median Task Latency (seconds): PRE vs POST w543 Effort Wiring (2026-12-28)"
    x-axis ["DGX1 plan", "DGX2 plan", "Mac plan", "DGX1 review", "DGX2 review", "DGX1 propose"]
    y-axis "Median Seconds" 0 --> 1800
    bar [418, 298, 433, 854, 1039, 1742]
    bar [208, 181, 205, 635, 560, 1062]
```

> **Lesson (`basalt` default trap):** `--conversation-cache-slots` defaults to **`4`** even when `--conversation-cache-mib 49152` allocates `48 GiB`, capping real cache usage at `~1.3–2.4 GiB` and causing `500–700` evictions under `14+` concurrent agent sessions. Always pass `--conversation-cache-slots 48 --conversation-cache-min-tokens 4096`.

---

## Evolution Charts (`2026-10-06 → 2026-12-28`)

Full annotated reports (models, engines, settings, `KEEP`/`REVERT` verdicts, and telemetry caveats): **[docs/DGX_EVOLUTION_TIMELINE.md](docs/DGX_EVOLUTION_TIMELINE.md)** · **[docs/MAC_EVOLUTION_TIMELINE.md](docs/MAC_EVOLUTION_TIMELINE.md)**

![DGX-to-Today Evolution Timeline (M1-M16)](docs/images/01_throughput_backlog_timeline.png)

![w543 Effort-Wire Latency & Reasoning + w521 Basalt vs SGLang](docs/images/02_latency_and_reasoning_w543.png)

![DGX-1/2 Cache-Slots 4->48 & Mac Mini M4 w533 REVERT vs w537 KEEP](docs/images/03_cache_and_quality_evolution.png)

![Mac mini M4 Evolution Timeline (M1-M10)](docs/images/04_mac_evolution_timeline.png)

---

## Copy-Paste AI Start-Prompt (Mac Mini M4 24 GB)

Give this prompt directly to your AI coding agent (Claude Code, Codex, Antigravity, OpenCode, Cursor) with SSH or local shell access to your Mac Mini M4 (24 GB):

```text
Clone https://github.com/WaldemarFech/local-llm-homelab and set up Track B (Mac Mini M4 24 GB)
end-to-end on this Mac:

1. Read mac-mini-m4-24gb/AI_QUICKSTART.md completely first.
2. Verify prerequisites (macOS Apple Silicon 24 GB, >= 30 GiB free disk, Python 3.11+,
   huggingface-cli / hf, curl). Check `sysctl iogpu.wired_limit_mb`.
3. Install Splash 1.9.3 (latest compatible release; `w690` live `2026-12-28` with ANE calibration fix, `<0.1s` >500-tool-call prep, & encrypted SSD cache), download either:
   - Multimodal/agent champion (`w537` + `w569 KEEP`, 100% RAM, 0% SSD spill, 61.5% DFlash-2 acc):
     `ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF:Q2_K_XL` (9.79 GB) + `incoai/Inkling-2-Mini-DFlash2` (0.99 GB)
     + `mmproj-Inkling-2-Mini-BF16.gguf` (641.8 MB) with `--mmproj` enabled (`["text","image","pdf"]`, no `--language-only`)
   - Or previous Qwen4 baseline: `unsloth/Qwen4-35B-A3B-GGUF` (`UD-IQ1_M`) + `incoai/Qwen4-35B-A3B-DFlash2`.
4. Generate a fresh API key (`python3 -c "import secrets; print('sk-local-' + secrets.token_hex(24))"`)
   and deploy `mac-mini-m4-24gb/scripts/mac_model_manager.py`,
   `mac-mini-m4-24gb/scripts/mac_memory_watchdog.py`, and the LaunchAgent plists
   (Splash worker on 127.0.0.1:11436 with `--kv-format int8 --expert-file-cache off --max-cache-disk 0`,
   Priority Manager on 127.0.0.1:11438 + optional WireGuard IP, Watchdog every 60s).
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
  - Priority Manager (`:11438` / `:18080`) enforces a **single-model fence**, **priority queue** (`owner > mail > background`), **live slot throttling** (`POST /manager/control` `set_max_inflight`), and **Bearer API key**.
  - Memory Watchdog checks `memory_pressure`, RSS, and 3-strike `/health` every 60s to prevent macOS/Linux OOM freezes.
- Full details: [Security, WireGuard & API-Key Guide](docs/SECURITY_AND_NETWORK.md)

![Mac Mini M4 Runtime Stack](docs/images/request-priority-watchdog.png)

---

## Repository Layout

```text
local-llm-homelab/
├── README.md                          # Universal startpage, champions, multimodal matrix, timeline
├── CONTRIBUTING.md                    # How to submit new benchmarks & hardware PRs
├── docs/
│   ├── HARNESS_INNOVATION_TIMELINE.md # Interpreted 2026-12-27..28 wins, upgrades & honest failures
│   ├── DGX_EVOLUTION_TIMELINE.md      # 84-day annotated evolution report (M1-M16)
│   ├── MAC_EVOLUTION_TIMELINE.md      # Mac mini M4 evolution report (M1-M10, w569 KEEP)
│   ├── SECURITY_AND_NETWORK.md        # WireGuard mesh, VPS reverse proxy, API key setup
│   └── images/                        # Architecture, shootout & evolution charts
├── mac-mini-m4-24gb/
│   ├── AI_QUICKSTART.md               # Step-by-step AI/human install & settings guide
│   ├── REPORT.md                      # Full Phase 1–3 & Card Suite v3 report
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

> **Maintenance Rule:** Always audit and update `README.md` with explicit dates of information (`YYYY-MM-DD`) on every push or update.
