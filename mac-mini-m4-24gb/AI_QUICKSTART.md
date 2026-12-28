# Mac Mini M4 (24 GB) — AI Quickstart & Production Setup Guide

This guide is designed so **either you or your AI coding agent** can reproduce our exact **Mac Mini M4 (24 GB)** production stack in ~10–15 minutes:
- **Engine (`Updated 2026-12-28`, `Wave 690`):** `incoai/splash` **1.9.3** (promoted `2026-12-28 19:42Z` via zero-kill `800/800` drain in `80.5s`, `56s` warmup; adds ANE calibration fix, `<0.1s` prep for `>500` tool calls, encrypted SSD cache, Apple Silicon Metal + DFlash2 speculative decoding + BF16 multimodal `--mmproj`; early smoke `79.6 tok/s` / `5.8 tok/cycle` at `0.2s` TTFT, first live hour `6/6` `100%` at `8.4 gen tok/s` / `5.0 cards/h` vs `1.9.2` `h24` `5.5` / `3.3`, monitoring)
- **Active Champion (`w537` + `w569 KEEP`):** `ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF` (**`Q2_K_XL`**, 9.79 GB, 100% RAM-resident with `--expert-file-cache off --max-cache-disk 0`) + `incoai/Inkling-2-Mini-DFlash2` (0.99 GB) + `mmproj-Inkling-2-Mini-BF16.gguf` (641.8 MB, `["text","image","pdf"]`, `22%` free RAM, `24.3–34.6 tok/s`, `61.5%` DFlash-2 acc)
- **Previous Baseline:** `unsloth/Qwen4-35B-A3B-GGUF` (`UD-IQ1_M`, 10.83 GB + 11 GB SSD-PLE) + `incoai/Qwen4-35B-A3B-DFlash2` (754 MB)
- **Gateway:** `mac_model_manager.py` (3-tier priority queue `owner > mail > background`, single-model fence, optional Bearer API key)
- **Watchdog:** `mac_memory_watchdog.py` (60 s `memory_pressure` + RSS + 3-strike `/health` auto-recovery)

---

## 1. Prerequisites & System Check

```bash
# Check hardware & macOS
sysctl -n hw.memsize                  # Expect 25769803776 (24 GiB)
sysctl iogpu.wired_limit_mb           # Recommended: 20480 (20 GiB)
df -h /System/Volumes/Data            # Need >= 30 GiB free
python3 --version                     # Python 3.11+
which hf || pip install -U huggingface_hub
```

> **Optional (recommended if `iogpu.wired_limit_mb` is lower than 20480):**
> ```bash
> sudo sysctl iogpu.wired_limit_mb=20480
> ```

---

## 2. Install Splash 1.9.3 (or 1.9.2)

Download the macOS ARM64 release tarball of `incoai/splash` **1.9.3** (recommended since `2026-12-28 19:42Z` `w690` for the ANE calibration fix, `<0.1s` >500-tool-call prep, and encrypted SSD cache) into `~/.local/share/jarvis-mail-labeler/research-models/splash-1.9.3/` (or your preferred `MODELS_ROOT`):

```bash
MODELS_ROOT="$HOME/.local/share/jarvis-mail-labeler/research-models"
mkdir -p "$MODELS_ROOT/splash-1.9.3"
# Download & extract splash-1.9.3-arm64-macos26 from incoai/splash releases
# Verify binary works:
SROOT="$MODELS_ROOT/splash-1.9.3/splash-1.9.3-arm64-macos26"
PYTHONPATH="$SROOT" "$SROOT/python/bin/python3" -m install.launcher --help
```

---

## 3. Download Model Weights

### Active Champion: `Inkling-2-Mini GSQ-RCO Q2_K_XL` + `DFlash2` + `mmproj-BF16` (100% RAM, Multimodal)

```bash
MODELS_ROOT="$HOME/.local/share/jarvis-mail-labeler/research-models"

# 1. Draft model (0.99 GB)
hf download incoai/Inkling-2-Mini-DFlash2 \
  --local-dir "$MODELS_ROOT/inkling-2-mini-dflash2"

# 2. 100%-RAM-resident quantized weights (9.79 GB, 7,594 MiB routed experts)
hf download ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF \
  --include "*Q2_K_XL*" \
  --local-dir "$MODELS_ROOT/inkling-2-mini-gsq-rco-q2kxl"

# 3. BF16 Vision Projector (641.8 MB) for image + PDF input modalities
hf download unsloth/Inkling-2-Mini-GGUF \
  "mmproj-Inkling-2-Mini-BF16.gguf" \
  --local-dir "$MODELS_ROOT/inkling-2-mini-gsq-rco-q2kxl"
```

<details>
<summary>Previous Baseline: Qwen4-35B-A3B-UD-IQ1_M + DFlash2 (automated by deploy_qwen4_iq1m_splash.py)</summary>

```bash
MODELS_ROOT="$HOME/.local/share/jarvis-mail-labeler/research-models"

# 1. Draft model (754 MB)
hf download incoai/Qwen4-35B-A3B-DFlash2 \
  --local-dir "$MODELS_ROOT/qwen4-dflash2-original"

# 2. Quantized model weights (10.83 GB) + shared PLE/N-gram table (11 GB)
hf download unsloth/Qwen4-35B-A3B-GGUF \
  "UD-IQ1_M/Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf" \
  "UD-IQ1_M/Qwen4-35B-A3B-UD-IQ1_M-00002-of-00002.gguf" \
  --local-dir "$MODELS_ROOT/qwen4-35b-a3b-ud-iq1-m"
```

</details>

---

## 4. Deploy Manager, Watchdog & LaunchAgents

1. **Generate a fresh API key** (if exposing `:11438` over WireGuard):
   ```bash
   python3 -c "import secrets; print('sk-local-' + secrets.token_hex(24))"
   ```
2. **Run the automated deployer** (`deploy_qwen4_iq1m_splash.py` sets up the LaunchAgents, manager, and watchdog; for the `Inkling-2-Mini GSQ-RCO Q2_K_XL` + `mmproj` champion, update the generated `local.jarvis.mac-worker.plist` model/draft paths, set `--kv-format int8 --expert-file-cache off --max-cache-disk 0`, drop `--language-only`, and pass `--mmproj "$MODELS_ROOT/inkling-2-mini-gsq-rco-q2kxl/mmproj-Inkling-2-Mini-BF16.gguf"`):
   ```bash
   export LOCAL_LLM_API_KEY="sk-local-REPLACE_WITH_YOUR_KEY"
   python3 mac-mini-m4-24gb/scripts/deploy_qwen4_iq1m_splash.py \
     --max-memory 16G \
     --wg-host 10.10.0.3
   ```
3. **Verify E2E:**
   ```bash
   bash mac-mini-m4-24gb/scripts/verify_prod.sh
   ```

Expected output (`Inkling-2-Mini GSQ-RCO Q2_K_XL` + `--mmproj` / `Qwen4` baseline):
- `:11436/health` -> `{"status":"ok"}` (~28 s boot w/ `--mmproj`, ~18 s text-only)
- `:11436/v1/models` -> `"vision": true`, `"input_modalities": ["text", "image", "pdf"]`
- `:11438/status` -> `free_pct: ~22` (`Inkling Q2_K_XL` + `--mmproj`) / `~33` (text-only) / `~36–37` (`Qwen4`)
- Text smoke test -> `24.3–34.6 tok/s` (`Inkling Q2_K_XL` + `--mmproj`, `0 MB` extra swap) or `~72 tok/s` (`Qwen4` mail JSON) / `~94 tok/s` (`Qwen4` tool call)

---

## 5. Settings & Tuning Reference ("Where do I change X?")

| Setting | File / Location | Default / Winner Value | Effect |
|---|---|---|---|
| **Max GPU/Unified Memory** | `local.jarvis.mac-worker.plist` (`--max-memory`) | `16G` | Leaves `~30–37%` system RAM free on 24 GB Macs so macOS & RustDesk never stall |
| **Parallel Requests (Engine)** | `local.jarvis.mac-worker.plist` (`--max-concurrent-requests`) | `4` | Splash boots with full 4-slot capacity; use Manager `/manager/control` to throttle live without restarting |
| **Parallel Requests (Manager, live-throttlable)** | `mac-model-manager` (`--max-inflight` / `POST /manager/control`) | `2` (start `2`, scale `1..4`) | Start at `2`, scale up to `3`–`4` live via `POST /manager/control` (`{"action":"set_max_inflight","max_inflight":3}`) while watching `free_pct` & `tok/s` |
| **Context Window** | `local.jarvis.mac-worker.plist` (`--max-context`) | `262144` (256K) | Overprovisioned like Proxmox LXC RAM: Splash shares a dynamic `nvfp4` KV pool inside `--max-memory 16G` (idle stays ~37% free RAM), so long sessions can reach 128K–256K before `/compact` without starving other slots |
| **KV Cache Format** | `local.jarvis.mac-worker.plist` (`--kv-format`) | `int8` (`Inkling Q2_K_XL`) / `nvfp4` (`Qwen4`) | Cuts KV memory footprint vs FP16/BF16 with minimal quality impact |
| **Expert Residency** | `local.jarvis.mac-worker.plist` (`--expert-file-cache`) | `off` (`Inkling Q2_K_XL`) | Keeps all `7,594 MiB` routed experts 100% in Unified Memory (`0%` SSD spill) |
| **Multimodal Projector** | `local.jarvis.mac-worker.plist` (`--mmproj`) | `mmproj-Inkling-2-Mini-BF16.gguf` (`641.8 MB`) | Enables `["text","image","pdf"]` in `/v1/models` (`w569 KEEP`, `22%` free RAM); omit `--language-only` |
| **Disk Cache** | `local.jarvis.mac-worker.plist` (`--max-cache-disk`) | `0` | Prevents unnecessary SSD writes (`0 MB` swap Δ) |
| **API Key** | `local.jarvis.mac-model-manager.plist` (`LOCAL_LLM_API_KEY` env) | Optional | Requires `Authorization: Bearer <key>` on `/v1/*`; `/health` stays open locally |
| **Watchdog Free-RAM Floor** | `local.jarvis.mac-memory-watchdog.plist` (`--min-free-pct`) | `8` | Restarts worker via `launchctl kickstart -k` if free RAM drops below 8% |
| **Watchdog RSS Cap** | `local.jarvis.mac-memory-watchdog.plist` (`--max-rss-gib`) | `19.5` | Hard RSS safety ceiling across `llama-server`, `engine/splash`, and `omlx` |

---

## 6. Live Slot Throttling (No Restart Required)

Keep Splash running with `--max-concurrent-requests 4` and dial `max_inflight` up or down **at runtime** via `POST /manager/control` while watching `free_pct` and throughput:

```bash
# Scale up to 3 parallel slots (no engine restart!)
curl -sS -X POST http://127.0.0.1:11438/manager/control \
  -H "Authorization: Bearer sk-local-REPLACE_WITH_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"action":"set_max_inflight","max_inflight":3}'

# Throttle back to 1 slot if memory gets tight
curl -sS -X POST http://127.0.0.1:11438/manager/control \
  -H "Authorization: Bearer sk-local-REPLACE_WITH_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"action":"set_max_inflight","max_inflight":1}'
```

## 7. Quick Rollback / Stop Commands

```bash
# Stop services
for lbl in local.jarvis.mac-memory-watchdog local.jarvis.mac-model-manager local.jarvis.mac-worker; do
  launchctl bootout "gui/$(id -u)/$lbl" 2>/dev/null || true
done

# Tail live logs
tail -f /tmp/jarvis-mac-worker.log /tmp/mac-model-manager.log /tmp/mac-memory-watchdog.log
```
