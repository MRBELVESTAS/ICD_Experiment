# ICD experiment: a modular, versioned, generated Interface Control Document for the wind turbine software

An ongoing experiment to replace the hand-maintained interface description of the turbine control software
(C++ `dao` components, PMX parameters, data-model yml) by an **ICD model that is the contract**: plain-text KDL files that

* mirror the architecture (folder = namespace = architecture path),
* carry **versioned interfaces** (provided / required signals, parameters, commands, alarms) with automatic compatibility classification,
* are **traceable** (requirement → element → behaviour → alarm → generated code → test),
* **generate** C++ skeletons and exports that the existing SWIM / interface-visualizer tooling can read.

The experiment has two projects that answer two different questions.

| | [`fireprotection/`](fireprotection) | [`brake/`](brake) |
|---|---|---|
| Question | Can the ICD format and tooling describe a **new** subsystem end to end? | Can the same format describe an **existing, legacy** subsystem, and can we move to it without touching the running code? |
| Direction | model → code (greenfield example) | code → model (reverse engineering), then model checked against code |
| Scope | `Turbine::FireProtection`: facade, 2 functions, 2 variants, 2 components | `Turbine::BrakeSystem`: function node `IBrakeSystem` + 2 component nodes, 3 interfaces |
| Source of truth | the model | the runtime implementation (`phBrakeVariant1`) |
| Status | complete example in the previous model layout, contracts frozen in `releases/`; **work in progress** on signal groups (see below) | draft 1.0.0 baseline validated against the runtime, moved to the updated Modular ICD layout (`model/ gen/ src/ tests/` per component, groups on signals); code generator and variants still open |
| Start here | [fireprotection/README.md](fireprotection/README.md) | [brake/README.md](brake/README.md) |

## How the two relate

1. `fireprotection` defines the format: element templates, interface hierarchy (facade, `extends`, `requires … version=`), snapshots and `icd check`, code generation, SWIM export.
2. `brake` started from a copy of its `tools/` and had to extend the format to fit real legacy code:

   | Extension (in `brake/tools`) | Why the legacy code needed it |
   |---|---|
   | several components per node (`folder`) | removed again: the updated model has one component per node (leaf node with `model/ gen/ src/ tests/`) |
   | `signal-group`, now declared as `group="X"` on the signals | one port per group instead of 25 individual tags (consumers fetch a consistent snapshot) |
   | `gate` attribute on signals | outputs that feed consumer-owned gates (`gate::COutput`) cannot be grouped |
   | `optional` external inputs in the compatibility check | many inputs are attached only under a `Px_` configuration |
   | variant features from runtime conditions | `AttachOptional()` configures the component |

3. The extensions are verified not to change the FireProtection output. They are **not** yet ported back into `fireprotection/tools`; the two
   tool copies have diverged on purpose until the format decision is made.

## What the experiment has found so far

* The format is expressive enough for a real subsystem: 26 alarms, 59 parameters, 32 inputs, 28+19 outputs, 23 commands, 7 variant features mapped without redesign.
* An ICD derived only from the extracted `attach.jsonl` is **structurally right but content-wrong in places** (it cannot see gates, commands or conditional attaching; the alarm export had two fields swapped). The runtime implementation must remain the final source of truth until the model is enforced. Details: [brake/Brake-ICD-Delta.md](brake/Brake-ICD-Delta.md).
* Transition path that does not touch the runtime first: guard the model with conformance tests (done: `brake/tools/tests/test_runtime_evidence.py`), then make interface changes model-first, then adopt signal groups with dual publication, then generated code, then `requires` edges to neighbours.
* Blocked on decisions from outside this repo: signal timeouts, command roles (`Security.kdl`), requirement ids, ICD interfaces of the neighbouring subsystems, and whether the platform `dao` framework supports struct outputs (needed by signal groups).

## Layout

```
fireprotection/   ICD example: Turbine/ (model), tools/ (icd CLI), templates/, runtime/ (dao stand-in), releases/, exports/, docs/, tests/
brake/            ICD of a legacy subsystem: Turbine/<node>/{model,gen,src,tests} (releases under model/), tools/ (extended icd CLI, tools/tests), analysis/ (extraction + evidence data), exports/
                  currentRepo/  (git-ignored) proprietary runtime source + data model used as evidence
```

Each project is self-contained and has its own `Makefile`; run `make` inside the project folder.

## Requirements

Python 3 with `ckdl` and `jinja2` (and `pyyaml` for `brake/analysis`), `g++` for the generated-code tests. Both Makefiles default to the
interpreter of the sibling checkout `/home/mrbel/software-interface-management/model/.venv`; override with `make PY=...`.

## Repository notes

* `fireprotection/` was imported with its **full git history** (merge commit `feat: import icd-fireprotection`). Its uncommitted working-tree edits were committed separately as `wip: carry over …`: they add a `signalsgroup "wind_meausrement"` element that the original (non-extended) tools do not know, so **`make validate` in `fireprotection/` currently crashes with `KeyError: 'signalsgroup'`**. Either port the `signal-group` support from `brake/tools` (the clean fix) or revert that commit.
* `brake/` has no earlier history (it was not under git); it is one import commit.
* `brake/currentRepo/` (550 MB, proprietary) is git-ignored by design.
