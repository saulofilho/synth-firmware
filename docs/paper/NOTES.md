# Paper notes

- Template: system (ACM), in English, like the project's README and site.
- Measured numbers come from `data/measurements.json`, written by `experiments.py`; `paper_figures.py` derives `fig/numbers.json`
  and the text takes them with `{{key}}`. The device numbers are quoted from COQUÍ's own test record (`device-notes.txt`).
- `probes.json` holds the 24 probes. They were chosen to reach the edges of each rule, so the counts are not rates.
- Sections 2 to 6 measure plugin commit 9f5f3ab (0.1.0, pinned in `experiments.py`); Section 7 measures the working tree
  (0.2.0). If the linter changes again, raise the version, run the experiments and reread Section 7.
- `probes-2.json` was written before the new linter's code; the linter was not changed after its results were seen.
- Read by hand, not by script: which of COQUÍ's 21 flagged lines hold a 64/32 divide (18) and which only a 32-bit one (3:
  fm6_core.c:505 is a divide of constants, phys_dsp.c:571 and tapefx.c:120 divide 32-bit values).
- Not measured, and the text says so: whether an agent does better work with the plugin; speed or accuracy of the FPU.
