# synth-firmware

A Claude Code **plugin** for building a firmware for the **M-VAVE FM-1**
groovebox — the JieLi AC791N chip on the **Felucca → SLOOP → GR!MM** platform —
from identity through a signed **FM-1 Firmware Hub** release.

![The synth-firmware site: FM-1 in large pixel letters on lilac](.github/images/screenshot.webp)

Modeled on **[COQUI](https://github.com/saulofilho/coqui-fm1)**, a Latin and
Caribbean groovebox forked from GR!MM 2.0.2. COQUI is the worked reference the
skill points to; this plugin packages the *method* so the next firmware reuses
the phases, the chip rules, and the publishing flow.

## What's inside

| Piece | What it does |
| --- | --- |
| **Skill** `synth-firmware` | The playbook: the phase model, the AC791N chip rules, the toolchain, build/test/install, and the release + hub flow. Auto-loads when the task matches. References in `skills/synth-firmware/references/`. |
| **Agent** `firmware-builder` | A subagent you delegate a phase or an engine to ("add a cumbia groove"). Respects the rules, builds, runs host tests, never pushes or emails on its own. |
| **Command** `/firmware-new <theme>` | Scaffold a new firmware from a genre/theme. |
| **Command** `/firmware-phase [n]` | Work the next (or a named) phase. |
| **Command** `/firmware-check [path]` | Lint the source for chip-rule violations. |
| **Command** `/firmware-release <X.Y>` | Walk to a signed hub release (stops before anything outward-facing). |
| **Hook** (PostToolUse) | After an edit to firmware C/H, flags `double`, `float` when the build has no FPU flags, 64-bit divisors, and ROM-range constants early. Advisory, never blocks. |

## Install

From a local checkout, add it as a marketplace and install:

```sh
/plugin marketplace add /Users/saulofilho/Documents/dev/projetos-git/synth-firmware
```

```sh
/plugin install synth-firmware@synth-firmware
```

Or, once pushed to GitHub:

```sh
/plugin marketplace add saulofilho/synth-firmware
```

## Scope — honest about it

The skill encodes the FM-1/Felucca *method* at high fidelity: phases, chip
rules, toolchain, release, hub submission. It does **not** generate the DSP for a
new sound engine — that stays real engineering. The plugin accelerates the
skeleton, keeps the constraints, and gets the release right.

## Paper

[A Firmware Method Packaged for a Coding Agent, and a Test of Its Rules](docs/paper/synth-firmware-paper.pdf)
(PDF, 5 pages) describes the plugin and tests its chip rules against the real JieLi compiler. Two rules of 0.1.0 were
too broad: 64-bit ÷ 32-bit is one instruction, and `float` links when the build turns the FPU on. 0.2.0 corrects
them and the linter; `python3 tests/test_lint.py` checks the linter against the compiler's recorded answers.

## Licence

GPL-3.0-only, matching the GR!MM / Felucca lineage it builds on.
