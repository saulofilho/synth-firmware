"""The linter against the compiler: python3 tests/test_lint.py   (standard library only, no toolchain, a few seconds)

docs/paper/data/measurements.json holds what the real JieLi build answered for each probe, with and without the FPU
flags. The linter must agree, apart from the gaps listed here. After a change of toolchain or probes, run
docs/paper/experiments.py again to record new answers."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINT = str(ROOT / "hooks/check-chip-rules.sh")
KNOWN = {("G3", "base"): "false alarm: a float that is declared and never computed",
         ("S2", "base"): "miss: ~0x3FFF7F, a constant the linter does not work out", ("S2", "fpu"): "the same"}
bad = []


def check(ok, what):
    if not ok:
        bad.append(what)


def hook(path):
    out = subprocess.run(["sh", LINT, "--hook"], input=json.dumps({"tool_input": {"file_path": str(path)}}), capture_output=True, text=True).stdout
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


with tempfile.TemporaryDirectory() as t:
    t = Path(t).resolve()
    probes = json.loads((ROOT / "docs/paper/data/measurements.json").read_text())["probes"]
    for p in probes:
        f = t / f"{p['id']}.c"
        f.write_text(p["code"] + "\n")
        for v, fpu in (("base", "0"), ("fpu", "1")):
            out = subprocess.run(["sh", LINT, str(f)], capture_output=True, text=True, env={**os.environ, "FM1_FPU": fpu}).stdout
            agrees = ("possible issues" in out) != p[v]["accepted"]
            check(agrees != ((p["id"], v) in KNOWN), f"{p['id']} {v}: {p['what']}: build accepts={p[v]['accepted']}, linter agrees={agrees}")

    code = "int probe(int x){ float y = x; return (int)y; }\n"
    for rel, want in (("a/firmware/src/dsp.c", "float"), ("webaudio/firmware/src/dsp.c", "float"), ('my "synth"/firmware/src/dsp.c', "float"),
                      ("a/firmware/mi/voice.cc", "float"), ("a/firmware/src/fm1_web.c", "not checked"), ("a/firmware/src/host.c", "not checked"),
                      ("a/src/dsp.c", ""), ("a/firmware/notes.md", "")):
        f = t / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(code)
        got = hook(f)
        check(want in got if want else got == "", f"hook on {rel}: {got!r}")
    # the FPU flags are read from the project's own build.py, and a comment does not count
    (t / "a/tools").mkdir()
    for text, want in (('F = ["-mcpu=r3", "-mfprev1"]\n', False), ("# no -mfprev1 here\n", True)):
        (t / "a/tools/build.py").write_text(text)
        check(bool(hook(t / "a/firmware/src/dsp.c")) == want, f"FPU flags from {text!r}")

print("\n".join("FAIL " + b for b in bad) or f"ok: {len(probes)} probes, two builds each, and the hook ({len(KNOWN)} known gaps)")
raise SystemExit(bool(bad))
