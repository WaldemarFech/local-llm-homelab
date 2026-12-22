#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Disk & Memory ==="
df -h /System/Volumes/Data
memory_pressure -Q

echo "=== 2. Worker & Manager Status ==="
curl -fsS --max-time 5 http://127.0.0.1:11436/health
echo ""
curl -fsS --max-time 5 http://127.0.0.1:11438/status
echo ""

echo "=== 3. Gateway E2E Smoke Test (:11438) ==="
python3 - <<'PY'
import json, os, subprocess, time, urllib.request

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
api_key = os.environ.get("LOCAL_LLM_API_KEY", "").strip()

def post_chat(payload):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    t0 = time.perf_counter()
    req = urllib.request.Request(
        "http://127.0.0.1:11438/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
    )
    with opener.open(req, timeout=120) as resp:
        d = json.loads(resp.read().decode("utf-8"))
    dt = time.perf_counter() - t0
    return d, dt

d1, dt1 = post_chat({
    "model": "auto",
    "messages": [{"role": "user", "content": (
        'Classify as pure JSON {"category":"invoice|newsletter|personal","priority":"high|medium|low","action_required":true/false,"summary":"..."}:\n'
        "From: billing@example.com\nSubject: Invoice 904821 due 2027-01-05\n"
        "Please pay 284.60 EUR by 2027-01-05."
    )}],
    "temperature": 0.0,
    "max_tokens": 512,
})
msg1 = (d1.get("choices") or [{}])[0].get("message") or {}
t1 = d1.get("timings") or {}
print(f"[smoke-mail] dt={dt1:.2f}s decode_tps={t1.get('predicted_per_second')} prefill_tps={t1.get('prompt_per_second')} content={msg1.get('content')!r}")

d2, dt2 = post_chat({
    "model": "auto",
    "messages": [{"role": "user", "content": "Check the status of local.jarvis.mac-worker."}],
    "tools": [{
        "type": "function",
        "function": {
            "name": "get_service_status",
            "description": "Check launchd status of a macOS service",
            "parameters": {"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"]},
        },
    }],
    "tool_choice": "auto",
    "temperature": 0.0,
    "max_tokens": 512,
})
msg2 = (d2.get("choices") or [{}])[0].get("message") or {}
t2 = d2.get("timings") or {}
print(f"[smoke-tool] dt={dt2:.2f}s decode_tps={t2.get('predicted_per_second')} tool_calls={msg2.get('tool_calls')!r}")

mp = subprocess.check_output(["memory_pressure", "-Q"], text=True)
print("[smoke-mem]", mp.strip().splitlines()[-1])
PY

echo "=== 4. Watchdog Dry-Run ==="
python3 "$HOME/jarvis-mac-worker/mac_memory_watchdog.py" --max-rss-gib 19.5

echo "=== 5. LaunchCtl Services ==="
launchctl list | grep -E "local\.jarvis" || true
