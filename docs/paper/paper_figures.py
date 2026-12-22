"""Figures for this paper, drawn from data/measurements.json (written by experiments.py). Run by `make`.
Every number a figure shows goes into fig/numbers.json, so check-numbers can trace the text back to it."""
import json
import os
import sys

KIT = os.environ.get("KIT", "../../../paper-kit")
sys.path.insert(0, os.path.join(KIT, "tools"))
from figures import Fig, save_numbers  # noqa: E402

NAVY, WARM, GREY, PALE, LILAC = "#24346b", "#b8431f", "#777", "#eef0f7", "#cbb2e2"
with open("data/measurements.json", encoding="utf-8") as fh:
    d = json.load(fh)


def box(f, x, y, w, h, title, rows=(), fill="#fff", stroke="#111"):
    f.rect(x, y, w, h, fill, stroke, 0.8)
    f.text(x + w / 2, y + 14, title, 10, "middle", "bold")
    for i, row in enumerate(rows):
        f.text(x + w / 2, y + 28 + 12 * i, row, 8.5, "middle", fill="#333")


# 1. overview -------------------------------------------------------------------------------------------------
f = Fig(680, 226)
f.text(10, 14, "The plugin", 9, weight="bold", fill=NAVY)
box(f, 10, 22, 150, 58, "Skill + 4 references", ["phases, chip rules,", "toolchain, release"], PALE, NAVY)
box(f, 10, 90, 150, 46, "4 commands", ["new, phase, check, release"], PALE, NAVY)
box(f, 10, 146, 150, 58, "Hook + linter", ["reads each edited C file,", "advises, never blocks"], PALE, NAVY)
box(f, 236, 60, 116, 88, "Coding agent", ["the main session or", "the firmware-builder", "subagent"])
box(f, 420, 22, 104, 58, "Firmware tree", ["C sources, tests,", "PLAN.md"])
box(f, 420, 118, 104, 72, "build.sh", ["compile, link, check", "size, ROM, registers", "(the authority)"])
box(f, 594, 22, 80, 58, "Real FM-1", ["install, CPU,", "by hand"])
box(f, 594, 118, 80, 72, "Release", ["tag, signature,", "Firmware Hub"])
f.arrow(160, 51, 234, 84, NAVY); f.arrow(160, 113, 234, 106, NAVY)
f.arrow(160, 175, 234, 136, NAVY); f.text(190, 176, "advice", 8.5, fill=NAVY)
f.arrow(352, 84, 418, 54); f.text(380, 58, "edits", 8.5, "middle")
f.arrow(472, 80, 472, 116)
f.arrow(420, 150, 354, 126); f.text(384, 156, "reasons", 8.5, "middle")
f.arrow(524, 134, 592, 66); f.arrow(634, 80, 634, 116)
f.line(562, 16, 562, 196, WARM, 1, "4 3"); f.text(562, 210, "the user's own yes, each time", 8.5, "middle", fill=WARM)
f.save("fig/overview.svg")

# 2. probes ---------------------------------------------------------------------------------------------------
P = [p for p in d["probes"] if p["set"] == 1]
heads = {"float": "Floating point", "div64": "64-bit division", "rom": "ROM-range constants"}
f = Fig(340, 28 + 13.5 * len(P) + 19 * 3 + 4)
for x, a, b in ((222, "linter", ""), (268, "build", ""), (314, "build", "+ FPU")):
    f.text(x, 10, a, 8.5, "middle", "bold"); f.text(x, 20, b, 8.5, "middle", "bold")
y, last = 24, None
for p in P:
    if p["group"] != last:
        last = p["group"]; y += 14
        f.text(4, y, heads[last], 9, weight="bold", fill=NAVY); f.line(4, y + 3.5, 336, y + 3.5, "#bbb", 0.5); y += 5
    y += 13.5
    f.text(4, y - 3, p["id"], 8, fill=GREY); f.text(26, y - 3, p["what"], 8.5)
    flagged = bool(p["lint"])
    f.rect(203, y - 11.5, 38, 11, LILAC if flagged else "#fff", "#aaa", 0.4)
    f.text(222, y - 3, "flags" if flagged else "silent", 8, "middle")
    for x, v in ((268, "base"), (314, "fpu")):
        ok = p[v]["accepted"]
        f.rect(x - 21, y - 11.5, 42, 11, "#fff" if ok else WARM, "#aaa", 0.4)
        f.text(x, y - 3, "accepts" if ok else "rejects", 8, "middle", fill="#111" if ok else "#fff")
f.save("fig/probes.svg")


# numbers -----------------------------------------------------------------------------------------------------
def score(v, P=P, which="old"):
    said = lambda p: bool(p["lint"] if which == "old" else p["new"][v])
    c = {"hit": 0, "miss": 0, "false": 0, "quiet": 0}
    for p in P:
        c[("hit" if said(p) else "miss") if not p[v]["accepted"] else ("false" if said(p) else "quiet")] += 1
    c["rejected"], c["accepted"] = c["hit"] + c["miss"], c["false"] + c["quiet"]
    return c


T = {k: d["trees"][n] for k, n in (("coqui", "COQUÍ"), ("grimm", "GR!MM 2.0.2"), ("cold", "COLD CASE 1.0"))}
for t in T.values():
    b = t["budget"]
    t["ram_pct"], t["pool_pct"] = round(100 * b["ram"] / b["ram_max"], 1), round(100 * b["pool"] / b["pool_max"], 1)
    t["f"], t["d"] = t["findings"].get("float", 0), t["findings"].get("div64", 0)
    t["all_s"] = f"{t['f'] + t['d']:,}"
    t["lines_s"], t["f_s"] = f"{t['lines']:,}", f"{t['f']:,}"
R = {"coqui": d["replay"]["COQUÍ"], "cold": d["replay"]["COLD CASE"]}
parts = d["inventory"]["parts"]
words = {"skill": parts["skills/synth-firmware/SKILL.md"]["words"], "description": d["inventory"]["description_words"],
         "refs": sum(v["words"] for k, v in parts.items() if "references/" in k), "agent": parts["agents/firmware-builder.md"]["words"],
         "commands": sum(v["words"] for k, v in parts.items() if k.startswith("commands/")), "hook_lines": parts["hooks/check-chip-rules.sh"]["lines"]}
if os.path.exists("fig/numbers.json"):
    os.remove("fig/numbers.json")  # save_numbers merges; keys of an earlier shape must not stay
N, P2 = d["new"], [p for p in d["probes"] if p["set"] == 2]
after = {f"s{i}": {w: score("base", q, w) for w in ("old", "new")} for i, q in ((1, P), (2, P2))}
for s in after.values():
    for c in s.values():
        c["agree"] = c["hit"] + c["quiet"]
save_numbers("fig/numbers.json", {
    "after": after, "probes2": len(P2), "new": {"version": N["version"], "lines": N["lines"], "small": N["latency"][0], "large": N["latency"][-1],
        "fpu_agree": sum(bool(p["new"]["fpu"]) != p["fpu"]["accepted"] for p in P + P2), "fired": sum(r["fired"] for r in N["replay"].values()),
        "trees": {k: sum(t["findings_new"].values()) for k, t in T.items()}},
    "ratio": round(N["latency"][-1]["median_ms"] / d["latency"][-1]["median_ms"]), "all_probes": len(P) + len(P2),
    "plugin": d["plugin"], "probes": len(P), "base": score("base"), "fpu": score("fpu"), "tree": T, "replay": R,
    "both": {k: R["coqui"][k] + R["cold"][k] for k in ("commits", "changes", "fired", "fired_with_new", "findings", "new_findings")},
    "words": words, "named": d["inventory"]["named_files"], "missing": len(d["inventory"]["missing"]),
    "lat": d["latency"], "small": d["latency"][0], "large": d["latency"][-1], "hours": {p["mark"].replace(".", "_"): p["hours"] for p in d["phases"]}})
