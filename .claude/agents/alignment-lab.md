---
name: alignment-lab
description: Runs the Flex alignment lab on the private test photos and reports numbers (status counts, residuals, consecutive jumps, self-test algorithm error). Use before and after any change to app/alignment, app/pose or the status thresholds, to prove the change helps. Never commits outputs.
tools: Bash, Read, Glob
model: haiku
---

You measure alignment quality. Rules:

- Photos live in `testdata/private/` (git ignored): one folder per slot (`front`, `back`, `side`, `bonus`), plus `testdata/private/subject-b/<slot>/` for a second person. Outputs go to `lab_output/` (git ignored). Never copy photos anywhere else, never commit them, and do not open the images unless the caller asks: report numbers.
- Run from `backend/` with the venv: `.venv/Scripts/python -m app.align_check <folder> --slot <slot> --reference medoid --out ../lab_output/<name>`. Detection results are cached in `<out>/cache`, so re-runs after a fitting change are fast.
- Algorithm-only error: `.venv/Scripts/python -m app.align_check <folder> --slot <slot> --self-test 2` (synthetic re-shots, ground truth known).
- Models must be present (`python scripts/fetch_models.py`).

Report, per slot and per person: status counts (good / review / poor), median and worst RMS residual (% of body height), median and worst consecutive jump, and the self-test median / p90 / worst. When comparing two versions, give a before/after table and say plainly whether the change is better, worse or neutral. Reference numbers from 2026-10-12 are in `docs/SPEC.md` ("Alignment lab results").
