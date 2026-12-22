"""Measurements for the synth-firmware paper. Writes data/measurements.json.

  <python with Pillow> experiments.py        (Docker running; about a minute)

Needs, beside this repository: coqui-fm1, riddim-fm1 and cold-case-fm1 (git clones); and the JieLi toolchain and AC79
SDK in the places the firmwares' own build.sh looks. Every tree is taken with `git archive` into a temporary folder:
the clones are only read. The plugin's own linter and hook run unchanged."""
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPOS = ROOT.parent
OLD = "9f5f3ab"  # plugin 0.1.0, which Sections 2 to 6 measure; Section 7 compares it with the working tree
LINTERS = {"new": ROOT / "hooks" / "check-chip-rules.sh"}  # main() adds "old"
TREES = {"COQUÍ": ("coqui-fm1", "8190fc0"), "GR!MM 2.0.2": ("riddim-fm1", "v2.0.2"), "COLD CASE 1.0": ("cold-case-fm1", "v1.0")}
REPLAY = {"COQUÍ": ("coqui-fm1", "8190fc0"), "COLD CASE": ("cold-case-fm1", "7efdb8c")}
FPU = "-mcpu=r3 -mfprev1 -ffp-contract=off"
ENV = {**os.environ, "PYTHON": sys.executable,
       "JIELI_TOOLCHAIN": os.environ.get("JIELI_TOOLCHAIN", str(Path.home() / ".jieli/toolchain")),
       "AC79_SDK": os.environ.get("AC79_SDK", str(Path.home() / "fw-AC79_AIoT_SDK"))}


def git(repo, *args, **kw):
    return subprocess.run(["git", "-C", str(REPOS / repo), *args], capture_output=True, check=True, **kw).stdout


def kinds(text):
    whats = re.findall(r"^  \S.*?:\d+  (.*)", text, re.M)
    return dict(Counter("float" if w.startswith(("float", "double")) else "div64" if w.startswith("64-bit") else "rom" for w in whats))


def lint(path, which="old", fpu=None):
    env = {**os.environ, **({} if fpu is None else {"FM1_FPU": str(fpu)})}
    out = subprocess.run(["sh", str(LINTERS[which]), str(path)], capture_output=True, text=True, env=env).stdout
    return "\n".join(ln for ln in out.splitlines() if re.match(r"  \S.*:\d+  ", ln))


def hook(payload, which="old"):
    return subprocess.run(["sh", str(LINTERS[which]), "--hook"], input=json.dumps(payload), capture_output=True, text=True).stdout


def edit(path, **extra):
    return {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {"file_path": str(path), **extra}}


# 1. released trees: do they build, and what does the linter say about them -----------------------------------------
def tree(tmp, name):
    repo, ref = TREES[name]
    d = tmp / repo
    d.mkdir()
    subprocess.run(["tar", "x", "-C", str(d)], input=git(repo, "archive", ref), check=True)
    t0 = time.time()
    b = subprocess.run(["sh", "build.sh"], cwd=d, env=ENV, capture_output=True, text=True)
    log = b.stdout + b.stderr
    files = [f for f in (d / "firmware").rglob("*") if f.suffix in (".c", ".h")]
    found = lint(d / "firmware")
    m = re.search(r"image (\d+) B.*?\.bss (\d+) B of (\d+); pool (\d+) B of (\d+)", log)
    dis = next((f for f in (d / "build").glob("*.dis")), None)
    return name, {"ref": ref, "commit": git(repo, "rev-parse", "--short", ref + "^0", text=True).strip(), "build_exit": b.returncode,
                  "build_s": round(time.time() - t0, 1), "files": len(files), "lines": sum(len(f.read_bytes().splitlines()) for f in files),
                  "findings_new": kinds(lint(d / "firmware", "new")), "fpu_flags": "-mfprev1" in (d / "tools/build.py").read_text(), "findings": kinds(found),
                  "files_with_findings": len({ln.split(":")[0] for ln in found.splitlines()}),
                  "budget": dict(zip(("image", "ram", "ram_max", "pool", "pool_max"), map(int, m.groups()))) if m else None,
                  "div64_by_32": len(re.findall(r"r\d+_r\d+ = r\d+_r\d+ / r\d+ \(", dis.read_text())) if dis else None,
                  "calls_udivdi3": bool(dis and re.search(r"__u?(div|mod)di3", dis.read_text()))}


# 2. probes: one small function each, linted, then compiled and linked into COQUÍ by its own toolchain --------------
def probes(tmp):
    d = tmp / "coqui-fm1"
    w = d / "build" / "firmware-probes"
    w.mkdir()
    sets = [(n, json.loads((HERE / f).read_text())) for n, f in ((1, "probes.json"), (2, "probes-2.json"))]
    todo = [{**p, "set": n} for n, ps in sets for p in ps]
    (w / "types.h").write_text("typedef unsigned uint32_t; typedef unsigned long long uint64_t; typedef long long int64_t;\n")
    for p in todo:
        (w / f"{p['id']}.c").write_text(p["code"] + "\n")
    (w / "one.sh").write_text(f"""cd /work; B=/opt/jieli; W=build/firmware-probes; n=$1; v=$2; F=; [ $v = fpu ] && F="{FPU}"
$B/pi32v2/bin/clang -target pi32v2 -Os -ffunction-sections -fno-builtin -w $F -include $W/types.h -c $W/$n.c -o $W/$n.$v.o 2> $W/$n.$v.err || exit 0
$B/pi32v2/bin/ld --gc-sections -e _start -u probe -T firmware/app.ld build/crt0.o build/fm1_vec.o build/fm1_isr.o build/coqui.o $W/$n.$v.o -o $W/$n.$v.elf 2> $W/$n.$v.err || exit 0
$B/common/bin/objdump -d $W/$n.$v.elf | sed -n '/<probe>:/,/^$/p;/^probe:/,/^$/p' > $W/$n.$v.dis
echo linked > $W/$n.$v.ok
""")
    jobs = " ".join(f"{p['id']} {v}" for p in todo for v in ("base", "fpu"))
    subprocess.run(["docker", "run", "--rm", "--platform", "linux/amd64", "-v", f"{d}:/work", "-v", f"{Path(ENV['JIELI_TOOLCHAIN']).resolve()}:/opt/jieli:ro",
                    "debian:bookworm-slim", "sh", "-c", f"echo {jobs} | xargs -n 2 -P 5 sh /work/build/firmware-probes/one.sh"], check=True)
    out = []
    for p in todo:
        r = {k: p[k] for k in ("id", "set", "group", "what", "code")}
        r["lint"] = kinds(lint(w / f"{p['id']}.c"))
        r["new"] = {v: kinds(lint(w / f"{p['id']}.c", "new", fpu)) for v, fpu in (("base", 0), ("fpu", 1))}
        for v in ("base", "fpu"):
            err = (w / f"{p['id']}.{v}.err").read_text()
            ok = (w / f"{p['id']}.{v}.ok").exists()
            dis = (w / f"{p['id']}.{v}.dis").read_text() if ok else ""
            assert not ok or "rts" in dis or "pc" in dis, (p["id"], v, "no listing", dis[:300])
            vals = [int(x) & 0xFFFFFFFF for x in re.findall(r"= (-?\d+) <", dis)]          # tools/build.py's test
            rom = [f"{x:#010x}" for x in vals if 0xFFC00000 <= x < 0xFFD00000]
            r[v] = {"links": ok, "undefined": sorted(set(re.findall(r"undefined (?:symbol|reference to)[:\s'`]*(\w+)", err))), "rom": rom,
                    "accepted": ok and not rom, "error": "" if ok else err.strip()[-300:],
                    "listing": [ln.split("\t")[-1].strip() for ln in dis.splitlines() if "\t" in ln]}
        out.append(r)
    return out


# 3. the hook: which files it looks at, and is its answer valid JSON -------------------------------------------------
def hook_cases(tmp, which):
    bad = "int probe(int x){ float y = x; return (int)y; }\n"
    cases = [("firmware/src/dsp.c", "a firmware source"), ("firmware/src/dsp_web.c", "a web build file"), ("firmware/src/host.c", "the host build"),
             ("webaudio/firmware/src/dsp.c", "a parent folder named webaudio"), ("firmware/mi/voice.cc", "C++ in the firmware"),
             ("source/src/dsp.c", "firmware not under a firmware folder"), ("my \"synth\"/firmware/src/dsp.c", "a quotation mark in the path"),
             ("my synth/firmware/src/dsp.c", "a space in the path")]
    out = []
    for i, (rel, what) in enumerate(cases):
        f = tmp / f"h-{which}" / str(i) / rel
        f.parent.mkdir(parents=True)
        f.write_text(bad)
        s = hook(edit(f), which)
        try:
            valid = bool(json.loads(s)["hookSpecificOutput"]["additionalContext"]) if s else None
        except ValueError:
            valid = False
        out.append({"path": rel, "what": what, "fires": "float" in s, "says_skipped": "not checked" in s, "valid_json": valid})
    return out


def latency(tmp, which):
    files = sorted((tmp / "coqui-fm1/firmware/src").glob("*.c"), key=lambda f: f.stat().st_size)
    out = []
    for f in (files[0], files[len(files) // 2], files[-1]):
        t = []
        for _ in range(30):
            t0 = time.perf_counter()
            hook(edit(f), which)
            t.append(1000 * (time.perf_counter() - t0))
        out.append({"file": f.name, "lines": len(f.read_bytes().splitlines()), "median_ms": round(statistics.median(t), 1), "max_ms": round(max(t), 1)})
    return out


# 4. replay: the hook on every version of every firmware file a commit changed ----------------------------------------
def replay(tmp, name, which):
    repo, ref = REPLAY[name]
    log = git(repo, "log", "--reverse", "--no-renames", "--format=@%h", "--name-status", ref, "--", "firmware", text=True)
    root = git(repo, "rev-list", "--max-parents=0", ref, text=True).split()
    commit, todo = None, []
    for ln in log.splitlines():
        if ln.startswith("@"):
            commit = ln[1:]
        elif ln and ln[0] in "MA" and ln.endswith((".c", ".h")) and not any(r.startswith(commit) for r in root):
            todo.append((commit, ln.split("\t")[1], ln[0]))

    def one(job):
        i, (c, path, status) = job
        texts = []
        for k, rev in enumerate((c, c + "^")):
            f = tmp / f"r-{which}" / repo / str(i) / str(k) / path
            f.parent.mkdir(parents=True)
            f.write_bytes(b"" if k and status == "A" else git(repo, "show", f"{rev}:{path}"))
            texts.append(f)
        s = hook(edit(texts[0]), which)
        now, before = (Counter(ln.strip() for ln, head in zip(full[1:], full) if re.match(r"  \S.*:\d+  ", head))
                       for full in (subprocess.run(["sh", str(LINTERS[which]), str(f)], capture_output=True, text=True).stdout.splitlines() for f in texts))
        return bool(s), sum(now.values()), sum((now - before).values()), len(s), path
    with ThreadPoolExecutor(5) as ex:
        rows = list(ex.map(one, enumerate(todo)))
    fired = [r for r in rows if r[0]]
    return name, {"ref": ref, "commits": len({t[0] for t in todo}), "changes": len(rows), "added": sum(t[2] == "A" for t in todo), "fired": len(fired), "fired_with_new": sum(r[2] > 0 for r in fired),
                  "findings": sum(r[1] for r in fired), "new_findings": sum(r[2] for r in fired),
                  "median_chars": statistics.median([r[3] for r in fired]) if fired else 0, "max_chars": max([r[3] for r in fired], default=0),
                  "files_fired": dict(Counter(r[4] for r in fired).most_common(6))}


# 5. the plugin itself: size of each part, and do the COQUÍ files it names exist --------------------------------------
def inventory(ROOT):
    parts = {}
    for f in sorted([*ROOT.glob("skills/**/*.md"), *ROOT.glob("agents/*.md"), *ROOT.glob("commands/*.md"), *ROOT.glob("hooks/*")]):
        t = f.read_text()
        parts[str(f.relative_to(ROOT))] = {"bytes": len(t.encode()), "words": len(t.split()), "lines": len(t.splitlines())}
    desc = re.search(r"description: >-\n((?:  .*\n)+)", (ROOT / "skills/synth-firmware/SKILL.md").read_text()).group(1)
    text = "\n".join(f.read_text() for f in [*ROOT.glob("skills/**/*.md"), *ROOT.glob("agents/*.md"), *ROOT.glob("commands/*.md")])
    have = set(git("coqui-fm1", "ls-tree", "-r", "--name-only", "8190fc0", text=True).split("\n"))
    names = sorted(set(re.findall(r"(?<![\w/~.-])(?:\./)?((?:tools|docs|firmware|web|tests|hub|\.github)/[\w./-]*\w\.\w+|build\.sh|fmhub\.json|LICENSING\.md|CHANGELOG\.md|PLAN\.md)", text)))
    return {"parts": parts, "description_words": len(desc.split()), "named_files": len(names), "missing": [n for n in names if n not in have]}


def phases():
    pick = [("start", "109764b"), ("3", "a68908a"), ("4", "1d34db7"), ("5", "728f277"), ("6", "50b6b0e"), ("1.0", "a9121dc")]
    t = [(k, git("coqui-fm1", "log", "-1", "--format=%at %aI", c, text=True).split(), c) for k, c in pick]
    return [{"mark": k, "commit": c, "at": iso, "hours": round((int(s) - int(t[0][1][0])) / 3600, 1)} for k, (s, iso), c in t]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="synthfw-")).resolve()
    try:
        (tmp / "plugin").mkdir()
        subprocess.run(["tar", "x", "-C", str(tmp / "plugin")], input=git(ROOT.name, "archive", OLD), check=True)
        LINTERS["old"] = tmp / "plugin/hooks/check-chip-rules.sh"
        with ThreadPoolExecutor(3) as ex:
            trees = dict(ex.map(lambda n: tree(tmp, n), TREES))
        with ThreadPoolExecutor(3) as ex:
            pr, rp = ex.submit(probes, tmp), {w: [ex.submit(replay, tmp, n, w) for n in REPLAY] for w in LINTERS}
            data = {"plugin": OLD, "trees": trees, "probes": pr.result(),
                    "replay": dict(r.result() for r in rp["old"])}
            new = {"version": json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"], "replay": dict(r.result() for r in rp["new"])}
        new |= {"hook": hook_cases(tmp, "new"), "latency": latency(tmp, "new"), "lines": len(LINTERS["new"].read_text().splitlines())}
        data |= {"hook": hook_cases(tmp, "old"), "latency": latency(tmp, "old"), "inventory": inventory(tmp / "plugin"), "phases": phases(), "new": new}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    (HERE / "data").mkdir(exist_ok=True)
    (HERE / "data/measurements.json").write_text(text)


if __name__ == "__main__":
    main()
