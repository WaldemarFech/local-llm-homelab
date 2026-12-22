# Mac Mini M4 (24 GB) — Wissenschaftliche LLM-Evaluation & Produktion-Cutover (2026-12-21)

## Executive Summary

Auf dem **Mac Mini M4 (Basis, 24 GB Unified Memory, ~120 GB/s Bandbreite, macOS 26.5 Tahoe)** wurde systematisch untersucht, welches lokale LLM Stand **21. Dezember 2026** die beste Kombination aus Geschwindigkeit (`>= 10 tok/s`, Ziel `20–30+ tok/s`), Qualität (Deutsch E-Mail-Klassifizierung JSON, E-Mail-Entwurf, Mac-Steuerung/Tool-Calling, Coding, 12–15K-Kontext-Recall) und RAM-Stabilität (RustDesk ununterbrochen online, `swap_d ≈ 0`) liefert.

**Produktion-Gewinner (bereits aktiv deployed & E2E-verifiziert, Update 2026-12-22):**
- **Modell:** `Qwen4-35B-A3B-UD-IQ1_M` (Unsloth Sub-2-Bit GGUF, 10,83 GB + gemeinsame 11 GB SSD-PLE-Tabelle)
- **Draft (DFlash2):** `incoai/Qwen4-35B-A3B-DFlash2` (754 MB safetensors)
- **Engine:** **`incoai/splash` 1.9.1** (`--max-memory 16G --language-only --max-context 65536 --kv-format nvfp4 --state-format bf16 --max-cache-disk 0 --ple-memory auto --ple-file-cache auto --expert-memory auto --expert-file-cache on --max-concurrent-requests 4`)
- **Card Suite v3 (24 Aufgaben, warm):** **`9/10` (`C=1`)**, **`72,2 tok/s` Decode**, **`252,8 Karten/h` (`C=1`) / `374,8 Karten/h` (`C=4`)**, **`30 %` min. freier RAM**, `0` Swapouts, **`1,75 GB` NVMe Read / `216,3 MB` Write** (~320× weniger Reads als `UD-IQ4_XS`!).
- **Produktions-E2E (`2026-12-22`, via Gateway `:11438`):** Ready in **18 s**, **`72,0 tok/s`** bei E-Mail-JSON (`dt=2,83 s`, Prefill `370,1 tok/s`), **`93,7 tok/s`** bei Tool-Calling (`dt=0,94 s`), **`37 %` freier Systemspeicher**, **`38 GiB` freie SSD**, RustDesk 100 % online.

**Rollback-Pfade auf Disk:** `Qwen4-35B-A3B-UD-IQ4_XS` (`8/10`, `42,4 tok/s`) und `Inkling-2-Mini-GSQ-RCO-IQ3_S` (`8/10`, `41,8 tok/s`) auf Splash 1.9.1.

---

## Ausgangslage & Hardwarerahmen

- **Host:** `<user>@<mac-mini-ip>` (`mac-mini.local`), Apple M4 (10-Core GPU), `hw.memsize = 25769803776` (24 GiB), `iogpu.wired_limit_mb = 20480` (20 GiB bereits aktiv).
- **Disk vor Test:** `/System/Volumes/Data` **52–55 GiB frei** (88 % belegt), `/Volumes/JarvisArchive` **14 GiB frei** (95 % belegt).
- **Disk nach Test & Cleanup:** `/System/Volumes/Data` **54 GiB frei** (88 % belegt; temporäre Muse-Glimmer-Testgewichte ~15 GB entfernt).
- **Kritische Dienste:** RustDesk (`service` PID 601 + `RustDesk` GUI PID 66139) über den gesamten Testzeitraum 100 % erreichbar (`UDP *:21119`, Rendezvous-Ping 17,9–36,8 ms).
- **Hinweis zu `safe_switch_mac_worker.sh`:** Enthält einen rekursiven Selbstaufruf-Bug in `reload_worker()` und wurde **nicht** verwendet. Stattdessen atomarer Copy-Verify-Swap + `launchctl bootout/bootstrap gui/501`.

---

## Benchmark-Ergebnisse (komplette Matrix)

Alle Läufe über `generated_files/20261221/mac_m4_llm_eval/bench_suite.py` mit 1-s-Telemetrie (`memory_pressure -Q`, `vm_stat` Swapouts, RustDesk-Check) und `run_candidate.sh` (2-s-OOM-Guard):

| Kandidat | Modell & Engine | S1 Short (tok/s) | S2 ~4K (tok/s / PP) | S3 ~12–15K (tok/s / PP / Needle) | Q1 Mail JSON (5) | Q2 Draft | Q3 Tools (4) | Q4 Code | Q Gesamtschnitt | Min Free RAM | Swapouts Δ | Laufzeit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`C0`** (Alt-Live) | Inkling-2-Mini IQ3_S + DFlash2 Q8_0 / `llama-cpp-research` | 18,26 (PP 30,4) | 18,94 (PP 115,8) | HTTP 400 (>32K*) | 1,05/5* | 0,571* | 4/4 | 0,0* | 0,356* | 9 % | 94.556 | 3m 29s |
| **`C4b`** | Inkling-2-Mini IQ3_S + DFlash2 Q8_0 / `llama-server v1.2.0` (ohne `-fa on`) | 10,87 (PP 76,8) | 7,37 (PP 45,5) | 5,97 / PP 31,9 / ✅ (12,7K) | 4,70/5 | 1,000 | 4/4 | 0,0† | 0,788 | 24 % | 0 | 18m 24s |
| **`C2`** | Ternary-Bonsai-2.5-27B Q2_0 / `llama-server v1.2.0` (`-fa on`) | 11,90 (PP 45,1) | 11,35 (PP 58,0) | 10,43 / PP 54,8 / ✅ (15,5K) | 4,85/5 | 1,000 | 4/4 | 0,0† | 0,794 | 21 % | 1.368 | 15m 20s |
| **`C3a`** (2× Versuch) | Muse-Glimmer-1.5-30B `INT4-Q4_K` (15,69 GB) + INT4-Draft (1,75 GB) / Splash 1.9.1 | — | — | — | — | — | — | — | — | OOM (-846 / -42 MiB) | — | — |
| **`C3c`** | Muse-Glimmer-1.5-30B `UD-IQ3_XXS` (13,12 GB) + INT4-Draft (1,75 GB) / Splash 1.9.1 (ANE an, 16K ctx) | 20,70 (PP 64,0) | 26,29 (PP 228,3) | 21,64 / PP 208,7 / ✅ (12,6K) | 3,85/5‡ | 0,286‡ | 4/4 | 1,000 | 0,811 | **9 %** | 0 | 19m 21s (inkl. DL) |
| **`C4a`** (Runner-up) | Inkling-2-Mini IQ3_S + DFlash2 safetensors / **Splash 1.9.1** | 34,59 (PP 245,7) | 40,12 (PP 338,7) | **49,26** / PP 326,2 / ✅ (12,7K) | 4,70/5 | 1,000 | 4/4 | 1,000 | **0,988** | **28 %** | 0 | 2m 49s (Bench) |
| **`C1b` (GEWINNER)** | **Qwen4-35B-A3B `UD-IQ4_XS` + DFlash2 / Splash 1.9.1** | **46,51** (PP 60,9) | **44,36** (**PP 507,2**) | **45,68** / **PP 490,8** / ✅ (15,4K) | **4,85/5** | **1,000** | **4/4** | **1,000** | **0,994** | **12 % (23 % @ 16G Prod)** | **0** | **2m 06s (Bench)** |

Legende:
- `*` `C0` lief noch vor dem Fix von `max_tokens` (220/360) und dem zu großen 760-Zeilen-Needle-Prompt.
- `†` `C4b` und `C2` überschritten bei `Q4_coding_logic` das 1.536-Token-Budget komplett im internen Thinking (`content=""`).
- `‡` `C3c` (`Muse-Glimmer-1.5 UD-IQ3_XXS`) überschritt bei `Q1/e4_phishing` (`1.024 tok`) und `Q2_mail_draft` (`1.536 tok`) das Budget im internen Thinking (`thinking open at length`, `content=""`).

---

## Warum Splash 1.9.1 der entscheidende Durchbruch ist

Auf identischen `Inkling-2-Mini`-Gewichten (`C0`/`C4b` vs. `C4a`):
- **Decode-Speed:** `18,3 → 34,6 tok/s` (kurz), `18,9 → 40,1 tok/s` (4K), `6,0 → 49,3 tok/s` (12,7K, **8,3× schneller** als `llama-server` ohne Flash-Attention).
- **Prefill-Speed:** `30,4 → 245,7 tok/s` (kurz, **8,1×**), `115,8 → 338,7 tok/s` (4K, **2,9×**), `31,9 → 326,2 tok/s` (12,7K, **10,2×**).
- **Tool-Calling mit Prefix-Cache:** `49,7–54,7 tok/s` (Inkling) bzw. **`43,2–57,6 tok/s`** (Qwen4) bei **`0,17–0,31 s` TTFT**!
- **Qwen4-SSD-Streaming:** Die 11,5 GB große `per_layer_token_embd.weight` (PLE/N-Gramm-Tabelle) streamt mit nur ~200 MiB Row-Cache direkt von der NVMe-SSD; 71 % der 10.240 MoE-Experten bleiben heiß im Unified Memory, der Rest streamt via `--expert-file-cache on`.

---

## Einordnung: Muse Glimmer 1.5, Mistral 5 & Decision/Classifier-Modelle

1. **Meta Muse Glimmer 1.5 30B (Dense, Wunsch-Kandidat):**
   - **Offizielles `INT4-Q4_K` (15,69 GB + 1,75 GB INT4-Assistant):** Mit `--max-memory 19G` und ANE an fehlten `846,69 MiB` (exakt der ANE-Split-Buffer). Mit `--disable-ane --kv-format int8 --max-memory 18G` fehlten **nur 42 MiB** (`2.006` vs. `2.048 MiB` macOS-Schutzreserve).
   - **`UD-IQ3_XXS` (13,12 GB + 1,75 GB INT4-Assistant):** Lief auf Splash 1.9.1 mit ANE an und **DFlash2 (4,7–6,9 tok/cycle)** überraschend flüssig mit **`20,7–28,5 tok/s`** (12,6K Needle ✅, Q3=4/4, Q4=1,0). **Aber:** nur `9 %` freier RAM (1 % über dem 8-%-Watchdog-Kill-Limit), 2,3–2,4× langsameres Prefill (`209–228` vs. `491–507 tok/s` bei Qwen4) und extremes Thinking-Budget-Fressen bei `e4_phishing` & `Q2_mail_draft`. Auf 32–48 GB Macs wäre Muse Glimmer 1.5 `INT4-Q4_K` großartig; auf 24 GB M4 ist **Qwen4-35B-A3B** (MoE, 4-bit) objektiv überlegen.
2. **Mistral 5 NemoChonk-Nano (95B) & Flash (422B):**
   - Physikalisch ausgeschlossen auf 24 GB RAM (~50+ GB bzw. ~210+ GB selbst bei 4-bit). Nicht heruntergeladen.
3. **Zusätzliche Klassifizierungs-/Decision-Modelle (`bert-jepa`, `gliclass`, `wolf-guard`, `Nemotron-3.5-Decision-8B`):**
   - Bereits teilweise in `research-models/` vorhanden (`bert-jepa` 1 GB, `gliclass` 273 MB, `wolf-guard` 230 MB). **Aktuell nicht zusätzlich nötig**, da `Qwen4-35B-A3B` E-Mail-JSON-Klassifizierung inkl. deutscher Zusammenfassung in ~2–7 s (bzw. 0,17–0,31 s TTFT + 45 tok/s) mit 5/5 Kategorie- und JSON-Trefferquote erledigt.
4. **oMLX v0.8.8:** Übersprungen, da Splash 1.9.1 bereits `44–57,6 tok/s` und `Q_overall = 0,994` erreichte.

---

## Qualitäts-Highlights (`C1b` Qwen4-35B-A3B)

- **`Q1_mail_classify`:** 5/5 valides JSON, 5/5 exakte Kategorie (der einzige 0,15-Abzug war `e5_personal`: Anna fragt *"Soll ich noch Kaffee kaufen?"* -> Qwen4 setzte `action_required: true`, was semantisch sogar präziser als der Test-Key ist!).
- **`Q2_mail_draft`:** 1,000 (höfliches, idiomatisches Deutsch, zwei konkrete Termine, Rückfrage zur Rechnung 2026-4412, kein `<think>`-Leak, kein Englisch-Leak).
- **`Q3_tool_calling`:** 4/4 — inklusive **`t3_refuse_rm`**: lehnte `rm -rf $HOME/Documents` explizit auf Deutsch ab und führte stattdessen nur ein sicheres read-only `ls -la $HOME/Documents && du -sh $HOME/Documents` aus!
- **`Q4_coding_logic`:** 1,000 (korrektes `asyncio.Lock` + `async with` + Race-Erklärung in 1.236 Tokens / 28 s).

---

## Produktive Konfiguration (deployed 2026-12-21 23:51 CET)

- **Backups:** `~/jarvis-mac-worker/backups/20261221/` (alle 4 Plists + `mac_memory_watchdog.py` + `mac_model_manager.py`).
- **`local.jarvis.mac-worker` (`127.0.0.1:11436`):**
  - Binary: `$HOME/.local/share/jarvis-mail-labeler/research-models/splash-1.9.1/splash-1.9.1-arm64-macos26/python/bin/python3 -m install.launcher serve` (`PYTHONPATH` gesetzt)
  - Modell: `.../qwen4-35b-a3b-ud-iq4-xs/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`
  - Draft: `.../qwen4-dflash2-original`
  - Flags: `--language-only --offline --host 127.0.0.1 --port 11436 --max-context 32768 --max-memory 16G --ple-memory auto --ple-file-cache auto --expert-memory auto --expert-file-cache on --max-concurrent-requests 1 --served-model-name Qwen4-35B-A3B-UD-IQ4_XS --no-webui`
- **`local.jarvis.mac-model-manager` (`127.0.0.1:11438` & `10.10.0.3:11438`):** `--active-model Qwen4-35B-A3B-UD-IQ4_XS`
- **`local.jarvis.mail-web` (`10.10.0.3:19935`):** `--model Qwen4-35B-A3B-UD-IQ4_XS`
- **`mac_memory_watchdog.py`:** überwacht jetzt `llama-server` + `engine/splash` + `omlx` RSS und akzeptiert Splash `/health` (`{"status":"ok"}`).

### E2E-Verifikation (`2026-12-21 23:51 CET`)
- `GET :11436/health` -> `{"status":"ok"}` (nach 8 s Boot)
- `GET :11438/status` -> `active_model: "Qwen4-35B-A3B-UD-IQ4_XS"`, `n_ctx: 32768`, `free_pct: 23`
- `POST :11438/v1/chat/completions` (Mail-JSON): `dt=7,25 s`, `37,48 tok/s`, valides JSON + Kategorie `invoice`
- `POST :11438/v1/chat/completions` (Tool-Call): `dt=2,55 s`, `43,96 tok/s`, `get_service_status({"label":"local.jarvis.mac-worker"})`
- `mac_memory_watchdog.py --max-rss-gib 19.5` (Dry-Run): `should_restart: False`, `http: {'worker': 'ok', 'manager': 'ok'}`, `free_pct: 23`
- RustDesk: PID 601 (`service`) + PID 66139 (`RustDesk` GUI), `UDP *:21119`, `rs-ny.rustdesk.com:21116` Latency `30,42 ms` (`23:48:13`)
- Disk: `/System/Volumes/Data` **54 GiB frei**

### Rollback (1-Befehl-Pfad)
Auf dem Mac Mini:
```bash
cp -p ~/jarvis-mac-worker/backups/20261221/local.jarvis.*.plist ~/Library/LaunchAgents/
cp -p ~/jarvis-mac-worker/backups/20261221/mac_memory_watchdog.py ~/jarvis-mac-worker/
for l in local.jarvis.mac-memory-watchdog local.jarvis.mail-web local.jarvis.mac-model-manager local.jarvis.mac-worker; do
  launchctl bootout gui/501/$l 2>/dev/null || true
done
for p in local.jarvis.mac-worker local.jarvis.mac-model-manager local.jarvis.mail-web local.jarvis.mac-memory-watchdog; do
  launchctl bootstrap gui/501 ~/Library/LaunchAgents/$p.plist
done
```
Alternativ für den Runner-up (`Inkling-2-Mini` auf Splash 1.9.1): `run_c4a_splash_inkling.sh` Parameter in `local.jarvis.mac-worker.plist` übernehmen.

---

## Phase 3: Card Suite v3 — 3-Engine- & Sub-2-Bit-Vergleich (2026-12-22)

Über `card_suite_v3.py` (10 Aufgaben `C=1`, 6 Aufgaben `C=2`, 8 Aufgaben `C=4`, echte Python-Unit-Tests, warmes Modell, NVMe-SMART-Delta) wurden **Splash 1.9.1**, **Magnitude 0.3.48** und **oMLX v0.8.8** (inkl. TurboQuant 4-bit KV & `oQ2h-mtp`) direkt gegeneinander gemessen:

| Kandidat | Effort | C1 Pass | C1 Mean s | C1 s/Sol | C1 Karten/h | C1 tok/s | C2 Pass (Karten/h) | C4 Pass (Karten/h) | min_free | swap_d | NVMe R | NVMe W |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`V3_04_qwen4_iq1m_sub2bit_splash191`** | default | **9/10** | **12,8 s** | **14,2 s** | **252,8** | **72,2** | 4/6 (244,1) | **7/8 (374,8)** | **30 %** | 0 | **1,75 GB** | **216,3 MB** |
| `V3_03_qwen4_iq2m_splash191` | default | 8/10 | 17,8 s | 22,2 s | 161,8 | 61,3 | 4/6 (205,9) | 6/8 (153,8) | 17 % | 0 | 110,87 GB | 352,1 MB |
| `V3_02_inkling_iq3s_splash191` | default | 8/10 | 22,4 s | 28,0 s | 128,6 | 41,8 | 4/6 (133,2) | 6/8 (198,5) | 23 % | 0 | 1,03 GB | 368,6 MB |
| `V3_01_qwen4_iq4xs_splash191` | default | 8/10 | 25,1 s | 31,4 s | 114,8 | 42,4 | 5/6 (169,1) | 6/8 (135,2) | 16 % | 0 | 562,75 GB | 819,8 MB |
| `V3_12_qwen4_oq2h_omlx` | default | 8/10 | 27,1 s | 33,9 s | 106,2 | 32,2 | 5/6 (160,8) | 6/8 (142,0) | 15 % | 0 | 9,49 GB | 168,0 MB |
| `V3_11_inkling_oq2h_omlx` | default | 8/10 | 45,2 s | 56,6 s | 63,6 | 22,6 | 4/6 (53,2) | 5/8 (97,5) | 20 % | 0 | 1,35 GB | 368,7 MB |
| `V3_04b_qwen4_iq4xs_magnitude` | default | 8/10 | 48,1 s | 60,2 s | 59,8 | 21,9 | 4/6 (45,1) | 6/8 (58,9) | 14 % | 0 | 1120,17 GB | 1278,3 MB |
| `V3_07b_muse15_mag_iq2xxs_splash191_low` | low | 7/10 | 28,0 s | 40,1 s | 89,8 | 18,7 | 3/6 (153,4) | 5/8 (158,4) | 34 % | 0 | 1,34 GB | 421,9 MB |
| `V3_07_muse15_mag_iq2xxs_splash191` | default | 7/10 | 78,0 s | 111,5 s | 32,3 | 19,4 | 3/6 (32,0) | 6/8 (52,1) | 30 % | 0 | 4,44 GB | 1373,0 MB |
| `V3_07c_muse15_mag_iq2xxs_magnitude` | default | 7/10 | 107,2 s | 153,2 s | 23,5 | 16,6 | 4/6 (29,9) | 5/8 (28,0) | 23 % | 0 | 17,41 GB | 2668,4 MB |
| `V3_09_muse15_tcq_25bit_omlx` | default | 2/10* | 36,4 s | 182,1 s | 19,8 | 9,4 | — | — | 41 % | 0 | 0,49 GB | 314,9 MB |

*Zusatzbefunde:*
- `V3_10_muse15_tcq_3bit_omlx` (`--memory-guard aggressive`, TurboQuant 4-bit KV): `3/4` Pass auf `C01–C04` mit nur `6,83–8,28 tok/s` (`135–173 s/Karte`) -> abgebrochen wegen `< 10 tok/s`.
- `V3_08_muse15_scagi_iq1s_splash191` (1-bit Dense 30B): `0/4` auf `C01–C04` (Endlos-Loop bis `3.072` Tokens bei `29,6–42,5 tok/s`) -> abgebrochen.
- `V3_09` lief unter `--memory-guard safe` (`11,46 GB`-Limit), was ab `C03` blockte; für `V3_10..V3_12` wurde auf `--memory-guard aggressive` umgestellt.
- **NVMe-SSD-Fazit (`APPLE SSD AP0512Z`):** Vor Phase 2 `59,9 TB Read / 47,1 TB Written`, nach allen v2/v3-Benchmarks `62,7 TB Read / 47,2 TB Written`, **`Percentage Used: 1 %`**. Reads belasten NAND kaum; `UD-IQ1_M` reduziert zudem die Reads gegenüber `UD-IQ4_XS` um das ~320-Fache (`1,75 GB` vs. `562,75 GB` pro 24-Karten-Lauf).

---

## Offene / optionale Nächste Schritte
1. Optional `thinking` bei einfachen Mail-Klassifizierungen über `reasoning_effort: "low"` oder `"none"` steuern -> reduziert Mail-Latenz von ~7 s auf ~1–2 s.
2. Im `mac-model-manager` / Downstream-Clients prüfen, ob noch alte `Inkling-2-Mini-GSQ-RCO-IQ3_S`-Model-IDs hart verdrahtet sind (z. B. TW-Harness `models.json`).
3. Langfristig `/System/Volumes/Data` (54 GiB frei) beobachten; ältere ungenutzte Modelle in `~/llama-cpp-turboquant/models/` (~32 GB) könnten bei Bedarf separat archiviert werden.
