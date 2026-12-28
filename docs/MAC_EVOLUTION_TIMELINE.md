# Mac mini M4 (24 GiB) Evolution: Vom `llama-server` zur 100 %-RAM Splash-Engine

**Zeitraum:** `2026-12-14` bis `2026-12-28 10:20 UTC` (**1.318** `exec_host=="mac"`-Runs mit **1.062 OK / 80,6 %**, plus **77** frühe `mac/*`-Runs vom `14.–17.12.` vor Einführung des `exec_host`-Felds; **391** `mac_tps`-Snapshots in `kpi_history.jsonl`)  
**Hardware:** Apple Mac mini M4 (10-Core GPU, **24 GiB Unified Memory**, `120 GB/s` Speicherbandbreite, `iogpu.wired_limit_mb = 20480`)  
**Rolle im Cluster:** Dedizierter Edge-Worker (`plan`, bis `27.12. 12:00Z` auch `review`; keine schweren `change`-Karten)

---

## Executive TL;DR

1. **Engine-Durchbruch (`llama-server` -> `Splash 1.9.1/1.9.2` + DFlash-2):** Auf identischen `Inkling-2-Mini IQ3_S`-Gewichten steigerte `incoai/splash` mit Metal-Kernels & DFlash-2 den Decode von **`6,0–10,9 tok/s`** (`llama-server v1.2.0`) auf **`34,6–49,3 tok/s`** (`8,3×` bei 12,7K Kontext). Mit `Qwen4-35B-A3B-UD-IQ1_M` stabilisierte sich der Mac-Produktivbetrieb auf **`94,2 % OK` (`26.12.`) -> `98,2 % OK` (`27.12.`)** (`222/226`, `w530`-24h-Baseline: **`226/227 = 99,6 %`**).
2. **Concurrency-Grenze (`w486 REVERT`):** Der A/B-Test `max_inflight 2 -> 3` auf `Qwen4-IQ1_M` (`Splash 1.9.2`, `--kv-format nvfp4`) lief zwar `10/10 OK`, drückte den Durchsatz aber auf **`8,25 ok/h`** (`< 9,5`-Schwelle) und verschlechterte die Median-Wall-Time auf **`246,2 s`** (vs. `177–220 s` bei `C=2`) -> sauberer **`REVERT`** auf `C=2`.
3. **100 %-RAM-Residency schlägt 3-Bit-SSD-Spill (`w533 REVERT` vs. `w537 KEEP`):** `Inkling-2-Mini UD-Q3_K_XL` passte nur zu **`57 %`** (`1.759 / 3.072` Experts) ins RAM (`43 %` SSD-Expert-Streaming) und brach unter `C=2` auf **`2,2 tok/s`** ein (`slow_run`-Kill nach `949,7 s`, `0/1 OK`, obwohl DFlash-2 bei `81,8 %` lag -> **`REVERT`**). Die **`9,79 GB`** große **`GSQ-RCO Q2_K_XL`** mit `--expert-file-cache off` hielt alle **`7.594 MiB`** Routed Experts zu **100 % im RAM** (`0 MB` Swap-Delta, `33 %` Free-RAM) und erreichte im Eval **`16/16 = 100 % OK`** bei **`24,3–44,6 tok/s`** (Peak **`60,6 tok/s`**) und **`61,5 %`** DFlash-2-Akzeptanz (vs. `33,2 %` bei `Qwen4-IQ1_M`).
4. **Effort-Wire halbiert Mac-Latenz & senkt Reasoning um `91,2 %` (`w543 KEEP`):** `HARNESS_EFFORT_WIRE=on` + `HARNESS_PASS_STOP_NUDGE=on` senkten auf `GSQ-RCO Q2_K_XL` die Plan-Median-Zeit von **`415,6 s -> 204,8 s`** (`-50,7 %`; bzw. `-52,7 %` ggü. `432,6 s` 2h-PRE-Fenster) und reduzierten die medianen Reasoning-Tokens von **`894 -> 79 tok`** (**`11,3×`** weniger!).
5. **Multimodal & Offload-Nachbeobachtung (`w560` & `w569 KEEP`):** Nach Aktivierung von `w560` (`HARNESS_LOCAL_OFFLOAD_MODES=plan`, `09:14:30Z`) traten **4 Stalls** auf (`5/9 OK`, inkl. `H-20261228-461` mit `1,8 tok/s` + `2× 362–363 s` `out=0`, sowie `H-20261227-802` mit `61k` Total-Tokens um `02:15Z` OK und `361 s` `out=0`-Stall um `09:31Z`). Seit **`10:01:50Z`** läuft **`w569`** (`mmproj-Inkling-2-Mini-BF16.gguf`, `641,8 MB`) mit **`KEEP`-Verdict (`2026-12-28T10:23:43Z`)**: `/v1/models` meldet `"vision": true, "input_modalities": ["text","image","pdf"]`, `swap 2369,9M -> 1178,6M (-1191 MB)`, `free_pct=22 %`, Text-Smoke `24,3–34,6 tok/s` (keine Regression); `ka_vlm_bench` (`reasoning_effort="minimal"`, `01/03/05 @ 1500` + `w579` Re-Run `02/04 @ 3000` tok): **`schema_valid=5/5 (1,00)`**, `mc=1,00`, `points_mae=0,30` (vorher `1,50`), `unsicher=1,00` (vorher `0,60`), `error_type_f1=0,6154` (vorher `0,4211`), `y_coord_mae=160,45` (vorher `320,09`), `wall_s=504,2 s` (`02_german_handwriting` `stop`, `1823` tok, `30,6 tok/s`, `59,6 s`, `pts_mae=0,00`, `err_f1=0,6667`, `unsicher=1,0`; `04_sketch_circuit` `stop`, `1760` tok, `25,9 tok/s`, `68,0 s`, `pts_mae=1,00`, `err_f1=0,4000`, `y_mae=2,00`, `unsicher=1,0`). Caveat: Rohes Handschrift-/Skizzen-OCR (`cer=1,64`, `wer=1,65`) bleibt verrauscht — für wortgetreue Textextraktion mit dediziertem OCR-Modell (z. B. Chandra-OCR / größerem VLM) koppeln.

![Mac mini M4 Evolution Timeline](./images/04_mac_evolution_timeline.png)

---

## 1. Chronologische Modell-, Engine- & Konfigurations-Matrix

| Datum / UTC | Wave / ID | Modell & Quant | Engine | Zentrale Settings / Flags | Multimodal (`--mmproj`) | Ergebnis & Verdict |
|---|---|---|---|---|---|---|
| `2026-12-14` | **M1** | `Inkling-2-Mini-GSQ-RCO-IQ3_S` (`10,64 GiB`) | `llama-server v1.2.0` / `llama-cpp` | `:11436` Proxy -> `:11435`, `32K` ctx | Text-only | Bench `6,0–10,9 tok/s` (`0` Swap @ `v1.2.0` vs. `94.556` Swapouts @ `llama-cpp`); Live `1/3 OK` (`657,8 s`) |
| `2026-12-16..20` | Pre-Tuning | `mac/auto` (frühe `mac`-Phase + Cloud-Mix) | `llama-server` / Routing-Aufbau | `exec_host` ab `17.12. 23:18Z` | Text-only | `16.12.`: `6/36 (16,7 %)`; `18.12.`: `27/63 (42,9 %)`; `20.12.`: `4/18 (22,2 %)` (API-429 / Stalls) |
| `2026-12-21/22` | **M2** Cutover | `Qwen4-35B-A3B-UD-IQ4_XS` -> **`UD-IQ1_M`** (`10,83 GB` + `11 GB` PLE) | **`Splash 1.9.1`** + `DFlash2` | `--max-memory 16G --kv-format nvfp4 --state-format bf16 --max-cache-disk 0 --expert-file-cache on -c 65536` | `--language-only` (Text-only) | Card Suite v3: **`72,2 tok/s`**, `252,8 Cards/h (C=1)`, **`0` Swapouts**; Live `22.12.`: **`16/20 (80,0 %)`**, `med=314,8 s` |
| `2026-12-23..27` | **M3** Steady | `Qwen4-35B-A3B-UD-IQ1_M` + `DFlash2` | **`Splash 1.9.2`** | `--kv-format int8` (pre-w470), `C=2`; ab `27.12. 12Z` nur noch `plan` | `--language-only` (Text-only) | `26.12.`: **`322/342 (94,2 %)`** (`med=354,4 s`); `27.12.`: **`222/226 (98,2 %)`**; `w530`-24h: **`226/227 (99,6 %)`**, `33,2 %` DFlash-2 |
| `12-27 17:23Z` | **M4** `w470` | `Qwen4-35B-A3B-UD-IQ1_M` | `Splash 1.9.2` + `DFlash2` | `--kv-format nvfp4`, `--max-inflight 2`, `max_context 262144` | `--language-only` | **KEEP:** `6/6 (100 %)`, `8,4 ok/h`, `med=167,7 s` (`w470`-Fenster `177,2 s`), `0 MB` Swap-Delta |
| `12-27 20:27Z` | **M5** `w486` | `Qwen4-35B-A3B-UD-IQ1_M` | `Splash 1.9.2` + `DFlash2` | `--kv-format nvfp4`, `--max-inflight 3` (`mac.max_slots=3`) | `--language-only` | **REVERT:** `10/10 OK`, aber `8,25 ok/h` (`< 9,5`), `med=246,2 s` Regression -> zurück auf `C=2` |
| `12-28 04:40Z` | **M6** `w533` | `unsloth/Inkling-2-Mini-GGUF:UD-Q3_K_XL` | `Splash 1.9.2` + `Inkling-DFlash2` | `--kv-format int8 --expert-file-cache on --max-memory 16G` (`57 %` RAM / `43 %` SSD) | `--language-only` | **REVERT:** `0/1 OK`, `slow_run 2,2 tok/s` (`mac_tps 46 -> 4`), `949,7 s` Abbruch trotz `81,8 %` DFlash-2 |
| `12-28 05:32Z` | **M7** `w537` | `ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF:Q2_K_XL` (`9,79 GB`) | `Splash 1.9.2` + `Inkling-DFlash2` (`0,99 GB`) | `--kv-format int8 --expert-file-cache off --max-cache-disk 0` (**`7.594 MiB` = 100 % RAM**) | `--language-only` | **KEEP:** Eval **`16/16 (100 %)`**, **`24,3–44,6 tok/s`** (Peak `60,6`), **`61,5 %` DFlash-2**, `0 MB` Swap-Delta, `33 %` Free-RAM |
| `12-28 06:47Z` | **M8** `w543` | `Inkling-2-Mini-GSQ-RCO-Q2_K_XL` (Cluster-Wide) | `Splash 1.9.2` + Harness Effort-Wire | `HARNESS_EFFORT_WIRE=on` + `HARNESS_PASS_STOP_NUDGE=on` | `--language-only` | **KEEP:** Mac Plan **`9/9 (100 %)`**, **`415,6 -> 204,8 s`** (`-50,7 %`), Reasoning **`894 -> 79 tok` (`-91,2 %`)**, Output `1.516 -> 760` |
| `12-28 09:14Z` | **M9** `w560` | `Inkling-2-Mini-GSQ-RCO-Q2_K_XL` | `Splash 1.9.2` + `w560` Offload | `HARNESS_LOCAL_OFFLOAD_MODES=plan` (bevorzugt freie Mac-Slots) | `--language-only` | **WATCHLIST:** `5/9 OK (55,6 %)` bis `10:20Z`; 4 Stalls (`H-20261228-461` `3×`, `H-20261227-802` `1×`) |
| `12-28 10:02Z` | **M10** `w569` | `Inkling-2-Mini-GSQ-RCO-Q2_K_XL` + `mmproj-BF16` (`641,8 MB`) | `Splash 1.9.2` + `Inkling-DFlash2` | `--language-only` entfernt, **`--mmproj`** aktiv (`+610,2 MiB` Vision Tower) | **Vision aktiv** (`[text, image, pdf]`) | **KEEP (`10:23:43Z`):** `/v1/models` `"vision": true`, `swap 2369,9M -> 1178,6M (-1191 MB)`, `free_pct=22 %`, Text `24,3–34,6 tok/s`; `ka_vlm_bench` (`02/04 @ 3000` in `w579` + `01/03/05 @ 1500`): **`schema_valid=5/5 (1,00)`**, `mc=1,00`, `pts_mae=0,30`, `unsicher=1,00`, `err_f1=0,6154`, `y_mae=160,45`, `wall_s=504,2 s` (`02` `pts_mae=0,00, err_f1=0,6667`; `04` `pts_mae=1,00, err_f1=0,4000, y_mae=2,00`; OCR-Caveat `cer=1,64, wer=1,65`) |

---

## 2. Tages- & Modus-Metriken (`engine_runs.jsonl` & `kpi_history.jsonl`)

### A) Tagesverlauf (`exec_host == "mac"`, `n = 1.318`, plus `14.–17.12.` Pre-Field `mac/*`)

| Datum (UTC) | Runs (`OK / N`) | OK % | Wall-Time Med (s) | Reasoning Med (tok) | Output Med (tok) | Plan (`OK/N`, Med s) | Review (`OK/N`, Med s) | `mac_tps` Med (Min–Max) |
|---|---:|---:|---:|---:|---:|---|---|---|
| `2026-12-14` *(pre)* | `1 / 5` | `20,0 %` | `657,8` | `0` | `2.171` | `1/5` (`657,8 s`) | `0/0` | `—` |
| `2026-12-16` *(pre)* | `6 / 36` | `16,7 %` | `1404,5` | `0` | `360` | `6/36` (`1404,5 s`) | `0/0` | `—` |
| `2026-12-17` *(pre+eh)* | `4 / 39` | `10,3 %` | `812,8` | `0` | `384` | `4/39` (`812,8 s`) | `0/0` | `—` |
| `2026-12-18` | `27 / 63` | `42,9 %` | `424,2` | `0` | `1.165` | `27/63` (`424,2 s`) | `0/0` | `—` |
| `2026-12-19` | `7 / 26` | `26,9 %` | `1079,5` | `0` | `888` | `7/23` (`1079,5 s`) | `0/1` | `—` |
| `2026-12-20` | `4 / 18` | `22,2 %` | `466,6` | `0` | `2.367` | `4/15` (`466,6 s`) | `0/2` | `—` |
| `2026-12-21` | `0 / 2` | `0,0 %` | `—` | `—` | `—` | `0/1` | `0/1` | `—` |
| `2026-12-22` | `16 / 20` | `80,0 %` | `314,8` | `1.596` | `113` | `16/18` (`314,8 s`) | `0/2` | `—` |
| `2026-12-23` | `175 / 267` | `65,5 %` | `404,0` | `921` | `1.187` | `90/119` (`385,9 s`) | `85/148` (`460,6 s`) | `27,1` (`1,9–76,6`) |
| `2026-12-24` | `77 / 97` | `79,4 %` | `179,2` | `849` | `180` | `44/56` (`105,2 s`) | `33/41` (`283,5 s`) | `27,6` (`0,5–76,6`) |
| `2026-12-25` | `135 / 171` | `78,9 %` | `322,6` | `1.514` | `1.553` | `74/91` (`295,1 s`) | `61/80` (`372,1 s`) | `30,6` (`1,2–64,8`) |
| `2026-12-26` | `322 / 342` | `94,2 %` | `354,4` | `2.053` | `1.717` | `203/208` (`324,6 s`) | `119/134` (`379,2 s`) | `19,4` (`0,7–82,5`) |
| `2026-12-27` | `222 / 226` | `98,2 %` | `223,1` | `2.302` | `1.954` | `163/165` (`218,8 s`) | `59/61` (`232,2 s`) | `29,3` (`1,4–87,0`) |
| `2026-12-28` *(bis 10:20Z)* | `77 / 83` | `92,8 %` | `235,0` | `1.134` | `1.706` | `77/83` (`235,0 s`) | `0/0` | `16,5` (`0,4–70,4`) |
| **Gesamt (`exec_host=="mac"`)** | **`1.062 / 1.318`** | **`80,6 %`** | **`296,1`** | **`1.568`** | **`1.596`** | **`705/845` (`83,4 %`, `268,1 s`)** | **`357/470` (`76,0 %`, `348,5 s`)** | **`26,7` (`0,4–87,0`, `N=391`)** |

### B) `Plan` vs. `Review` & Wave-Fenster (`27.–28.12.`)

* **Modus-Trennung (`exec_host == "mac"`):** Im Gesamtschnitt lief `plan` deutlich zuverlässiger und schneller als `review` (**`83,4 % OK` / `268,1 s`** vs. **`76,0 % OK` / `348,5 s`**). Ab `27.12. 12:00 UTC` übernahm der Mac produktiv nur noch `plan`-Karten (`0` Reviews ab `12:00Z` und am `28.12.`).
* **`w537` + `w543` (`28.12.`):** Vor `w543` (`05:32–06:47Z`) lag `Inkling-2 GSQ Q2_K_XL` bei `7/7 OK`, `415,6 s` Wall-Time, **`894`** Reasoning- und **`1.516`** Output-Tokens. Nach `w543` (`06:47–07:38Z`) fiel die Wall-Time auf **`204,8 s` (`-50,7 %`)**, Reasoning auf **`79 tok` (`-91,2 %`)** und Output auf **`760 tok`** (`9/9 OK`).
* **Post-`w560` (`09:14:30–10:20:25Z`):** Nach Aktivierung des Plan-Offloads schlossen **`5/9` (`55,6 %`)** erfolgreich ab (`med=217,0 s`, `r_med=201`, `o_med=743`), während **4 Runs** als `slow_run` abgebrochen wurden (`w537` kumulativ damit **`30/34 = 88,2 % OK`**).

---

## 3. Ehrliche Caveats & Bekannte Telemetrie-Fallen

1. **`w560` Stalls (`H-20261228-461` & `H-20261227-802`):**
   * **`H-20261227-802`** lief am `28.12. 02:15:10Z` (`Qwen4-IQ1_M`) noch mit **`61.436` Total-Tokens (`61k`, `57.952` Cache-Read, `15` Tool-Calls, `280,6 s`)** erfolgreich durch; beim Wiederaufnahme-Versuch nach `w560` (`09:31:12Z`, `resumed=true`) hing derselbe Card-Kontext `361 s` mit **`out=0`** im `slow_run: zero-output wall stall` fest.
   * **`H-20261228-461`** scheiterte nach `w560` dreimal in Folge auf dem Mac: `09:24:04Z` (`slow_run: sustained low gen_tps 1,8 < 8,0 tok/s`, `418,5 s`, `out=580`), `09:47:21Z` (`363 s`, `out=0`) und `10:07:20Z` (`362 s`, `out=0`, bereits während `w569`).
2. **Technisches `status == "ok"` != Fachqualität:**
   * Im Harness bedeutet `ok` lediglich Exit-Code `0` mit `>= 300` Zeichen Ausgabe. Im 48h-Verifier-Audit (`27.12.`) akzeptierte `DGX-2` bei Fremd-Prüfung nur **`28,1 %`** der Mac-`Qwen4-IQ1_M`-Outputs (während Mac sich selbst mit `78,9 %` durchwinkte). Die fachliche Verifier-Güte von `GSQ-RCO Q2_K_XL` nach `w543` muss getrennt im Cross-Review gemessen werden.
3. **`kpi_history.jsonl` `mac_tps` vs. echte Decode-Rate:**
   * `mac_tps` spiegelt gepollte Momentan-/Intervallwerte inklusive Prefill- und Tool-Wartezeiten wider (unter `w537` daher `med=5,2–6,6 tok/s`, Spitzen `25,1–32,1 tok/s`), während `Splash` bei aktiver Generierung unter `C=2` gemessene **`24,3–44,6 tok/s`** (Peak **`60,6 tok/s`**) liefert.
4. **`w569 --mmproj` Status (`KEEP` am `2026-12-28T10:23:43Z`):**
   * Die Umstellung auf Vision-Support (`mmproj-Inkling-2-Mini-BF16.gguf`, `641,8 MB`, `/v1/models` `"vision": true, "input_modalities": ["text","image","pdf"]`) erhielt am `10:23:43Z` das Verdict **`KEEP`**: `swap 2369,9M -> 1178,6M (-1191 MB)`, `free_pct=22 %`, Text-Smoke `24,3–34,6 tok/s` (keine Regression). Im `ka_vlm_bench` (`reasoning_effort="minimal"`, `01/03/05 @ 1500` + `w579` Re-Run `02/04 @ 3000` tok) erreichte das Gesamtergebnis (`5/5` Fälle, `wall_s=504,2 s`): **`schema_valid=5/5 (1,00)`**, `mc_exact_match=1,00`, `points_mae=0,30` (zuvor `1,50`), `unsicher_match=1,00` (zuvor `0,60`), `error_type_f1=0,6154` (zuvor `0,4211`) und `y_coord_mae=160,45` (zuvor `320,09`). Im Einzelnen schlossen `02_german_handwriting` (`finish_reason="stop"`, `1823` tok, `30,6 tok/s`, `59,6 s`, `pts_mae=0,00`, `err_f1=0,6667`, `unsicher=1,0`, `cer=0,7965`, `wer=0,7879`) und `04_sketch_circuit` (`finish_reason="stop"`, `1760` tok, `25,9 tok/s`, `68,0 s`, `pts_mae=1,00`, `err_f1=0,4000`, `y_mae=2,00`, `unsicher=1,0`, `cer=1,6503`, `wer=2,4444`) vollständig ab (neben `05_multiple_choice` `mc=1,00, pts_mae=0,00, err_f1=1,000, y_mae=8,0`, `01_ui_screenshot` `pts_mae=0,00, y_mae=2,0` und `03_math_derivation` `pts_mae=0,50, err_f1=0,800, y_mae=5,5`). Ehrlicher Caveat: Die rohe Handschrift-/Skizzen-OCR-Transkription (`cer=1,64`, `wer=1,65`) bleibt verrauscht — für wortgetreue Textextraktion mit einem dedizierten OCR-Modell (z. B. Chandra-OCR / größerem VLM) kombinieren.
