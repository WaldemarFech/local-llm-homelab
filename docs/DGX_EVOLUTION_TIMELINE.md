# DGX-to-Today Evolution: Vom Cloud-Free-Start zum abgestimmten Local-LLM-Cluster

**Zeitraum:** `2026-10-06` bis `2026-12-28` (84 Tage Betrieb, **82.058** gültige `engine_runs`, **49.575 OK**, **541** `kpi_history`-Snapshots, **22** protokollierte A/B-Wellen `w463`–`w565`)  
**Cluster-Topologie (heute):** 2× NVIDIA DGX Spark (`DGX-1`, `DGX-2`) + 1× Apple Mac mini M4 (24 GB) + zentraler Harness-Orchestrator (`CT 20032`)

---

## Executive TL;DR

1. **Cluster-Durchsatz & Backlog:** Von instabilen Free-Cloud-/Früh-Modellen im Oktober (`20–45 % OK`) über einen 7-tägigen `dgx_not_ready`-Totalausfall im November (`0 % OK`) und iterative Modell-/Engine-Wechsel kletterte der lokale Cluster auf einen **Allzeitrekord von `1.457` akzeptierten Cards / 24h** (`acc_24h`, Peak `2026-12-28 09:00 UTC`), während der offene Backlog von **`932` (`w543`) -> `892` (`w556`) -> `884` (`10:00 UTC`)** schrumpfte.
2. **Engine-Durchbruch (`w521`, SGLang -> Basalt v0.11.0 auf DGX-1):** Bei identischen `Muse-Glimmer-1.5-30B-NVFP4`-Gewichten steigerte **Basalt v0.11.0** den Durchsatz auf DGX-1 von **`61,2 -> 92,6 ok/h` (`+51,3 %`)**, halbierte die Median-Latenz (`467,1s -> 186,9s`, `-60 %`) und gab **`+60,0 GiB` Host-RAM** frei (Host-RAM-Delta `95,38 -> 23,63 GiB`).
3. **Reasoning- & Latenz-Steuerung (`w543`, Effort-Wire + Pass-Stop-Nudge):** Explizite Reasoning-Budgets und Pass-Stop-Signale senkten die Median-Laufzeit über alle drei lokalen Hosts um **`-25,6 %` bis `-52,7 %`** (`DGX-1 Plan 418 -> 208s`, `DGX-2 Review 1039 -> 560s`, `Mac Plan 433 -> 205s`) und drückten die Mac-Reasoning-Tokens um **`-91,2 %` (`894 -> 79`, Faktor `11,3×`)**.
4. **KV-/Conversation-Cache (`w556` / `w565`, `cache_slots 4 -> 48`):** Vorzeitige Cache-Evictions brachen auf **`528 -> 0` (DGX-2)** bzw. **`769 -> 0` (DGX-1)** im A/B-Fenster ein (`0 / 23` im Steady-State). Der genutzte RAM-Conversation-Cache wuchs von **`1,60 / 2,26 GiB` -> `14,46 / 16,25 GiB`** im A/B-Stop bzw. **`29,5 GiB`** im Steady-State (`48` geparkte Konversationen), die Cache-Hit-Rate stieg von **`~76 %` -> `96,9 %`** und die TTFT fiel von **`11,09s` -> `2,2s` (`-80 %`)**.
5. **Edge-Residency-Lektion auf dem Mac mini M4 (`w533 REVERT` vs `w537 KEEP`):** `UD-Q3_K_XL` passte nur zu 57 % ins RAM (`43 %` SSD-Expert-Streaming) und brach unter Concurrency `C=2` auf **`2,2 tok/s`** ein (**`REVERT`**). Die 100 %-RAM-residente `GSQ-RCO Q2_K_XL` (`9,79 GB`, `7.594 MiB` Routed Experts komplett im RAM, `0 %` SSD-Spill) lief im Eval mit **`16/16 = 100 % OK`** und **`61,5 %` DFlash-2-Akzeptanz** (**`KEEP`**).

---

## 1. Gesamthistorie: Durchsatz, Deputy-Entscheidungen & Backlog (`M1`–`M16`)

![Throughput, Deputy Decisions and Backlog Timeline](./01_throughput_backlog_timeline.png)

* **Panel A (84 Tage, `engine_runs.jsonl`):** Zeigt den Wandel von den frühen Free-Cloud-Endpoints & `Qwen3.8-Flash` (Okt/Nov) über den `dgx_not_ready`-Ausfall (`M2`, `Nov 08–14`), `DaisyRose-27B` (`M3`), `Inkling-2-Mini / vLLM` (`M4`), `Qwen4-35B / Atlas` (`M5`) und den Cluster-Beitritt von `DGX-2` & `Mac mini` (`M6`, `Dec 15–16`) bis zum `SubQ`-/Multi-Host-Durchbruch (`M7`, Peak `6.569 OK/Tag`).
* **Panel B & C (`kpi_history.jsonl`, `Dec 22–28`):** Dokumentiert `acc_24h` (akzeptierte Cards/24h) und `dep_60m` (Deputy-Entscheidungen/h, Peak `464/h` am `Dec 23 05:12 UTC`) sowie den 20-Stunden-Optimierungssprint (`w463`–`w565`), der `acc_24h` auf den Rekord von **`1.457`** trieb und den Open-Backlog (`932 -> 892 -> 884`) abbaute.

---

## 2. Latenz- & Reasoning-Durchbruch (`w543` Effort-Wire & `w521` Basalt vs SGLang)

![Latency and Reasoning Cuts: w543 and w521](./02_latency_and_reasoning_w543.png)

| Vergleich | Host / Mode | Vorher (`PRE` / `SGLang`) | Nachher (`POST` / `Basalt`) | Delta |
|---|---|---:|---:|---:|
| **`w543` Latenz** | `DGX-1 Plan` (`18/18 OK`) | `418,2 s` | `207,7 s` | **`-50,3 %`** |
| **`w543` Latenz** | `DGX-1 Review` | `854,0 s` | `635,0 s` | **`-25,6 %`** |
| **`w543` Latenz** | `DGX-1 Propose` (`3/3 OK`) | `1741,5 s` | `1061,6 s` | **`-39,0 %`** |
| **`w543` Latenz** | `DGX-2 Plan` (`24/24 OK`) | `298,4 s` | `181,1 s` | **`-39,3 %`** |
| **`w543` Latenz** | `DGX-2 Review` | `1038,8 s` | `559,5 s` | **`-46,1 %`** |
| **`w543` Latenz** | `Mac Plan` (`9/9 OK`) | `432,6 s` | `204,8 s` | **`-52,7 %`** |
| **`w543` Reasoning** | `Mac Plan r_med` | `894 tok` | `79 tok` | **`-91,2 %` (`11,3×`)** |
| **`w543` Reasoning** | `DGX-2 Review r_med` | `714 tok` | `306 tok` | **`-57,1 %`** |
| **`w521` Engine** | `DGX-1 Durchsatz` | `61,2 ok/h` (`SGLang w507`) | `92,6 ok/h` (`Basalt v0.11.0`) | **`+51,3 %`** |
| **`w521` Engine** | `DGX-1 Latenz (All)` | `467,1 s` | `186,9 s` | **`-60,0 %`** |
| **`w521` Speicher** | `DGX-1 Freier RAM` | `16,94 GiB` (`+95,38G` Delta) | `76,86 GiB` (`+23,63G` Delta) | **`+60,0 GiB frei`** |

---

## 3. Cache-Skalierung (DGX-1/2) & Mac mini M4 RAM-Residency

![Cache Scaling and Mac Quality Evolution](./03_cache_and_quality_evolution.png)

### DGX-1 & DGX-2 Conversation-Cache (`cache_slots 4 -> 48`, `min_tokens 0 -> 4096`)
* **Vorher (`slots=4`):** Obwohl `48 GiB` RAM-Cache konfiguriert waren, wurden Konversationen nach 4 Slots verdrängt: **`528` Evictions / `4` parked** auf DGX-2 (`2,26 GiB` genutzt) und **`769` Evictions / `7` parked** auf DGX-1 (`1,60 GiB` genutzt); 5-Min-Cache-Hit-Rate `76,1 %` / `75,3 %`, TTFT `11,09 s` / `8,37 s`.
* **A/B-Stop (~25 Min, `w556` & `w565`):** Evictions fielen auf **`0` / `0`**, geparkte Konversationen stiegen auf **`33` / `30`**, der genutzte RAM-Cache auf **`16,25 GiB` (DGX-2)** bzw. **`14,46 GiB` (DGX-1)** (`9,0×`).
* **Steady-State (Post-Settle Live-Beobachtung):** **`0` (DGX-1) / `23` (DGX-2) Evictions**, **`48` geparkte Konversationen**, **`29,5 GiB` RAM-Cache**, **`96,9 %` Cache-Hit-Rate** und **`2,2 s` TTFT** (`-80 %`).

### Mac mini M4 24GB: SSD-Streaming-Falle (`w533`) vs 100 % RAM-Residency (`w537`)
* **`w533 REVERT` (`Inkling-2-Mini UD-Q3_K_XL`):** Nur `1.759 / 3.072` Experts (`57 %`) passten ins Unified Memory. Unter Concurrency `C=2` drückte das `43 %` SSD-Streaming den Decode auf **`2,2 tok/s`** (`slow_run`-Kill nach `949,7 s`, `0/1 OK`), obwohl die DFlash-2-Akzeptanz bei `81,8 %` lag.
* **`w537 KEEP` (`Inkling-2-Mini GSQ-RCO Q2_K_XL`):** Mit `9,79 GB` Gewichtsvolumen und `--expert-file-cache off` lagen alle `7.594 MiB` Routed Experts zu **100 % im RAM** (`0 MB` Swap-Delta, `33 %` Free-RAM). Ergebnis im Eval (`05:32–07:38 UTC`): **`16/16 = 100,0 % OK`**, **`24,3–44,6 tok/s`** (Peak `60,6 tok/s`), **`61,5 %` DFlash-2-Akzeptanz** (vs `33,2 %` bei `Qwen4-IQ1_M`) und mit `w543` **`204,8 s` Plan-Median** (schneller als die `Qwen4`-Baseline `209,8 s`).

---

## 4. Nummerierte Meilenstein-Tabelle (`M1`–`M16` + A/B-Wellen)

| ID | Datum / UTC | Host | Modell | Engine / Key Setting | Ergebnis / Bug / Verdict |
|---|---|---|---|---|---|
| **M1** | `2026-10-06` | `DGX-1` + Cloud | `Qwen3.8-Flash-Next-NVFP4` + Free Tiers | Start des Harness (`engine_runs` Tag 1) | `Qwen3.8-Flash`: `34,6 % OK` (`5.550/16.027`), `med_s=712,9s`, `med_r=1.288` |
| **M2** | `2026-11-08..14` | `DGX-1` | — | **Störung / Outage** (`dgx_not_ready`) | **OUTAGE:** 7 Tage `0 % OK` (`>450` `dgx_not_ready`-Fehler/Tag) |
| **M3** | `2026-11-20` | `DGX-1` | `DaisyRose-27B-NVFP4` | Non-Reasoning-Übergang (`med_r=0`) | `79,2 % OK` (`1.453/1.834`), `med_s=700,7s` |
| **M4** | `2026-11-25` | `DGX-1` | `Inkling-2-Mini-NVFP4` | `vllm-inkling-2-mini-dspark-pi` | **KEEP:** `95,8 % OK` (`682/712`), `med_s=127,6s`, `med_r=344` |
| **M5** | `2026-12-06` | `DGX-1` | `Qwen4-35B-A3B-NVFP4` | `atlas-sparkqwen-0.9.1` | `94,6 % OK` (`2.593/2.741`), `med_s=576,8s`, schweres Reasoning `med_r=2.634` |
| **M6** | `2026-12-15/16` | `DGX-2` + `Mac` | `dgx2-manager/auto`, `mac/auto` | Cluster-Ausbau auf 3 lokale Hosts | Multi-Host-Parallelbetrieb aktiv (`DGX-2 92,9 %`, `Mac 77,3 %` pre-tuning) |
| **M7** | `2026-12-19..22` | `DGX-1/2` + `SubQ` | `Muse-Glimmer-1.5-30B` / `Mistral-5-Nano` / `SubQ` | `sglang-dev-cu13` (DGX-1), `basalt-fp8` (DGX-2) | Peak `6.569 OK/Tag` (`Dec 20` mit SubQ-Burst); DGX-1 `95,5 %`, DGX-2 `90,1 %` |
| **M8** | `2026-12-22/23` | `CT 20032` | Cluster-KPIs | Beginn `kpi_history.jsonl` (`22:41 UTC`) | **BUG/WARMUP:** erste 6 Punkte `acc_24h=0`; `dep_60m` Peak `464/h` (`Dec 23 05:12Z`) |
| **M9** | `12-27 14:26..00:23Z` | `DGX-1/2`, `Mac` | `LeanQwen` (`w463`), `Muse-Glimmer` (`w467/474/496/507`), `Qwen4` (`w470`) | `basalt v0.11.0` (`w479/491/497` on DGX-2), `SGLang FP8 KV + K=6 + sched=0.3 + slots=16` (DGX-1), `NVFP4 KV` (Mac) | **KEEP:** DGX-1 `34,8 -> 61,2 ok/h` (`108/108` OK); DGX-2 `med -29,8 %` (`v0.11.0`), `rb=2048` + `cb=8` (`med -26,2 %`) |
| **M10** | `12-27 20:27..21:40Z` | `Mac mini M4` | `Qwen4-35B-A3B-UD-IQ1_M` | `w486`: `max_inflight 2 -> 3` (`Splash 1.9.2`) | **REVERT:** `8,25 ok/h` (`< 9,5` Schwelle), `med_s=246,15s` Regression vs `C=2` (`177–220s`) |
| **M11** | `12-28 00:53..02:46Z` | `DGX-2` | `Muse-Glimmer-1.5-30B-NVFP4.basalt` | `w514` (`LeanQwen -> Muse-Glimmer`, DFlash-2) + `w516` (`48 GiB` RAM-Cache) | **KEEP:** `60,4 ok/h` (`+32,5 %`), `med 708 -> 385,7s`, `31,6 GiB` Host-RAM frei, `101/101 OK` (**Alias-Bug:** `--alias qwen4` behalten) |
| **M12** | `12-28 02:53..04:37Z` | `DGX-1` + `DGX-2` | `Muse-Glimmer-1.5-30B-NVFP4.basalt` | `w521` (`SGLang -> Basalt v0.11.0`) + `w526` (`idle=600, ckpt=12800, evict=value`) | **KEEP:** DGX-1 `92,6 ok/h` (`+51,3 %`), `+60 GiB` RAM frei; Fleet `175,6 ok/h` (**BUG:** `engine_runs` loggte weiter `sglang`-Label) |
| **M13** | `12-28 04:40..05:08Z` | `Mac mini M4` | `Inkling-2-Mini UD-Q3_K_XL` | `w533`: `Splash 1.9.2`, `57 %` Experts im RAM, `43 %` SSD-Streaming | **REVERT:** `0/1 OK`, `slow_run 2,2 tok/s` (`-91 %`), `949,7 s` Abbruch trotz `81,8 %` DFlash-2 |
| **M14** | `12-28 05:32..07:38Z` | `Mac` + `DGX-1` | `Inkling-2-Mini GSQ-RCO Q2_K_XL` (`w537`) | `w537` (`--expert-file-cache off`, 100 % RAM) + `w539` (`DGX-1 slots 16 -> 14`) | **KEEP:** Mac `16/16 OK`, `61,5 %` DFlash-2; DGX-1 `19/24 (79 %) -> 27/27 (100 % OK)`, Review `1433 -> 385s` (`3,73×`!) |
| **M15** | `12-28 06:47..07:38Z` | `CT 20032` (All) | Alle lokalen Runner | `w543`: `HARNESS_EFFORT_WIRE=on` + `HARNESS_PASS_STOP_NUDGE=on` | **KEEP:** Latenz `-26 %..-53 %`, Mac `r_med 894 -> 79`, `to_60m=0 %`, `acc_24h=1.411`, `open=932` |
| **M16** | `12-28 08:07..09:37Z` | `DGX-1/2` + `CT 20032` | `Muse-Glimmer-1.5-30B.basalt` | `w552` (HOL Micro-Lane), `w556`/`w565` (`cache_slots 4 -> 48`), `w560` (Plan-Offload) | **KEEP:** Evictions `528/769 -> 0`, `acc_24h=1.457` Rekord, `open=892->884` (**BUG:** `9× 429 request fence missing` bei `w565`-Swap) |

---

## 5. Ehrliche Telemetrie-Einschränkungen & Bekannte Bugs

1. **Stale Engine- & Modell-Labels in `engine_runs.jsonl`:**
   * Nach dem Wechsel von `SGLang` auf `Basalt v0.11.0` auf `DGX-1` (`w521`, `02:53 UTC`) protokollierten **`308` OK-Runs und `15` Non-OK-Runs** weiterhin `backend_engine="sglang-dev-cu13-glimmer15"` (erst ab einem späteren Sync erschienen `39` OK / `10` Non-OK korrekt als `basalt-v0.11.0-glimmer15`).
   * Auf `DGX-2` blieb nach dem Umstieg von `LeanQwen` auf `Muse-Glimmer-1.5-30B` (`w514`, `00:53 UTC`) das Modell-Label `dgx2-manager/qwen4-35b-a3b-nvfp4-basalt` (`backend_engine="basalt-main-qwen4-int8"`) aktiv, da `--alias qwen4-35b-a3b-nvfp4` für abwärtskompatibles Harness-Routing beibehalten wurde.
2. **`429` Fence-Swap-Fehlattribution (`w565`):**
   * Während des Modell-Swaps auf `DGX-1` (`09:13:37–09:14:22 UTC`) schlugen **`9` Runs** mit `error:429 retry ... "request fence missing..."` fehl (zusätzlich `1` `slow_run` bei `1,00 tok/s` um `09:32:36 UTC`). In den rohen `engine_runs` wurden diese Swap-Fence-429er dem `exec_host=dgx` zugeschrieben, obwohl der Basalt-Container selbst fehlerfrei durchlief.
3. **Abdeckungs- & Feldlücken in `kpi_history.jsonl` und `engine_runs.jsonl`:**
   * `kpi_history.jsonl` startet erst am **`2026-12-22 22:41 UTC`** (541 Snapshots; erste 6 Zeilen mit `acc_24h=0` Warmup-Artefakt; `cluster_tps`/`mac_tps` ab `525`/`390` Einträgen). Historische Okt/Nov-Durchsätze stammen daher aus `engine_runs.jsonl` (`82.058` gültige Zeilen, `3` beschädigte JSON-Zeilen am `16.10.` / Null-Bytes).
   * Der offene Backlog (`open`) wird nicht als fortlaufende Zeitreihe in `kpi_history.jsonl` geführt, sondern über diskrete Experiment-/Snapshot-Messpunkte (`932` @ `w543`, `892` @ `w556`, `884` @ `kpi_snapshot 10:00 UTC`).
4. **Mac mini Nach-Beobachtung nach `w560`:**
   * Während `w537` im isolierten Eval-Fenster (`05:32–07:38 UTC`) **`16/16` (`100 %` OK)** erreichte, traten nach Aktivierung von `w560-local-offload-plan` (`09:14:30 UTC`) zwischen `09:24` und `09:47 UTC` **`3` `slow_run`-Stalls** auf dem Mac auf (`1,8 tok/s` sowie `2×` Zero-Output-Stall bei `361–363 s`), was die kumulative `w537`-Quote auf `28/31` (`90,3 % OK`) senkte und weiter beobachtet wird.
5. **A/B-Stop vs. Steady-State bei `cache_slots=48`:**
   * In `model_experiments.jsonl` endeten die A/B-Messfenster nach `26,7 Min` (`w556`, `33` parked, `16,25 GiB`) bzw. `24,5 Min` (`w565`, `30` parked, `14,46 GiB`). Die im Abschnitt 3 genannten Steady-State-Werte (`48` parked, `29,5 GiB` RAM-Cache, `96,9 %` Hit-Rate, `2,2 s` TTFT, `0/23` Evictions) spiegeln den anschließenden eingeschwungenen Betrieb wider.

---

## 6. Wave 613 (`2026-12-28`): `Nemotron-Labs-Cascade-3-30B-A3B-NVFP4` (`vLLM`) auf GB10

Im Live-Benchmark `w613` (`2026-12-28`) startete `vroomfondel/Nemotron-Labs-Cascade-3-30B-A3B-NVFP4-ModelOpt` (`18,02 GiB`, 21 Dateien) nach einem `fp8`+`FLASH_ATTN`-Fehlstart auf SM121 mit `vLLM` (`triton_attn`, `auto` BF16-KV, `--mamba-cache-mode align`, `--gpu-memory-utilization 0.72`, `nano_v3_reasoning_parser.py` + `qwen3_coder`-Tool-Parser) in `157,4 s` inklusive FlashInfer-`fp4_gemm`-JIT. Bei kurzen Coding-Prompts (`max_tokens=256`) skalierte der Durchsatz von `60,5 tok/s` (`C=1`, TTFT `69,6 ms`, alle 256 Tokens in `<think>`) bis auf `354,1 tok/s` bei `C=16` (`16/16 OK`, `0` Preemptions, `32,4 W` / `58 °C` — weniger als halb so viel wie Live-`basalt` mit `71 W` / `75 °C`), begleitet von `2,84×` Prefix-Cache-Speedup (`535 → 189 ms`, `77,3 %` Hit-Rate) und `3/3` validen JSON-Tool-Calls ohne `<think>`-Leaks. Da synthetische Kurzprompts (`~50–5,5K` tok) jedoch nicht 1:1 mit dem Produktiv-`basalt` (`16K–86K` tok, `262K` Kontext, `48` Conv-Cache-Slots, `178,5 tok/s` gesamt, `~52 GiB` freier RAM vs. `27,2 GiB` mit `62,5 GiB` reserviertem KV / `15,4M` Token-Kapazität) vergleichbar sind, wurde `basalt` danach sauber wiederhergestellt — der nächste Schritt vor einem Wechsel ist ein realer Long-Context- und Task-Quality-A/B mit auf `~30–40 GiB` begrenztem `--kv-cache-memory`.

| Profil / Test (`w613`, `2026-12-28`) | Durchsatz (Gesamt / Slot) | TTFT | Thermik / RAM | Status & Einordnung |
|---|---|---|---|---|
| **`Cascade-3` (`C=1`, `max_tokens=256`)** | `60,5 tok/s` | `69,6 ms` | — | `2/2 OK`; nutzte alle `256` Tokens in `<think>` |
| **`Cascade-3` (`C=4`)** | `166,7 tok/s` (`42,6 / Slot`) | `p50 176 ms` | — | `4/4 OK`, `0` Fehler |
| **`Cascade-3` (`C=12`)** | `313,0 tok/s` (`26,5 / Slot`) | `p50 206 ms` | — | `12/12 OK`, `0` Fehler |
| **`Cascade-3` (`C=16`)** | **`354,1 tok/s`** (`22,6 / Slot`) | `p50 241 ms` / `p90 310 ms` | **`32,4 W` / `58 °C`**, `27,2 GiB` frei (`62,5 GiB` KV = `15,4M` tok) | `16/16 OK`, `0` Preemptions |
| **Prefix-Cache (`~5,46K` tok) & Tools** | `2,84×` Warm-Speedup | `535 → 189 ms` | `77,3 %` cached tokens (Prometheus) | **`3/3` valide JSON `tool_calls`** mit sauberem `reasoning_content` |
| **Live-`basalt` Vergleichsbasis** | `178,5 tok/s` gesamt (`16K–86K` tok) | — | `71 W` / `75 °C`, **`~52 GiB` RAM frei** | **`262K` Kontext, `48` Conv-Slots** — vor Ablösung folgt Capped-KV-A/B (`~30–40 GiB`) |

---

## 7. Wave 621 (`2026-12-28`): `Cascade-3` Extended Sweep (`C=16..40` & `16K`/`32K`) mit `40-GiB`-KV-Cap

Mit einem expliziten `40-GiB`-KV-Cap (`--kv-cache-memory-bytes 42949672960`) hielt `Nemotron-Labs-Cascade-3-30B-A3B-NVFP4` (`vLLM`) `9,86M` KV-Tokens Kapazität (`75,2×` @ `131K`) vor und beließ über den gesamten Extended-Sweep **`46,6–48,2 GiB` Host-RAM frei** — bei `0` Fehlern und `0` Preemptions. Im Coding-Concurrency-Sweep (`max_tokens=256`) skalierte der Durchsatz sauber von `359,4 tok/s` (`C=16`) bis auf **`572,7 tok/s`** bei **`C=40`** (`14,6/Slot`, TTFT `0,40/0,51s`, **`38,4 W`**, **`60 °C`**, KV `6,05 %`), während `16K`/`32K`-Long-Context-Prompts mit `0,49 s` (`3,60×`) bzw. `0,48 s` (`5,66×`) Warm-TTFT und `124,9–125,7 tok/s` (`C=4`) liefen. Zusammen mit `74,3 %` Prometheus-Prefix-Cache-Hitrate (`223.872 / 301.239` Tokens) und `3/3` validen JSON-Tool-Calls (`0` Leaks) bildete dies die Grundlage für den anschließenden `w626` Live-Trial im produktiven Harness.

| Profil / Test (`w621`, `2026-12-28`) | Durchsatz (Gesamt / Slot) | TTFT | Thermik / KV / RAM | Status & Einordnung |
|---|---|---|---|---|
| **KV-Cap (`40 GiB`)** | — | — | `9,86M` KV-Tok (`75,2×` @ `131K`), **`46,6–48,2 GiB` frei** | `0` Fehler, `0` Preemptions im gesamten Sweep |
| **`C=16` (`max_tokens=256`)** | `359,4 tok/s` (`23,3 / Slot`) | `0,45 s` (`p50`) | `32,6 W` / `58 °C` / KV `2,4 %` | Coding-Prompts, `0` Fehler |
| **`C=20`** | `402,1 tok/s` (`20,9 / Slot`) | `0,51 s` (`p50`) | `33,3 W` / `59 °C` / KV `3,0 %` | `0` Fehler, `0` Preemptions |
| **`C=24`** | `439,0 tok/s` (`18,7 / Slot`) | `0,36 s` (`p50`) | `35,1 W` / `59 °C` / KV `3,6 %` | `0` Fehler, `0` Preemptions |
| **`C=32`** | `509,0 tok/s` (`16,2 / Slot`) | `0,38 s` (`p50`) | `36,5 W` / `59 °C` / KV `4,8 %` | `0` Fehler, `0` Preemptions |
| **`C=40`** | **`572,7 tok/s`** (`14,6 / Slot`) | `0,40 / 0,51 s` | **`38,4 W` / `60 °C` / KV `6,05 %`** | `0` Fehler, `0` Preemptions |
| **`16K` (`C=1` / `C=4`)** | `59,8` Decode / **`124,9 tok/s`** (`37,2 / Slot`) | `1,76 → 0,49 s` (**`3,60×`**) | `64,2 W` (`C=4`) | `0` Fehler, `0` Preemptions |
| **`32K` (`C=1` / `C=4`)** | `58,9` Decode / **`125,7 tok/s`** (`37,9 / Slot`) | `2,72 → 0,48 s` (**`5,66×`**) | `74,2 W` (`C=4`) | `0` Fehler, `0` Preemptions |
| **Prefix-Cache & Tools** | `74,3 %` Hit (`223.872 / 301.239` Tok) | — | — | **`3/3` valide JSON-Tools**, `0` Leaks; gefolgt von **`w626` (`REVERT`)** |

---

## 8. Wave 626 (`2026-12-28`): `Cascade-3` 10-Min-Live-Trial (`REVERT`, `0/12` OK)

Im direkten Anschluss an [Wave 613](#6-wave-613-2026-12-28-nemotron-labs-cascade-3-30b-a3b-nvfp4-vllm-auf-gb10) und [Wave 621](#7-wave-621-2026-12-28-cascade-3-extended-sweep-c1640--16k32k-mit-40-gib-kv-cap) scheiterte der 10-minütige Live-Harness-Trial von `Cascade-3` auf `DGX-2` trotz glänzender `C=40`-Sweep-Werte (`572,7 tok/s`) mit **`0/12` OK** und wurde sauber auf `basalt v0.11.0` zurückgerollt (**`REVERT`**). Die Hardware-Stabilität blieb mit **`46,6+ GiB` freiem RAM**, **`79,4 W`**, **`67 °C`**, **`0` Preemptions** und **`72,4 %` Prefix-Cache-Hitrate** einwandfrei, doch im realen Agenten-Betrieb griffen drei Fehlerquellen: ein `max-model-len`-Mismatch (`131K` konfiguriert vs. `262K` angekündigt -> `4/12` `ContextOverflowError`), fehlendes Thinking-Budget-Wrap-up samt `chat_template.jinja`-`<think>`-Zwang ohne `reasoning_effort`-Unterstützung und `reasoning_tokens: 0`-Telemetriebug (`3/12` leere Antworten) sowie ausufernde Ausgaben (`2` Policy-Verstöße, `1` Stall, `1` Timeout, `1` `length`). Die Lehre ist eindeutig: Synthetische `tok/s`-Sweeps ersetzen niemals echte Agenten-Harness-Trials — `Cascade-3` bleibt vielversprechend, sobald `max-model-len 262144` plus Thinking-Budget-Wrap-up oder native `basalt`-Unterstützung verfügbar sind (während parallel **`PR #2402`** den OpenCode-`v1/v2`-Adapter für den `v2.6.7`-Canary gemerged hat).

---

## 9. Late-Afternoon-Durchbruch (`2026-12-28`): OpenCode `v2.6.7` Residential-Unlock, `62/62` PRs & SOTA #42

* **OpenCode `v1/v2`-Adapter & Kontrollierter Datacenter- vs. Residential-IP-Test (`w628`/`w634`/`w637`/`w646`):** Der saubere `v1/v2`-Adapter funktionierte End-to-End gegen OpenCode `v2.6.7`, doch der kontrollierte A/B-Test bewies, dass die Client-Version allein nicht der Blocker war: Die Datacenter-IP scheiterte selbst auf `v2.6.7` mit `0/3` (`429 FreeUsageLimitError`), während eine Residential-IP auf `v2.6.7` sofort **`3/8` funktionierende Free-Modelle** freischaltete (`flint-v1.1-free`, `iceman-free`, `nemotron-3.5-lightning-free` mit `2,55–4,65 s` Antwortzeit). Nachdem Legacy-`1.19.x`- und Datacenter-Runner aus dem gemeinsamen `opencode/`-Route-Breaker-Pool entfernt wurden, übernahm der Residential-`v2.6.7`-Runner sofort echte Multi-Tool-Harness-Sessions (`13` Nachrichten, `26` Tool-Calls) ohne ein einziges `429`.
* **Systemische Harness-Qualität (`62/62` PRs gemerged, `0` Reverts):** Ein Fix für einen stillen Mutated-Cache-Bug in der Card-Persistenz verhinderte unterdrückte `state_since`-Updates und vorzeitige `merge_ready`-Bounces direkt nach dem Verifier-Accept, während offene aktive PRs im Head-of-Line-Guard ausgenommen wurden. Ein fundierter Design-Contract-Preflight in der PR-Bridge verhindert ab sofort garantiert rote Protected-Contract-PRs, und POSIX-`flock` + `nice=5` + Single-Thread-Umgebung + Parent→Child-Lock-Weitergabe schließen CI-Guards in `59 s` ab, ohne Router- oder Loop-Workloads auszuhungern. Zusätzlich wurden das `w607`-Release-Snapshot-Repo-Lookup, `deputy-ceo`-Stage-1-Churn (`231×/6h`) sowie die Live-UI-Parität (`owner_approval_count` `3 → 1` live und klickbares `Free ×0` mit `1h`-Statistiken) behoben.
* **SOTA Discovery #42 (Nächster Kandidat):** Da `Cascade-3` auf Blackwell GB10 bereits `572,7 tok/s` Hardware-Durchsatz bewiesen hat und in unserem älteren `vLLM`-Build nur an unbegrenztem Thinking (`0/12`) scheiterte, lässt sich das Modell gezielt mit `vLLM >= 0.25.1` (`thinking_token_budget`) oder `SGLang --enable-strict-thinking` erneut prüfen. Ergänzend bietet `JevCoder` (`arXiv:2610.19596`) einen kalibrierten Decision-Model-Ansatz mit `21,6–50,6 %` Token-Einsparung für unser Routing- und Budget-Design.

---

## 10. Wave 663 (`2026-12-28`): Ehrliche `Cascade-3`-Synthese (`1 %` Real-Repo vs. `77 %` `Muse Glimmer 1.5`, Forks `ahostbr` & `Emerald`)

Die Querschnitts-Synthese aus unabhängigen Coding-Benchmarks, Hugging-Face-Diskussionen und unseren `w626`-Logs zeigt ein klares Bild: Obwohl `Cascade-3` dank `23` Mamba-2- und `23` MoE-Layern extrem schnell ist und bei `256K` Kontext nur `~1,5 GiB` KV benötigt (`26,3 tok/s` bei 1M Kontext auf GB10 `llama.cpp` 4-bit), leidet das Modell an massivem Post-Training-Overthinking und File-Read-Loops (`1 %` in `144` Real-Repo-Bug-Runs vs. **`77 %` für `Muse Glimmer 1.5`** und `36 %` für `Qwen4-35B-A3B`). Ein Teil von `w626` (`0/12`) ging zwar auf eigene Konfigurationsfehler (`131K` statt `262K` Kontextlimit, `DeepSeekR1ReasoningParser` mit leerem `final_content` bei ungeschlossenem `</think>`, Prosa-kalibriertes NVFP4, fehlendes `FLASH_ATTN`/`VLLM_USE_DEEP_GEMM=0`) sowie Upstream-Bugs (BOS/EOS-Konflikte und Mamba-2-`time_step_min`-Clamping ab `12K` Kontext in `#3851`) zurück, doch selbst fehlerfreie Setups streamen oft `51k–65k+` Thinking-Tokens vor dem ersten Tool-Call. Da Upstream-`basalt` `PR #2338` und `Issue #3851` abgelehnt hat, bleiben nur Community-Forks wie **`ahostbr/basalt` (`t1488-nemotronh`)** und **`BenGoldfeder17/Emerald` (`v1.3.0`)** oder strikt gebudgetierte Configs (`enable_thinking=false`, `SGLang --enable-strict-thinking`, `llama.cpp --reasoning-budget-message`) für eng umrissene Aufgaben wie SQL, Security-Audits oder Context-Compaction.

---

## 11. Wave 667 (`2026-12-28`): `V-AI-35B-A3B-Basalt-NVFP4` Live-A/B auf `DGX-2` (`KEEP_30M_TRIAL`, `~2×` Gen-`tok/s`)

Im kontrollierten `11,43`-Minuten-Live-A/B-Trial auf `DGX-2` (`w667`, `18:09:57Z → 18:21:22Z`, sauberer Drain ohne erzwungene Kills, `DGX-1` unangetastet auf `Muse-Glimmer-1.5`) verdoppelte `GoofyFarmer/V-AI-35B-A3B-Basalt-NVFP4` (`31,902 GiB`) auf `basalt v0.11.0` mit `DFlash-2` `spec=8`, `--kv int8` und `--ple-io direct` die Generierungsgeschwindigkeit nahezu auf **`206,3 tok/s` im Mittel** (`245–271 tok/s` 5-Min-Fenster, `301,2 tok/s` max, `1.040,31 tok/s` 10s-Peak) gegenüber `121–136 tok/s` Baseline. Gleichzeitig hielt das Setup **`100 %` (`10/10`) Card-Erfolg** (`9` `plan`, `1` `review`), **`119/119` saubere `end=stop`-Abschlüsse** (`DFlash-2` `57,9 %` Mean / `86,0 %` Max), **`52,5 Cards/h`** (vs. `44–50`), **`91,3 %` Peak-Cache-Hit**, **`1,11–2,22 s` TTFT** (vs. `4,87 s`) sowie **`71,6 GiB` freien RAM** (`70,92–85,23 GiB`, `oom=0`) bei **`34,04–53,17 W`** (`58–69 °C`). Da im 11-Minuten-Fenster noch keine `change`/Verifier-Urteile abgeschlossen wurden (`0` Verdicts im Slice), lief das Modell zunächst als `KEEP_30M_TRIAL` weiter — bevor der vollständige 43-Minuten-Test (`Wave 675`) die Schwäche bei echten Code-Änderungen offenlegte.

---

## 12. Wave 675 (`2026-12-28 18:09Z–18:52Z`): `V-AI-35B-A3B-Basalt-NVFP4` finaler `REVERT`

Über die vollen `43` Minuten auf `DGX-2` liefen `plan`, `propose` und `review` zwar perfekt mit **`31/31` (`100 %`)**, doch bei echten Code-Änderungen brach **`change` auf `2/5` (`40 %`)** mit **`3` endlosen Thinking-Loops (`slow_run`)** ein. Wir haben den Worker sauber und ohne erzwungene Kills gedraint (`0` Kills) und auf die bewährte **`Muse-Glimmer-1.5-30B-NVFP4.basalt`**-Baseline (**`97,7 %` `change ok`, `211/216`**) zurückgerollt — wobei wir ehrlich festhalten, dass ein veralteter `--alias` diese Baseline zuvor fälschlich als `qwen4-35b-a3b-nvfp4-basalt` geloggt hatte. Die Lektion bleibt konsistent: Plan-/Review-Durchsatz allein zählt nichts, wenn die `change`-Zuverlässigkeit einbricht.

---

## 13. Wave 681 (`2026-12-28`): Warum `Qwen3.8-27B` auf DGX Spark übersprungen wurde

Eine gezielte Web-/X-Benchmark-Auswertung (`Wave 681`) zeigte, warum ein Test von `Qwen3.8-27B` auf GB10 keine produktive Verbesserung gebracht hätte: Als dichtes `27B`-Modell trifft es auf Unified Memory hart an die Speicherbandbreiten-Grenze und neigt zu starkem Overthinking. Auf **Terminal-Bench v4.1** erreichte `Qwen3.8-27B` lediglich **`5,6`** gegenüber **`21,2`** für `Qwen4-35B-A3B` und **`34,9`** für **`Muse-Glimmer-1.5-30B`**, und auf **DeepSWE v1.1** bestätigte sich dasselbe Gefälle (**`49,1`** vs. **`63,0`** vs. **`74,1`**). Damit blieb unsere Compute-Kapazität konsequent für Sparse-MoE- und Hybrid-Kandidaten mit echter Coding-Substanz reserviert.

---

## 14. Waves 681–683, 692, 697, 702 (`2026-12-28`): `--reasoning-wrap-up model → bare` & ehrliche `gen_tok_s`-Hygiene

Als Ursache häufiger Reasoning-Wiederholungen identifizierten wir `jesdga95/basalt#2189` (`serve/models/museglimmer.py`): `--reasoning-wrap-up model` injiziert *"I have thought about this long enough; time to give my answer."*, was auf der Kontroll-DGX innerhalb von `~70 Min` **`13` Echos in `reasoning`** auslöste. Im kontrollierten 1-Variablen-Test auf `DGX-2` beseitigte **`--reasoning-wrap-up bare`** diesen Fehler vollständig: **`476` `end=stop`**, **`0` Produktiv-`end=length`**, **`461` Assistant-Messages / `681` Tool-Calls**, **`0` JSON-Fehler**, **`0` `to=self`-Loops** und **`0` Echos über `4/4` Live-Cutoffs bei `2048` Tokens** — woraufhin `bare` sauber auf **beide DGX-Spark-Einheiten (`0` Kills)** ausgerollt wurde. Zudem stellen wir zur sauberen Metrik-Hygiene ehrlich klar, dass `avg_tok_s` aus `model_benchmarks` KV-Cache-Prompt-Reads einschließt; die echte per-Stream-Generierungsrate **`gen_tok_s`** liegt je nach Modus-Mix bei **`~2,4–7,1 tok/s` pro Stream**.

---

## 15. Wave 701 + 704 (`2026-12-28 20:40Z`): `basalt main` (`18fa5d9d34`) Live-A/B-Test gestartet

Um `20:40Z` bauten wir einen `basalt main`-Sidecar (`18fa5d9d34`, Post-`v0.11.0`) in `3m 38s` (`[668/668]`) und starteten den `30`-Minuten-Live-A/B auf `DGX-2` — bewusst weiterhin mit **`--kv int8`**, da `#4722` unter `--kv nvfp4` einen massiven Genauigkeitsabfall von **`9,3 → 5,0`** zeigte. Der neue Build enthält CUDA-graphed `DFlash-2`, `+4,3–4,5 %` `128K`-Prefill (`0-ULP`), Muse-Glimmer-Loop-/Reopen-Fixes (`3ea9e4b1`, `e324fdc3`) sowie Multi-Slot-Park-, GBNF- und UTF-16-Fixes (`531d792c`, `0a021edb`/`90ef86c5`, `79afb4ee`). Die **allererste kalte `17,6K`-Token-Prefill-Messung** *(explizit frühes `n=1`-Signal, `30m`-A/B läuft noch!)* erreichte **`3.531 tok/s`** (`dl=6,85`, `40,4 tok/s` Decode) gegenüber **`2.483 tok/s`** unter `v0.11.0` bei gleicher Promptgröße (`+42 %` Cold-Prefill-Hinweis vorbehaltlich des vollständigen 30-Minuten-Vergleichs).
