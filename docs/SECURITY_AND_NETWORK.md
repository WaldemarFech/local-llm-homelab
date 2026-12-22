# Security, WireGuard Mesh & API Key Architecture

This setup is designed so you can reach your home inference nodes (**Mac Mini M4** or **ASUS Ascent GX10 / DGX Spark**) from anywhere (cloud agents, mobile, remote IDE) **without opening any ports on your home router**.

![Homelab WireGuard Topology](images/architecture-topology.png)

---

## 1. Network Layers

1. **Inference Engine (`127.0.0.1:11436` on Mac, `127.0.0.1:18846` on GX10):**
   - Binds **strictly to localhost**. Never exposed directly to LAN or WireGuard.
2. **Priority Manager / Gateway (`127.0.0.1:11438` + WireGuard IP `10.10.0.3:11438`):**
   - Sits in front of the engine, enforces:
     - **Single-model fence** (`403 model_disabled` if a client requests an unloaded model).
     - **3-tier priority queue** (`0: owner > 1: mail > 2: background`) so interactive prompts jump ahead of batch jobs.
     - **Bearer API Key authentication** (`--api-key` / `LOCAL_LLM_API_KEY`).
3. **WireGuard Mesh (`10.10.0.0/24`):**
   - Home node initiates an outbound encrypted WireGuard tunnel to your Cloud VPS (`10.10.0.1`).
   - Example peer IPs:
     - `10.10.0.1` — Cloud VPS (Traefik / Caddy reverse proxy)
     - `10.10.0.3` — Mac Mini M4 (`:11438`)
     - `10.10.0.11` — ASUS Ascent GX10 / DGX Spark (`:18080`)
4. **Cloud VPS Reverse Proxy (TLS + Optional Auth):**
   - Terminates HTTPS (`https://llm.example.com`) with Let's Encrypt.
   - Forwards `/v1/*` to `http://10.10.0.3:11438` (or `10.10.0.11:18080`).
   - Recommended: Add rate-limiting + IP allowlist or Authelia/header check at the proxy layer as a second defense layer.

---

## 2. Generating & Using an API Key

Never reuse keys from other services, and **never commit real keys to Git**.

Generate a fresh 48-char key on macOS or Linux:

```bash
python3 -c "import secrets; print('sk-local-' + secrets.token_hex(24))"
# Example (fictional!): sk-local-1234abcd5678ef9011223344556677889900aabbccddeeff
```

Pass it to `mac_model_manager.py` via environment variable (recommended, keeps the key out of `ps` args) or `--api-key`:

```bash
export LOCAL_LLM_API_KEY="sk-local-1234abcd5678ef9011223344556677889900aabbccddeeff"
python3 mac_model_manager.py \
  --host 127.0.0.1 \
  --wg-host 10.10.0.3 \
  --port 11438 \
  --upstream http://127.0.0.1:11436 \
  --active-model Qwen4-35B-A3B-UD-IQ1_M
```

When `LOCAL_LLM_API_KEY` (or `--api-key`) is set:
- `GET /health` and `GET /status` remain readable for local watchdog/monitoring.
- All `/v1/*` endpoints require `Authorization: Bearer sk-local-...` (returns `401 unauthorized` otherwise).

Test with `curl`:

```bash
curl -sS https://llm.example.com/v1/chat/completions \
  -H "Authorization: Bearer sk-local-1234abcd5678ef9011223344556677889900aabbccddeeff" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Say ok"}]}'
```

---

## 3. DGX Spark / GX10 Control Plane Security

On Track A (`dgx-spark-gx10`), mutating endpoints (`POST /manager/control` for `stop_active`, `pause_until_reboot`, `set_model_enabled`) require a separate admin header `X-DGX-Manager-Token` distinct from inference bearer tokens. Keep admin control bound to localhost or trusted admin WireGuard peers only.
