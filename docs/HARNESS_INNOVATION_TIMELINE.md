# Harness Innovation & Evolution Timeline (Interpreted)

> **Standing Maintenance Rule (`Stand: 2026-12-28`):** **ALWAYS audit and update `README.md` with explicit dates of information on every push/update (both public and private repositories).** Never leave stale flags, superseded models, or undated claims behind.

This timeline translates recent benchmark waves (`2026-12-27` to `2026-12-28`) into plain-language engineering takeaways: **what changed**, **whether it worked or failed**, and **why it matters in production**. For full raw telemetry tables and charts, see [DGX_EVOLUTION_TIMELINE.md](DGX_EVOLUTION_TIMELINE.md) and [MAC_EVOLUTION_TIMELINE.md](MAC_EVOLUTION_TIMELINE.md).

---

## `2026-12-27` — Establishing Concurrency Limits & Twin-Engine Baselines (`w470`, `w486 REVERT`, `w496`, `w497`)

Raising Mac mini M4 concurrency from `2` to `3` slots (`w486`) looked fine on completion count (`10/10 OK`), but it slowed median task wall-time to `246.2s` and dropped throughput to `8.25 ok/h`—so we cleanly reverted to `C=2` (`w470`). Meanwhile, scheduler and batch tuning (`w496`, `w497`) pushed the two DGX Spark nodes toward `100%` reliability and set the baseline for switching both GPUs to `basalt v0.11.0`. **Takeaway:** Always gate concurrency increases on net `SolvedTasks/h` and median latency rather than assuming more parallel slots mean more work done.

---

## `2026-12-28` — Mac `Inkling-2-Mini GSQ-RCO Q2_K_XL` + `DFlash-2` (`w537`) & `--mmproj` Vision (`w569` + `w579`)

Replacing the Qwen4 baseline on the 24 GB Mac mini M4 with `Inkling-2-Mini GSQ-RCO Q2_K_XL` (`9.79 GB`) plus `DFlash-2` (`0.99 GB`, `w537`) kept all `7,594 MiB` of routed experts 100% in unified RAM with zero SSD spill—directly solving the `w533` `UD-Q3_K_XL` failure where `43%` SSD expert streaming collapsed decode to `2.2 tok/s`. Enabling the BF16 `--mmproj` vision projector (`641.8 MB`, `w569 KEEP`) then added native `["text", "image", "pdf"]` support while leaving `22%` RAM free and delivering `5/5` schema-valid JSON responses on UI, multiple-choice, and exam-scoring benchmarks (`ka_vlm_bench`). **Takeaway:** Strict 100% RAM residency plus a compact BF16 projector turns a 24 GB Mac mini into a reliable coding and structured-grading worker, though raw German handwriting OCR text remains noisy (`cer=1.64`) and still needs a dedicated OCR partner model.

---

## `2026-12-28` — Effort-Wire & Pass-Stop Nudge (`w543`)

A fleet audit discovered that per-mode reasoning effort settings were not wired into live server-mode agent requests, causing every task to default to heavy reasoning; `w543` activated live per-mode `reasoning_effort` routing alongside a `Pass-Stop Nudge` (`arXiv:2611.22901`) that encourages models to stop immediately after tests pass. Across all three local nodes, median latency fell by roughly half (`39–53%` on planning and `26–46%` on review), Mac reasoning tokens dropped more than elevenfold (`894 → 79` tokens), and the local fleet held `99.1%` 60-minute reliability (`111/112`). **Takeaway:** Explicit reasoning budgets and post-test stopping nudges delivered a larger speed boost than hardware tweaks alone without sacrificing quality.

---

## `2026-12-28` — `basalt` Conversation Cache Slots `4 → 48` (`w556` DGX-2, `w565` DGX-1)

Although both DGX Spark nodes were configured with `48 GiB` of conversation cache, `basalt v0.11.0` defaulted to `--conversation-cache-slots 4`, leaving roughly `45 GiB` of allocated cache RAM unused and triggering `528` (DGX-2) to `769` (DGX-1) premature evictions with `8–11s` re-prefill spikes. Raising the limit to `--conversation-cache-slots 48` with `--conversation-cache-min-tokens 4096` (`w556` on DGX-2, `w565` on DGX-1) eliminated evictions (`0` in A/B, `0`/`23` in steady state), expanded active cache usage to `29.5 GiB`, lifted cache hit rate to `96.9%`, and cut TTFT to `2.2s` (`-80%`). **Takeaway:** Large KV/prefix memory pools only pay off when the parked-slot cap matches or exceeds active agent concurrency.

---

## `2026-12-28` — Mac `ka_vlm_bench` `3000`-Token Re-Run (`w579`)

In the first `1500`-token multimodal benchmark run after enabling `--mmproj`, two complex visual grading cases (`02_german_handwriting` and `04_sketch_circuit`) truncated mid-JSON and failed schema validation; `w579` re-ran those two cases with `max_tokens=3000` at `reasoning_effort=minimal`. Both finished cleanly with `stop` (`1823` and `1760` completion tokens at `30.6` and `25.9 tok/s`), raising full-suite schema validity from `3/5` to `5/5 (1.00)`, cutting point-scoring error (`points_mae` `1.50 → 0.30`), and reaching `1.00` uncertainty detection (`unsicher_match`). **Takeaway:** Giving structured VLM outputs `3000` tokens of headroom stops premature JSON cutoffs, proving that point and multiple-choice grading already work well while verbatim handwriting transcription still needs a specialist OCR stage.

---

## `2026-12-28` — Chandra-OCR-2 8-Bit vs. `Inkling-2-Mini --mmproj` (`w597`: Keep Inkling!)

Testing `jwindle47/chandra-ocr-2-8bit-mlx` (`4.80 GiB`, `6.77 GiB` peak RAM, `21.3 tok/s` on M4 24GB) on `02_german_handwriting` and `04_sketch_circuit` during a clean Splash pause/restore window (`10s` restore, `0 MiB` swap delta) produced a clear verdict: **keep `Inkling-2-Mini --mmproj` and do not replace it with Chandra-OCR-2 for exam grading**. Although Chandra reads German handwriting syntax cleanly (`0.022` raw text CER after stripping HTML and loop output) and produces notably precise spatial circuit descriptions (`9V +/-`, open switch, `R1`/`R2`/`L`, arrows), it silently autocorrects 5 of 6 real student spelling errors (`Gleichstrohm → Gleichstrom`, `imer → immer`, `änderrt → ändert`, `solte → sollte`, `nasen → nassen`) and gets trapped in a `mlx_vlm` `<|im_end|>` stop-token loop (`106s/image` until `max_tokens=2048`). Because exam grading fails whenever real misspellings are erased before scoring, `Inkling-2-Mini --mmproj` remains the superior grading engine (`0.00` points MAE with student errors preserved intact).

---

## `2026-12-28` — Context & Harness Upgrades (`#2355`, `#2357`, `#2363`, `#2368`)

Four focused harness upgrades shipped to cut wasted token loops and queue bottlenecks: `#2355` preserved oversized-context exclusions on retries and logged the top-3 largest files instead of emitting misleading policy-gate messages, while `#2357` introduced an opt-in, stateless Top-5 PM micro-lane (`<=5` cases) to unblock Head-of-Line stalls. In parallel, `#2363` added configurable tool-output compression (preserving tracebacks and error lines) and `#2368` added opt-in preflight hints plus a compact `RETRACE` verifier prompt. **Takeaway:** Better diagnostics, bounded tool logs, and isolated fast-lanes keep local models focused on real defects instead of re-reading noise or looping on misdiagnosed blocks.

---

## `2026-12-28` — What Went Wrong & What We Caught Honestly (`w571`, `w560`, `w582`)

Auditing actual downstream outcomes rather than raw exit codes uncovered three painful gaps that matter more than peak `tok/s`:
- **Autonomous `change` first-pass rate (`w571`):** Across `2,733` recent runs, `plan` and `review` ran smoothly (`~94–99%` technical OK), yet `change` tasks still passed first-pass only `8.9%` of the time over 24h (`0%` on UI/UX boards lacking automated test tooling)—meaning autonomous code edits still depend heavily on rework loops when test harnesses are missing.
- **Mac resumed-session stalls (`w560`):** After offloading `plan` tasks to the Mac mini, `3/3` resumed Splash sessions stalled at zero output for `~361–363s`, whereas `9/10` fresh sessions completed cleanly—showing that session-resume state on Splash needed to be bypassed in favor of fresh handoff prompts (subsequently fixed in `w585` below).
- **PM `retry_cap_24h` bounce loop (`w582`):** An asymmetry in the pod-master decision applier allowed `grant_paths` to clear a `retry_cap_24h` block and bounce a stuck Top-1 card back into the queue every 5 minutes without a fresh strategy—fix PRs were queued to close the bounce path, skip broken Mac session resumes, and gate UI/UX edits on test readiness.

---

## `2026-12-28 (Afternoon)` — Back-to-Back `100.0%` Fleet Stability, Mac No-Resume (`w585`) & `deputy-ceo` Failover (`w594`, `w598`)

Across two consecutive 60-minute production windows, all three local engines ran completely error-free (`153/153` followed by `149/149` completions across both GB10 hosts and the M4 Mac mini), pushing the overall 60-minute engine OK rate above `96%` with zero timeouts and cutting the open backlog by more than a third since morning. On the Mac side, turning off conversation resume on the Splash engine (`w585`, `KEEP`) eliminated the earlier zero-output stalls, yielding `10/10` clean fresh runs with zero stalls. Meanwhile, sending `reasoning_effort="none"` across all local backends and tuning the `deputy-ceo` failover wall-cap (`12 s` sidecar / `55 s` total in `w594` + `w598`) cut `deputy-ceo` timeouts by `73%` (`67 → 18` across identical 13-cycle windows) with zero total endpoint outages.

---

## `2026-12-28 (Afternoon)` — Change-Quality, `RETRACE` Verifier & Recursive Glob Fixes (`w577`, `w595`, `w600`)

Fixing recursive `**` glob matching in sandbox extraction (`w595` / `w600`) stopped the `already exists in index` drift discards that previously threw away valid agent patches during multi-directory edits. Enabling compact opt-in preflight hints alongside `RETRACE` verifier prompts (`w577`, `KEEP`) coincided with `40/40` engine-OK `change` runs and a sharp shift in verifier verdicts (`13` accept vs `3` rework and `6` escalate), though a full 24-hour audit is still needed to separate pure first-pass accepts from rework accepts. Opt-in `allowed_paths` preflight enforcement is now live as well, stopping out-of-scope jobs before they consume local GPU slots.

---

## `2026-12-28 (Afternoon)` — Single-Account Unblock (`w608`)

On `2026-12-28`, `w608` introduced `T2` dual-fresh-pass single-account routing, which unblocked `#2039` immediately without waiting for multi-account capacity.

---

## `2026-12-28 (Afternoon)` — `Nemotron-Labs-Cascade-3-30B-A3B-NVFP4` (`vLLM`) GB10 Benchmark (`w613`)

In a clean GB10 live benchmark (`w613`, `2026-12-28`), `vroomfondel/Nemotron-Labs-Cascade-3-30B-A3B-NVFP4-ModelOpt` (`18.02 GiB`, 21 files) booted in `157.4 s` (including FlashInfer `fp4_gemm` JIT) on `vLLM` using `triton_attn`, `auto` BF16-KV, `--mamba-cache-mode align`, `--gpu-memory-utilization 0.72`, `nano_v3_reasoning_parser.py`, and the `qwen3_coder` tool parser after a primary `fp8`+`FLASH_ATTN` profile failed startup on SM121. Under short synthetic coding prompts (`max_tokens=256`), it scaled from `60.5 tok/s` (`C=1`, TTFT `69.6 ms`, using all 256 tokens inside `<think>`) to `354.1 tok/s` aggregate at `C=16` (`16/16 OK`, `0` preemptions) while drawing only `32.4 W` at `58 °C`—less than half of live `basalt`'s `71 W` / `75 °C`—alongside a `2.84×` prefix-cache speedup (`535 → 189 ms`, `77.3%` cached tokens) and `3/3` valid JSON `tool_calls` with clean `reasoning_content`. Because short synthetic prompts (`~50–5.5K` tok) are not a 1:1 substitute for live `basalt` workloads (`16K–86K` tok, `262K` context, `48` conversation-cache slots, `178.5 tok/s` aggregate, `~52 GiB` free RAM vs. `27.2 GiB` free with `62.5 GiB` reserved KV / `15.4M` token capacity), we restored `basalt` immediately and scheduled a real long-context + task-quality A/B test with `--kv-cache-memory` capped at `~30–40 GiB` before making any switch.

| Run / Metric (`w613`, `2026-12-28`) | Throughput | TTFT | Power / Temp / Memory | Outcome & Notes |
|---|---|---|---|---|
| **`Cascade-3` `C=1` (`max_tokens=256`)** | `60.5 tok/s` | `69.6 ms` | — | Used all `256` tokens inside `<think>` |
| **`Cascade-3` `C=4`** | `166.7 tok/s` (`42.6 tok/s/slot`) | `p50 176 ms` | — | `4/4 OK`, `0` errors |
| **`Cascade-3` `C=12`** | `313.0 tok/s` (`26.5 tok/s/slot`) | `p50 206 ms` | — | `12/12 OK`, `0` errors |
| **`Cascade-3` `C=16`** | **`354.1 tok/s`** (`22.6 tok/s/slot`) | `p50 241 ms` / `p90 310 ms` | **`32.4 W` / `58 °C`**, `27.2 GiB` free (`62.5 GiB` KV = `15.4M` tok) | `16/16 OK`, `0` preemptions |
| **Prefix Cache (`~5.46K` tok) & Tools** | `2.84×` warm speedup | `535 → 189 ms` | `77.3%` cached tokens (Prometheus) | **`3/3` valid JSON `tool_calls`**, no `<think>` leaks |
| **Live `basalt` Baseline** | `178.5 tok/s` agg (`16K–86K` tok) | — | `71 W` / `75 °C`, **`~52 GiB` RAM free** | **`262K` ctx, `48` conv slots**; restored pending capped-KV (`~30–40 GiB`) A/B |

---

## `2026-12-28 (Afternoon)` — `Cascade-3` Extended GB10 Sweep (`40 GiB` KV-Cap, `C=16..40` & `16K`/`32K`) (`w621`)

Capping `vLLM`'s KV pool at `40 GiB` (`--kv-cache-memory-bytes 42949672960`) preserved `9.86M` KV-token capacity (`75.2×` @ `131K`) while holding **`46.6–48.2 GiB` RAM free** across the entire sweep with `0` errors and `0` preemptions. On `max_tokens=256` coding prompts, throughput scaled from `359.4 tok/s` (`C=16`) to **`572.7 tok/s`** at **`C=40`** (`14.6/slot`, TTFT `0.40/0.51s`, **`38.4 W`**, **`60 °C`**, KV `6.05%`), while `16K`/`32K` long-context prompts cut warm TTFT to `0.49s` (`3.60×` vs `1.76s` cold) and `0.48s` (`5.66×` vs `2.72s` cold) and held `124.9–125.7 tok/s` at `C=4`. Prometheus recorded a `74.3%` prefix-cache hit rate (`223,872 / 301,239` tokens) alongside `3/3` valid JSON tool calls with `0` leaks, motivating the `w626` 10-minute live agentic harness trial below.

| Run / Profile (`w621`, `2026-12-28`) | Throughput | TTFT | Power / Temp / KV | Free RAM & Outcome |
|---|---|---|---|---|
| **KV-Cap (`40 GiB`)** | — | — | `9.86M` KV-tok (`75.2×` @ `131K`) | **`46.6–48.2 GiB` free** across full sweep |
| **`C=16` (`max_tokens=256`)** | `359.4 tok/s` (`23.3/slot`) | `0.45s` (`p50`) | `32.6 W` / `58 °C` / KV `2.4%` | `0` errors, `0` preemptions |
| **`C=20`** | `402.1 tok/s` (`20.9/slot`) | `0.51s` (`p50`) | `33.3 W` / `59 °C` / KV `3.0%` | `0` errors, `0` preemptions |
| **`C=24`** | `439.0 tok/s` (`18.7/slot`) | `0.36s` (`p50`) | `35.1 W` / `59 °C` / KV `3.6%` | `0` errors, `0` preemptions |
| **`C=32`** | `509.0 tok/s` (`16.2/slot`) | `0.38s` (`p50`) | `36.5 W` / `59 °C` / KV `4.8%` | `0` errors, `0` preemptions |
| **`C=40`** | **`572.7 tok/s`** (`14.6/slot`) | `0.40s` / `0.51s` | **`38.4 W` / `60 °C` / KV `6.05%`** | `0` errors, `0` preemptions |
| **`16K` (`C=1` / `C=4`)** | `59.8` decode / **`124.9 tok/s`** (`37.2/slot`) | `1.76s → 0.49s` (**`3.60×`**) | `64.2 W` (`C=4`) | `0` errors, `0` preemptions |
| **`32K` (`C=1` / `C=4`)** | `58.9` decode / **`125.7 tok/s`** (`37.9/slot`) | `2.72s → 0.48s` (**`5.66×`**) | `74.2 W` (`C=4`) | `0` errors, `0` preemptions |
| **Prefix Cache & Tools** | `74.3%` hit (`223,872 / 301,239` tok) | — | — | **`3/3` valid JSON tools**, `0` leaks; followed by **`w626` (`REVERT`, `0/12` OK)** |

---

## `2026-12-28 (Evening)` — `Cascade-3` 10-Min Live Harness Trial (`w626`: `REVERT`, `0/12` OK)

Completing the [`w613`](#2026-12-28-afternoon--nemotron-labs-cascade-3-30b-a3b-nvfp4-vllm-gb10-benchmark-w613) → [`w621`](#2026-12-28-afternoon--cascade-3-extended-gb10-sweep-40-gib-kv-cap-c1640--16k32k-w621) → `w626` arc, putting `Cascade-3` on `DGX-2` into a real 10-minute live harness trial ended in a clean **`REVERT`** back to `basalt v0.11.0` after **`0/12` runs succeeded**. Even though synthetic `C=40` throughput (`572.7 tok/s`) looked stellar and GB10 hardware stability held rock-solid (`46.6+ GiB` free RAM, `79.4 W`, `67 °C`, `0` preemptions, `72.4%` prefix-cache hit), real multi-turn agentic prompts broke on three runtime/template gaps: `max-model-len` mismatch (`131K` vs `262K` announced, causing `4/12` `ContextOverflowError` failures), missing thinking-budget wrap-up plus `chat_template.jinja` forcing `<think>` while ignoring `reasoning_effort` and reporting `reasoning_tokens: 0` (`3/12` empty answers), and runaway outputs (`2` policy violations, `1` stall, `1` timeout, `1` `length`). **Takeaway:** Synthetic `tok/s` sweeps never replace real agentic harness trials—`Cascade-3` stays a strong future candidate only once `max-model-len 262144` and thinking-budget wrap-up (or native `basalt` support) exist.

---

## `2026-12-28 (Afternoon / Evening)` — Remote Free-Model `429` Root Cause & `v2` HTTP API Guard (`w623`, `w624`, `PR #2402`)

On the remote-runner side, `w623` isolated the remote `429` bottleneck to legacy `opencode 1.19.6` behavior versus `2.5.1/2.6.7`, and `w624` caught the `v2` HTTP API breaking change before upgrading remote runners. **`PR #2402`** (OpenCode `v1/v2` adapter) merged cleanly and set up the controlled `v2.6.7` canary that followed.

---

## `2026-12-28 (Late Afternoon)` — OpenCode `v1/v2` Adapter & Controlled Datacenter vs. Residential IP Test (`w628`, `w634`, `w637`, `w646`)

Testing the `v1/v2` adapter end-to-end against OpenCode `v2.6.7` proved both that the new protocol layer works cleanly and that client version alone was not the free-tier blocker. In a controlled A/B comparison, the datacenter IP still failed `0/3` with `429 FreeUsageLimitError` even on `v2.6.7`, whereas the residential IP on `v2.6.7` immediately unlocked **`3/8` working free models** (`flint-v1.1-free`, `iceman-free`, and `nemotron-3.5-lightning-free` returning in `2.55–4.65 s`). Once legacy `1.19.x` and datacenter runners were removed from the shared `opencode/` route breaker pool, the `v2.6.7` residential runner immediately began executing real multi-tool harness sessions (`13` messages, `26` tool calls) with zero `429` errors.

---

## `2026-12-28 (Late Afternoon)` — Systemic Harness Quality Wins (`62/62` PRs Merged, `0` Reverts)

Across `62` merged PRs with zero reverts, several quiet systemic defects were resolved at their root rather than patched with retries:
- **Persistence & Head-of-Line Guard:** Fixing a silent mutated-cache bug in card persistence stopped `state_since` updates from being suppressed and eliminated premature `merge_ready` bounces right after verifier accept, while exempting active open PRs prevented unnecessary head-of-line queue stalls.
- **Grounded Preflight & Non-Starving CI Guards:** Adding a grounded design-contract preflight in the PR bridge stops guaranteed-red protected-contract PRs from ever being opened, and wrapping CI guards in POSIX `flock`, `nice=5`, single-thread environment limits, and parent→child lock propagation lets full verification finish in `59 s` without starving co-located router or loop workloads.
- **Operations & Dashboard Parity:** Targeted fixes also repaired `w607` release-snapshot repository lookups, eliminated `deputy-ceo` Stage-1 precondition churn (`231×/6h`), and brought live dashboard visibility in line with backend state (`owner_approval_count` `3 → 1` live and clickable `Free ×0` with `1h` stats).

---

## `2026-12-28 (Late Afternoon)` — SOTA Discovery #42: Bounded Thinking for `Cascade-3` & `JevCoder` (`arXiv:2610.19596`)

Although `Cascade-3` hit `572.7 tok/s` hardware throughput on Blackwell GB10 before failing `0/12` in live harness runs due to unbudgeted `<think>` loops in our older `vLLM` build, it remains a high-upside candidate for a retry on `vLLM >= 0.25.1` using native `thinking_token_budget` (or `SGLang --enable-strict-thinking`) so models wrap up cleanly on time. Alongside runtime-level thinking caps, `JevCoder` (`arXiv:2610.19596`) highlights a calibrated decision-model approach delivering `21.6–50.6%` token reduction, offering a concrete next optimization path for our local routing and effort-budget stack.

---

## `2026-12-28 (Evening)` — Honest `Cascade-3` Benchmark Synthesis (`1%` Real-Repo vs. `Muse Glimmer 1.5` `77%`, `ahostbr` / `Emerald` Forks) (`w663`)

Comparing vendor model-card scores (`SWE-Verified 75.7`, `NL2Repo 55.6`) against independent real-repo coding evaluations and our `w626` logs showed that `Cascade-3` is fundamentally mismatched to open multi-file coding despite its tiny `~1.5 GiB` `256K` KV footprint (`26.3 tok/s` at 1M context on GB10 `llama.cpp` 4-bit). In the `r/LocalLLaMA` 144-run real-repo bug suite (`29` bugs across Python/Rust/C#/React-TS), **`Muse Glimmer 1.5` achieved `77%`** (`Qwen3.8-27B` `76%`, `Qwen3.8-Flash-Next` `71%`, `Qwen4-35B-A3B` `36%`), whereas `Cascade-3` (`Q5_K_M`, `256K`) collapsed to **`1%`** (`0.3 ± 0.6`), matching Hugging Face reports (`#10`, `#12`, `#20`) of `51k–65k+` thinking tokens before the first tool call and endless file-read loops. While our `w626` `0/12` failure was partly self-inflicted (`131K` vs `262K` context cap, `DeepSeekR1ReasoningParser` returning `None` on unclosed `<think>`, prose-calibrated NVFP4, and missing `FLASH_ATTN`/`VLLM_USE_DEEP_GEMM=0`) alongside upstream `NemotronH` BOS/EOS and Mamba-2 `time_step_min` clamping bugs (`#3851`), the synthesis confirms `Cascade-3` should not replace `Muse-Glimmer-1.5` or `V-AI-35B-A3B` for general coding—even via community `basalt` forks **`ahostbr/basalt` (`t1488-nemotronh`)** or **`BenGoldfeder17/Emerald` (`v1.3.0`)** after upstream `basalt` closed `PR #2338` and `Issue #3851`.

---

## `2026-12-28 (Evening)` — `V-AI-35B-A3B-Basalt-NVFP4` Live A/B (`w667` → `w675`: Final `REVERT`, `18:09Z–18:52Z`)

In an initial `11.43`-minute slice on `DGX-2` (`w667`, `18:09:57Z → 18:21:22Z`, zero forced kills, `DGX-1` untouched on `Muse-Glimmer-1.5`), `GoofyFarmer/V-AI-35B-A3B-Basalt-NVFP4` (`31.902 GiB`) on `basalt v0.11.0` with `DFlash-2` `spec=8`, `--kv int8`, and `--ple-io direct` nearly doubled decode throughput to `206.3 tok/s` mean (`245–271 tok/s` 5-min window) while clearing `10/10` (`9` `plan`, `1` `review`) and holding `71.6 GiB` free RAM. Once the full `43`-minute trial (`w675`, `18:09Z–18:52Z`) hit multi-file edits, however, `plan`/`propose`/`review` still closed **`31/31` (`100%`)**, **but `change` dropped to `2/5` (`40%`) with `3` runaway thinking loops (`slow_run`)**. We drained gracefully (`0` kills) and rolled back to **`Muse-Glimmer-1.5-30B-NVFP4.basalt`** (`97.7%` `change ok`, `211/216`—noting honestly that a stale `--alias` had previously recorded it as `qwen4-35b-a3b-nvfp4-basalt`). **Takeaway:** Fast `plan`/`review` speed never justifies a `40%` `change` rate; `Muse-Glimmer-1.5` remains the reliability bar on GB10.

---

## `2026-12-28 (Evening)` — Why We Skipped `Qwen3.8-27B` on DGX Spark (`w681`)

Evaluating Web/X coding benchmarks before deploying `Qwen3.8-27B` confirmed that a dense `27B` model hits both a unified-memory bandwidth wall and severe overthinking compared with our sparse baselines. On **Terminal-Bench v4.1**, `Qwen3.8-27B` scored **`5.6`** against `Qwen4-35B-A3B`'s **`21.2`** and **`Muse-Glimmer-1.5`'s `34.9`**, while **DeepSWE v1.1** mirrored the gap (**`49.1`** vs. **`63.0`** vs. **`74.1`**). Skipping `Qwen3.8-27B` avoided burning DGX Spark capacity on a clear regression.

---

## `2026-12-28 (Evening)` — `--reasoning-wrap-up model → bare` Fix & Metric-Hygiene Caveat (`w681–w683`, `w692`, `w697`, `w702`)

Digging into reasoning repetition traced the bug to `jesdga95/basalt#2189` (`serve/models/museglimmer.py`): `--reasoning-wrap-up model` injects *"I have thought about this long enough; time to give my answer."*, triggering **`13` echoes inside `reasoning`** on the control DGX over `~70 min`. A controlled 1-variable test on `DGX-2` switching to **`--reasoning-wrap-up bare`** produced **`476` `end=stop`**, **`0` production `end=length`**, **`461` assistant messages / `681` tool calls**, **`0` JSON errors**, **`0` `to=self` loops**, and **`0` echoes across `4/4` live `2048`-token cutoffs**, earning a clean promotion (`0` kills) to **both DGX Spark units**. In the same review, we added an explicit metric-hygiene caveat: `model_benchmarks` `avg_tok_s` included KV-cache prompt reads, whereas genuine per-stream **`gen_tok_s`** is **`~2.4–7.1 tok/s` per stream** depending on task mode mix.

---

## `2026-12-28 (Evening)` — Mac Mini M4 `Splash 1.9.2 → 1.9.3` Live (`w690`, `19:42Z`)

At `19:42Z`, we drained `Splash 1.9.2` cleanly (`800/800` in `80.5s`, `0` kills) and brought up **`Splash 1.9.3`** (`56s` warmup) with an ANE calibration fix, `<0.1s` prompt prep for `>500` tool calls, and an encrypted SSD cache. Early smoke testing jumped to **`79.6 tok/s`** and **`5.8 tok/cycle`** (`0.2s` TTFT), and the **first live hour** cleared **`6/6` (`100%`)** at **`8.4 gen tok/s`** and **`5.0 cards/h`** versus `1.9.2`'s 24-hour baseline of **`5.5 gen tok/s`** and **`3.3 cards/h`**. Because that `6/6` window is still early, we are monitoring multi-hour stability before calling the improvement settled.

---

## `2026-12-28 (Late Evening)` — `basalt main` (`18fa5d9d34`, Post-`v0.11.0`) Live A/B Started (`w701 + w704`, `20:40Z`)

At `20:40Z`, we compiled a `basalt main` (`18fa5d9d34`) sidecar in `3m 38s` (`[668/668]`) and started a `30m` live A/B test on `DGX-2`, deliberately retaining **`--kv int8`** because `#4722` showed `--kv nvfp4` drops accuracy from **`9.3 → 5.0`**. The build integrates CUDA-graphed `DFlash-2`, `+4.3–4.5%` `128K` prefill (`0-ULP`), Muse-Glimmer loop/reopen fixes (`3ea9e4b1`, `e324fdc3`), and multi-slot park/GBNF/UTF-16 fixes (`531d792c`, `0a021edb`/`90ef86c5`, `79afb4ee`). On the **first cold `17.6K`-token prompt** *(early `n=1`, `30m` A/B still running!)*, `basalt main` reached **`3,531 tok/s` prefill** (`dl=6.85`, `40.4 tok/s` decode) versus `v0.11.0`'s **`2,483 tok/s`** (`+42%` cold prefill hint pending the full 30-minute run).
