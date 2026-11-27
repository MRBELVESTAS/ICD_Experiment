# brake - ICD of `Turbine::BrakeVariant1` (reverse-engineered from a legacy code base)

An ICD for an **existing** subsystem, built in two stages and then checked against the running implementation.

```
software-interface-management/model/attach.jsonl      (SWIM extraction of the C++ attach calls)
        │  analysis/extract_attach.py -> analysis/build_icd.py          stage 1: draft ICD (baseline)
        ▼
Turbine/BrakeVariant1/**.kdl  ◄── analysis/extend_icd.py ◄── analysis/extract_runtime.py ◄── currentRepo/   stage 2: runtime evidence
        │  tools/icd.py  validate · gen · snapshot · check · export
        ▼
generated C++ (component .h/.cpp, Datatypes.h) · releases/*.contract.kdl · exports/ (model.json, attach.jsonl, mermaid)
```

| Document | Content |
|---|---|
| [Brake-ICD-Analysis.md](Brake-ICD-Analysis.md) | stage 1: inventory, interfaces, signal groups, alarms, dependency graph, gap analysis, FireProtection compliance review, tooling changes (§0.1 several components per node, §0.2 signal groups) |
| [Brake-ICD-Delta.md](Brake-ICD-Delta.md) | stage 2: what the runtime confirmed, corrected, added, removed, and what is still open |
| [analysis/INVENTORY.md](analysis/INVENTORY.md) | per-tag tables from `attach.jsonl` |
| [Brake-ICD-Behavior-Experiment.md](Brake-ICD-Behavior-Experiment.md) | (branch `experiment/behavior`) merging the runtime **logic** into `Behavior.kdl`: what carries over, 19 language gaps, 6 tooling defects found |

## Model

Node `Turbine::BrakeVariant1` with two components, each with its own interface: `CBrakeVariant1` implements `IBrakeVariant1` 1.0.0
(5 signal groups, 19 standalone gate / operation signals, 56 parameters, 26 alarms, 32 required inputs of which 19 optional, 23 command
candidates) and `CBrakeApplyAllowedRotorSpeed` implements `IBrakeApplyAllowedRotorSpeed` 1.0.0 (1 group, 3 parameters). Variant features
are in `Turbine/Variants.kdl`.

## Tooling

`tools/` started as a copy of [`../fireprotection/tools`](../fireprotection/tools) and adds: several components per node (`folder`), the
`signal-group` element, a `gate` binding attribute, and optional external inputs in the compatibility check. Output for the FireProtection
model is unchanged (verified when the extensions were made).

## Run

```bash
PY=/home/mrbel/software-interface-management/model/.venv/bin/python     # any python with ckdl + jinja2 (+ pyyaml for analysis/)
make evidence                                  # stage 1 + stage 2 (needs currentRepo/, see below)
$PY tools/icd.py validate && $PY tools/icd.py gen --check && $PY tools/icd.py check
$PY -m unittest discover -s tests              # 53 tests on the experiment branch (47 on main)
```

Expected: `validate` 0 errors and 26 `ALM002` warnings (no `Behavior.kdl` yet); `check` passes.

## `currentRepo/` is not in git

`currentRepo/` holds the proprietary runtime sources (`phBrakeVariant1/`, `BrakeVariant1/` data-model yml, `DataModel/`, 550 MB). It is
git-ignored. Copy a checkout of those three folders into `brake/currentRepo/` to run `make evidence` or
`tests/test_runtime_evidence.py`. Everything the model needs from it is already captured in the committed
[`analysis/data/runtime_evidence.json`](analysis/data/runtime_evidence.json); the other tests do not need it.

## Known issues

* `make cpp-test` calls `tests/run_cpp_tests.sh`, which exists in `../fireprotection/tests` but was never copied here.
* The Python interpreter and `attach.jsonl` come from the sibling checkout `/home/mrbel/software-interface-management` (absolute path in `Makefile`).
