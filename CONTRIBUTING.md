# Contributing to Local LLM Homelab

We welcome Pull Requests with new benchmark runs, engine comparisons, quant recommendations, and hardware tracks!

## How to Submit a New Benchmark (Track B / Mac Mini M4)

1. Run `mac-mini-m4-24gb/bench/card_suite_v3.py` against your OpenAI-compatible local server:
   ```bash
   python3 mac-mini-m4-24gb/bench/card_suite_v3.py \
     --name "V3_XX_model_quant_engine" \
     --base-url "http://127.0.0.1:11436" \
     --output "results/V3_XX_model_quant_engine.json"
   ```
2. Generate the Markdown row with:
   ```bash
   python3 mac-mini-m4-24gb/bench/summarize_v3.py results/
   ```
3. In your PR, please include:
   - Exact hardware & OS version (e.g. `Mac Mini M4 24 GB, macOS 26.5`, `iogpu.wired_limit_mb`).
   - Exact engine version, model repo + quant, draft model (if any), and launch flags.
   - Full `summarize_v3.py` output + `min_free_pct`, `swapouts_delta`, and `NVMe Read/Write`.
   - **Never commit secrets, API keys, private tokens, or personal data.**

## Adding a New Hardware Track

Create a new top-level folder (e.g. `mac-studio-m4-max-128gb/` or `rtx-5090-32gb/`) with:
- `README.md` (architecture, winner, quickstart)
- `REPORT.md` (reproducible benchmark matrix)
- Sanitized scripts & templates
- Link it in the root [README.md](README.md) table.
