#!/usr/bin/env python3
"""Summarize all Card Suite v3 JSON results into a ranked Markdown table."""

from __future__ import annotations

import glob
import json
import os
import sys


def fmt(v, suffix="", digits=1):
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{digits}f}{suffix}"
    return f"{v}{suffix}"


def main() -> int:
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    files = sorted(glob.glob(os.path.join(d, "*.json")))
    rows = []
    for f in files:
        try:
            data = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if "C1" not in data:
            continue
        c1 = data["C1"]["summary"]
        c2 = (data.get("C2") or {}).get("summary") or {}
        c4 = (data.get("C4") or {}).get("summary") or {}
        tel = data.get("telemetry") or {}
        nv = tel.get("nvme_delta") or {}
        nv_r = round(nv["read_mb"] / 1024.0, 2) if nv.get("read_mb") is not None else None
        nv_w = nv.get("written_mb")
        rows.append({
            "name": data.get("name"),
            "effort": data.get("reasoning_effort", "default"),
            "c1_pass": f"{c1['passed_cards']}/{c1['total_cards']}",
            "c1_pass_n": c1["passed_cards"],
            "c1_mean_s": c1.get("mean_card_s"),
            "c1_s_sol": c1.get("sec_per_solved_card"),
            "c1_cph": c1.get("solved_cards_per_hour") or 0.0,
            "c1_tps": c1.get("avg_decode_tps"),
            "c2_pass": f"{c2['passed_cards']}/{c2['total_cards']}" if c2 else "n/a",
            "c2_cph": c2.get("solved_cards_per_hour") if c2 else None,
            "c4_pass": f"{c4['passed_cards']}/{c4['total_cards']}" if c4 else "n/a",
            "c4_cph": c4.get("solved_cards_per_hour") if c4 else None,
            "min_free": tel.get("min_free_pct"),
            "swap_d": tel.get("swapouts_delta"),
            "nv_r": nv_r,
            "nv_w": nv_w,
            "rd": tel.get("rustdesk_always_alive"),
        })

    rows.sort(key=lambda r: (r["c1_pass_n"], r["c1_cph"], r["c2_cph"] or 0.0), reverse=True)
    print("| Candidate | Effort | C1 Pass | C1 Mean s | C1 s/Sol | C1 Cards/h | C1 tok/s | C2 Pass | C2 Cards/h | C4 Pass | C4 Cards/h | min_free | swap_d | NVMe R | NVMe W | RD |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in rows:
        print(
            f"| {r['name']} | {r['effort']} | {r['c1_pass']} | {fmt(r['c1_mean_s'],'s')} | "
            f"{fmt(r['c1_s_sol'],'s')} | {fmt(r['c1_cph'])} | {fmt(r['c1_tps'])} | "
            f"{r['c2_pass']} | {fmt(r['c2_cph'])} | {r['c4_pass']} | {fmt(r['c4_cph'])} | "
            f"{fmt(r['min_free'],'%')} | {fmt(r['swap_d'],'',0)} | {fmt(r['nv_r'],'GB',2)} | "
            f"{fmt(r['nv_w'],'MB',1)} | {'OK' if r['rd'] else 'FAIL'} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
