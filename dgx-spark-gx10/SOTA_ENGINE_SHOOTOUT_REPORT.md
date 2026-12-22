# SOTA 4-Wege-Engine-Shootout auf `dgx2` (`gx10-5964`) — Abschlussbericht

**Datum:** 2026-12-22  
**Zielknoten:** `dgx2` (`10.10.10.11`, NVIDIA DGX Spark GB10, 128 GB UMA)  
**Unberührte Referenzknoten:** `dgx` (`spark-76b6`, Control Baseline: `muse-glimmer-1.5-30b-nvfp4` / SGLang) und `macmini`  
**Messmethodik:** Apples-to-apples über `task_bench.py --concurrencies 1,4,8` + `reality_gate.py` (`ctx_64k_edit` 41.816 ptok, 2-Turn `opencode_multitool`, `ram_check < 88%`) + laufende `nvidia-smi`-Telemetrie (`power.draw`, `temperature.gpu`, `utilization.gpu`, `clocks.sm`).  
**Rohdaten:** Alle JSONs liegen unter `generated_files/20261222/dgx2_overnight_lab/`.

---

## 1. Gesamtvergleich (SolvedTasks/h zuerst — nicht bloß tok/s!)

| Engine / Arm | Boot | Pass ges. | C=1 Tasks/h | C=4 Tasks/h | C=8 Tasks/h | `agg_tok_s` (C=1/4/8) | `tok/solved` (C=8) | `loop_fail` (C=8) | `ctx_64k_edit` | Multitool | RAM | Power med (max) / Temp / Clk |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| `Glimmer 1.5` SGLang (Baseline) | — | 18/23 (78 %) | 135,4 | 479,8 | 460,1 | 59,3 / 154,9 / 133,7 | 2.613 | 25,0 % | — | — | ~89,9 % (live) | ~89,9 W / 84 °C (live) |
| Basalt `v0.10.0` `fp8` `high-1024` | 18 s | 23/23 (100 %) | 267,1 | 678,4 | 763,7 | 47,5 / 100,2 / 106,3 | 688 | 25,0 % | 18,07 s | 5,54 s | 53,3 % | ~37,7 W / 62 °C (Phase 4) |
| **Basalt `main` (`e32af24`) `fp8` `high-1024`** ✅ **CHAMPION** | **16 s** | **23/23 (100 %)** | **360,4** | 798,3 | **1.353,0** | 62,0 / 119,8 / 157,0 | **661** | **0,0 %** | **11,80 s** | 4,42 s | **54,7 %** | 39,5 W (66,0 W) / 69 °C / 2.405 MHz |
| Basalt `main` (`e32af24`) `int8` `high-1024` | 16 s | 23/23 (100 %) | 352,9 | 791,2 | 1.208,1 | 63,1 / 121,1 / 153,6 | 696 | 0,0 % | 12,39 s | 3,94 s | 54,7 % | 40,2 W (65,4 W) / 70 °C / 2.405 MHz |
| Basalt `main` (`e32af24`) `fp8` `low-768` | 16 s | 7/8 (`json_strict` FAIL) | — | 929,5 | skip | — / 88,2 / — | 402 (C=4) | 0,0 % | — | — | — | 40,5 W (64,3 W) / 68 °C / 2.405 MHz |
| `spark.cu v7-lossless` (+ 3-Tap EAGLE-3, `262K`, `B=12`) | 39 s | 23/23 (100 %) | 316,1 | **832,7** | 1.332,3 | 73,3 / 129,0 / 164,4 | 738 | 25,0 % | 14,43 s | **2,58 s** | 64,7 % | **37,0 W** (59,8 W) / 67 °C / 2.405 MHz |
| `spark.cu v7-turbo` (2,25 bpw LDLQ + 3-Tap, `262K`, `B=12`) | 44 s | 18/23 (78 %) | 212,0 | 542,3 | 967,0 | **102,7 / 191,4 / 203,9** | 1.646 | 12,5 % | 13,95 s | 2,89 s | 83,1 % | 37,8 W (58,9 W) / 65 °C / 2.405 MHz |
| `nosia-nano v10.1.0` (`270K`, 8 Sess, native) | 40 s | 20/23 (87 %) | 268,0 | 470,4 | 776,6 | 75,0 / 111,5 / 119,9 | 1.340 | 25,0 % | 11,99 s | 2,62 s | 69,8 % | 49,0 W (68,2 W) / 71 °C / 2.398 MHz |

> **Reality-Gate-Ergebnis:** Alle 5 geprüften Kandidaten (`basalt_main_fp8`, `basalt_main_int8`, `sparkcu_v7_lossless`, `sparkcu_v7_turbo`, `nosia_nano_v10`) haben `all_passed=true` (`ctx_64k_edit`, `opencode_multitool`, `ram_check < 88%`). Die Entscheidung fällt eindeutig über `PassRate`, `SolvedTasks/h`, `tok/solved`, `loop_fail_rate` und RAM-Headroom.

---

## 2. Zentrale Erkenntnisse

1. **Basalt `main` (`e32af24`, `fp8`, `high-1024`) ist der klare Sieger:**
   - **+77 %** `SolvedTasks/h` bei `C=8` gegenüber Basalt `v0.10.0` (`1.353,0` vs. `763,7`) und **2,94×** gegenüber `Glimmer 1.5` SGLang (`460,1`).
   - **0,0 % `loop_fail_rate`** (über alle Concurrencies!), **661 tok/solved** (−75 % vs. Glimmer), **16 s Boot**, **54,7 % RAM**, **11,80 s `ctx_64k_edit`** (−35 % vs. `v0.10.0`).
   - Hinweis: `mistral5` in Basalt `main` lehnt `--suffix-draft` ab (nur für andere Architekturen) und erzwingt `--kv-pool on`.
   - `int8` KV brachte keinen Vorteil gegenüber `fp8` KV (`1.208,1` vs. `1.353,0` @ C=8, `696` vs. `661` tok/solved).
   - `low-768` scheiterte an `json_strict` (7/8).

2. **`spark.cu v7-turbo` (2,25 bpw LDLQ) ist der Lehrbuch-Beweis für „tok/s ≠ Tasks/h“:**
   - **Schnellste Roh-`tok/s` im gesamten Test** (`102,7` C=1 / `191,4` C=4 / `203,9` C=8 — **+66 % bei C=1** und **+30 % bei C=8** schneller als Basalt `main`!).
   - Trotzdem **−41 % weniger `SolvedTasks/h` bei C=1** und **−29 % bei C=8** (`967,0` vs. `1.353,0`), **2,5× mehr Token-Verschwendung** (`1.646` vs. `661` tok/solved), **3/3× `json_strict` FAIL**, **2× `diff_gen` `patch_apply_failed`** (18/23 = 78 %), **83,1 % RAM** (nah an der 88-%-Grenze).
   - Ursache: Kombination aus aggressiver 2,25-bpw-Quantisierung (`+47,18 %` PPL / `0,45` KL laut README) und Stock-vs-Blackfrost-Gewichts-Mismatch (`moe_wht64_ldlq_225.bin`).

3. **`spark.cu v7-lossless` (+ 3-Tap EAGLE-3) ist ein sehr starker #2 — mit klarem Zukunftshebel:**
   - **Schlägt Basalt `main` bei Roh-`tok/s` auf jeder Stufe** (`73,3 / 129,0 / 164,4` vs. `62,0 / 119,8 / 157,0`), schneller im `opencode_multitool` (`2,58 s` vs. `4,42 s`), sparsamer (**37,0 W** med / 67 °C) und bei `C=4` sogar knapp vorn (`832,7` vs. `798,3`).
   - Verlor nur deshalb bei `C=1` (`316,1` vs. `360,4`) und `C=8` (`1.332,3` vs. `1.353,0`), weil **kein serverseitiges `thinking_budget=1024`-Cap** gesetzt war (`code_fix`: 3.236 statt 953 Completion-Tokens; `loop_fail_rate` 25 % vs. 0 %).
   - Emittiert nativ `spark_cu_*` **und** `vllm:*`-Prometheus-Counter auf `GET /metrics` sowie per-request `thinking_budget` / `reasoning_effort`.
   - **Hebel:** Sobald `H-20261222-596` per-request `thinking_budget=1024` sendet, ist ein Retest `spark.cu v7-lossless` vs. `Basalt main` lohnenswert (+10–15 % Potenzial).

4. **`nosia-nano v10.1.0` ist klar ausgeschieden:**
   - `20/23` (`json_strict` 3/3× FAIL), `776,6` Tasks/h @ C=8 (fast halb so schnell wie Basalt `main`), `1.340` tok/solved, `49,0 W` med, `69,8 %` RAM, nur 8 Sessions.

---

## 3. Antworten auf die technischen Fragen des Owners

- **Live per-request `effort` (`auto:low|medium|high`) ohne Modell-Reload?**  
  **Ja.** Sowohl **Basalt `main`** als auch **`spark.cu v7`** parsen `reasoning_effort` / `thinking_budget` / Anthropic `output_config.effort` direkt **pro Request** (ohne Container-Neustart). Basis-Karte für Pre/Post-Decision-Routing: **`H-20261222-596`** (`project-harness`, P1, `paused`).
- **Dynamischer Tool-Ratio-Slot-Governor (mehr Slots bei vielen Tool-Calls)?**  
  Als SSOT-Architekturkarte angelegt: **`H-20261222-595`** (`project-harness`, P1, `paused`).
- **`Strata` als Konkurrent zu `Basalt`?**  
  `Basalt` ist der **Blackwell-spezifische Fork** von `Niko1221/Strata` (ca. 2× schneller auf GB10). `Strata`-Releases gibt es nur als `x86_64 AppImage`, nicht ARM64/GB10.
- **GB10-Wattage & Physik (39–51 W vs. 88–91 W):**  
  Beide DGX takten sauber in **`P0 / ~2.400 MHz / 96 % Util / ~90 % CPU idle`** (kein Clock-Latch, kein Throttling). `dgx2` zieht weniger Watt, weil **Mistral-5-Nano (6,7 B aktiv, MXFP4, FP8 KV)** speicherbandbreiten-limitiert ist. `dgx` (`Glimmer 1.5`) ist rechenlimitiert (`DFlash-2 block=16 × 11` Slots + BF16 KV).  
  - **Looped / zusätzliche Rechentiefe:** Freie Tensor-Kapazität lässt sich prinzipiell nutzen, solange Bandbreite nicht überschritten wird — muss aber wie `v7-turbo` streng an `SolvedTasks/h` gemessen werden.
  - **Co-residentes Decision-Model:** Technisch möglich (~55 % RAM frei auf `dgx2`), aber Bandbreiten-Contention mit dem Hauptmodell vermeiden (besser kleines Routing-Modell asynchron/CPU-nah oder dediziert auf kleinerem Slot).

---

## 4. Phase-4 Live-Baseline (`12 vs 12`, vor Shootout, `07:30Z → 08:15Z`)

| Knoten | Setup | OK/Ges | `ok_cards` (~Rate) | `med_s` | `out+reas/ok` | RAM | Temp | Power |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `dgx` (Control) | `Glimmer 1.5` SGLang (12) | 37/37 | 35 (~47/h) | 622,4 s | 1.745 | 89,9 % | 84 °C | 89,9 W |
| `dgx2` (Treatment alt) | Basalt `v0.10.0` (12) | 30/34 (`4×429` nur Restart) | 30 (~40/h) | **303,2 s** (−51 %) | **1.151** (−34 %) | **61,9 %** | **62 °C** | **37,7 W** (−58 %) |

---

## 5. Finale Live-Promotion & Verifikation

- **Container:** `codex-dgx-manager-mistral-5-nano-basalt-main` (`Up 20 s`, Label `io.codex.dgx-manager-engine=basalt-main-e32af24-fp8`)
- **Profil:** `/home/dgx/dgx-model-manager/profiles/start-mistral-5-nano-basalt-main.sh`
- **Smoke-Test:** `POST http://127.0.0.1:18080/v1/chat/completions (model="auto")` → **200 OK**
- **Telemetrie:** `GET http://127.0.0.1:18082/stats` → `up=true, error=null, model="mistral-5-nano-mxfp4", port=18846`
- **CT 20032:** `engines.json` `dgx2.enabled=True, max_slots=12`, Cooldown-Strikes bereinigt, `dispatch.wake` gesetzt
- **Wave 77:** `resolve_dgx_model_info("dgx2-manager/auto") => ('dgx2-manager/mistral-5-nano-mxfp4', 'basalt-main-e32af24-fp8')`
- **Disk `dgx2:/`:** **`249 GiB` frei** (72 % belegt; Floor `>= 100 GiB` deutlich eingehalten)
- **1-Befehl-Rollback:** `mistral-5-nano-mxfp4-v010` (`basalt-0.10.0-mxfp4`) und `muse-glimmer-1.5-30b-nvfp4` bleiben in `registry.json` aktiv + Backup `registry.json.bak-w78-shootout-20261222`.
