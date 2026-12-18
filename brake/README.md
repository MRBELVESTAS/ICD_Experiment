# brake - ICD of `Turbine::BrakeSystem` (reverse-engineered from a legacy code base)

An ICD for an **existing** subsystem, built in two stages, checked against the running implementation, and then moved to the layout of the
updated Modular ICD Model ([Brake-ICD-Compliance.md](Brake-ICD-Compliance.md)).

```
software-interface-management/model/attach.jsonl      (SWIM extraction of the C++ attach calls)
        │  analysis/extract_attach.py -> analysis/build_icd.py          stage 1: draft ICD (baseline)
        ▼
analysis/extend_icd.py ◄── analysis/extract_runtime.py ◄── currentRepo/                                       stage 2: runtime evidence
        │  (both bootstrap scripts are frozen: the model is now maintained by hand, see Run)
        ▼
Turbine/**/model/*.kdl  ── tools/icd.py  validate · gen · snapshot · check · export ──►  <component>/gen/ (C++, README) ·
                                                                                        <node>/model/releases/ · exports/
```

| Document | Content |
|---|---|
| [Brake-ICD-Compliance.md](Brake-ICD-Compliance.md) | what changed in the Modular ICD Model, how Brake complied before, what was implemented, what is still open |
| [Brake-ICD-Analysis.md](Brake-ICD-Analysis.md) | stage 1: inventory, interfaces, signal groups, alarms, dependency graph, gap analysis, tooling changes (paths and names are those of the pre-BrakeSystem layout) |
| [Brake-ICD-Delta.md](Brake-ICD-Delta.md) | stage 2: what the runtime confirmed, corrected, added, removed, and what is still open (same note) |
| [analysis/INVENTORY.md](analysis/INVENTORY.md) | per-tag tables from `attach.jsonl` |
| [Brake-ICD-Manual-Merge.md](Brake-ICD-Manual-Merge.md) | generated skeleton + hand-written logic next to it (`C*Impl.*`): what was merged, 10 friction points (same note) |

## Layout

Every node owns `model/`; executable components also own `gen/` (generated, never edited), `src/` (hand-written) and `tests/`.
The folder path is the C++ namespace. Only `build/`, `templates/`, `tools/`, `runtime/` (dao stand-in), `exports/` and the evidence
`analysis/` are at the root.

```
Turbine/                              node Turbine (system)         Turbine/model/{Architecture,Datatypes}.kdl
  BrakeSystem/                        node BrakeSystem (function)   IBrakeSystem 1.0.0 = variant-neutral contract
    model/  Architecture Datatypes Variants Interface Signals Versioning  releases/
    gen/    Datatypes.h README.md     (enums and groups of the node)
    BrakeVariant1/                    hardware component            CBrakeVariant1 implements IBrakeVariant1 (extends IBrakeSystem)
      model/ gen/ src/ tests/
    BrakeApplyAllowedRotorSpeed/      component                     CBrakeApplyAllowedRotorSpeed implements IBrakeApplyAllowedRotorSpeed
      model/ gen/ src/
```

* `include "X.kdl"` names a file of the node's own `model/`; `child "Name"` names the sub-folder with `<Name>/model/Architecture.kdl`.
* Namespaces: `Turbine::BrakeSystem` (enums, `BrakeStatus`, `BrakePermissions`), `Turbine::BrakeSystem::BrakeVariant1::CBrakeVariant1`,
  `Turbine::BrakeSystem::BrakeApplyAllowedRotorSpeed::CBrakeApplyAllowedRotorSpeed`. The legacy `Turbine::BrakeVariant1` namespace is gone;
  legacy runtime tags (parameters, signals) are kept in the binding layer (`internalName`), so peers are not affected.
* Interfaces: `IBrakeSystem` provides 2 groups (9 signals). `IBrakeVariant1` extends it and adds 3 groups (15 signals), 20 standalone signals (17 gate outputs, `BrakeSupplyValveOpen`, 2 return states),
  56 parameters, 26 alarms, 32 required inputs (19 optional), 23 command candidates. `IBrakeApplyAllowedRotorSpeed` has 1 group and 3 parameters.
* Variant features are in `Turbine/BrakeSystem/model/Variants.kdl`.
* All interfaces are 1.0.0 drafts (no consumer pins them); the contracts before the restructuring are archived in
  `Turbine/BrakeSystem/BrakeVariant1/model/releases/archive/`.

## Signal groups

A group is declared on the signal: `signal "BrakeState" ... group="BrakeStatus" { ... }`. The signals of one node with the same group name,
in file order, form one port (a C++ struct, tag `Turbine/<node path>/<Group>`). An interface lists all signals of a group or none, members
share `sampleRateHz` and `timeoutMs`, and a signal with `gate` cannot be a member. Details and versioning rules:
[Brake-ICD-Compliance.md](Brake-ICD-Compliance.md) section 6, `templates/element-templates.kdl`.

## Requirement ids

`trace requirement="..."` holds one or several comma-separated ids and nothing else; test ids are harvested from `<component>/tests/`
and CI reports, never stored in the model. Where the ids come from (Visure or StaM SysML v2) is not decided: until then every element has a
placeholder `TBD-<NODE>` (one `REQ001` warning per node). `icd --requirements <ids.json|ids.csv> validate` turns unknown ids into errors
once a catalogue exists. Where an element came from (`attach=`, `source=`, `evidence=`, ...) is in `provenance`, which `icd trace` ignores.

## Tooling

`tools/` started as a copy of [`../fireprotection/tools`](../fireprotection/tools) and now also implements: the `model/ gen/ src/ tests/`
layout with `child` includes, groups derived from `group=`, `MAJOR.MINOR.PATCH` classification, releases under `<node>/model/releases/`,
the `TRC`/`REQ` rules, optional external inputs in the compatibility check, and the `gate` binding attribute. Behaviour (`Behavior.kdl`)
is rejected (`BEH000`): state machines and alarm supervision are native C++. The generator still emits the old component shape
(`dao::component_base` subclass with an `applicationStep()` hook, hand-written `C*Impl` subclass in `src/`); the `final` Ports/Adapter with
Inputs/Outputs structs is not implemented yet. The two tool copies have diverged on purpose until the format decision is made.

## Run

```bash
PY=/home/mrbel/software-interface-management/model/.venv/bin/python     # any python with ckdl + jinja2 (+ pyyaml for analysis/)
make                                           # validate, gen, gen --check, check, tests (tools/tests)
make scenarios                                 # build gen/ + src/ with -Werror and run the 56 component scenarios
$PY tools/icd.py validate && $PY tools/icd.py gen --check && $PY tools/icd.py check
```

Expected: `validate` 0 errors and 3 `REQ001` warnings (placeholder requirements); `check` passes.
`make evidence` only refreshes `analysis/data/runtime_evidence.json` (needs `currentRepo/`); `analysis/build_icd.py` and `extend_icd.py`
bootstrapped the first model, write the old layout and refuse to run without `ICD_REBUILD_DRAFT=1`.

## `currentRepo/` is not in git

`currentRepo/` holds the proprietary runtime sources (`phBrakeVariant1/`, `BrakeVariant1/` data-model yml, `DataModel/`, 550 MB). It is
git-ignored. Copy a checkout of those three folders into `brake/currentRepo/` to run `make evidence` or
`tools/tests/test_runtime_evidence.py`. Everything the model needs from it is already captured in the committed
[`analysis/data/runtime_evidence.json`](analysis/data/runtime_evidence.json); the other tests do not need it.

## Known issues

* The Python interpreter and `attach.jsonl` come from the sibling checkout `/home/mrbel/software-interface-management` (absolute path in `Makefile`).
* See [Brake-ICD-Compliance.md](Brake-ICD-Compliance.md) section 7 for what is still not compliant with the updated model.
