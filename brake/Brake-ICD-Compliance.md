# Brake vs. the updated Modular ICD Model

Reference: *Modular ICD Model* (Confluence, "Draft Architecture Proposal", PDF of 2026-12-18).
Compared against: the previous model description (`../fireprotection/docs/confluence-overview.md`), which is what `brake/` and `brake/tools` were built on.
Subject: `Turbine::BrakeVariant1` on branch `experiment/manual-merge` (nothing was changed in the model, tools or code for this review).

## 0. Status after the implementation

Implemented in `brake/` (scope: groups on signals, requirement handling, `Turbine::BrakeSystem` restructure, new layout):
C3 hierarchy, C4 layout, C5 `child` includes, C7 `MAJOR.MINOR.PATCH` and per-node `model/releases/`, C8 trace rules, C1 (behaviour rejected),
plus the signal grouping of section 6. Validation: 0 errors, 3 `REQ001` warnings; `icd check`, `gen --check` and 57 tests pass; 56 component
scenarios pass on the new layout.

Still open (section 7): C2 composition code generator (`final` Ports, Inputs/Outputs structs, `SignalView`, command dispatcher) and rewrite of
`CBrakeVariant1Impl` as `Logic::step()`, C6 SBOM `activeWhen` and present-checked ports, C9 `Security.kdl` / commands, facade, real requirement
ids, test harvesting by `icd trace`, removal of the dead behaviour code in `tools/`.

Rows of section 2 that changed: hierarchy, layout, `child`, definition files (groups, variants in the owning node), versioning, traceability and
the gen/src boundary are now compliant; code generation, variants, commands, Visure gate remain as described there.

Legend: ✅ compliant · ⚠️ partly · ❌ not compliant · ⛔ blocked on a decision outside this repo

## 1. What changed in the model

| # | Topic | Before | Now |
|---|---|---|---|
| C1 | Behaviour | `Behavior.kdl` (state machines, supervisions) generates `runBehavior()`; behaviour changes are MAJOR | **No executable behaviour in the model.** State machines, guards, alarm supervision and signal quality handling are native C++ |
| C2 | Code generation | Generated class with `applicationStep()` hook; hand-written subclass overrides it | **Composition**: generated `final` `<X>Ports` (Inputs/Outputs structs, `SignalView` with quality, `AlarmHandle`, command handler interface + role-checked `dispatchX`, `attachAll`, `readInputs`, `writeOutputs`) used by a plain C++ `<X>Logic::step(in, out, dt)` |
| C3 | Hierarchy | Variant is an architecture node and part of the namespace (`…::FireSuppression::Variant3::CFireSuppressionVariant3`) | **Namespace = functional path only** (`Turbine::FireProtection::FireSuppression`). A hardware generation is a component that *implements* the shared base interface (`IFireSuppression`; `IFireSuppressionGen3 extends IFireSuppression`) |
| C4 | Physical layout | Files of a node side by side; model, generated code and hand code mixed | Every component owns `model/`, `gen/`, `src/`, `tests/`; containers own only `model/`; `releases/` is under `<Node>/model/`; none of these folders at repo root |
| C5 | Include rollup | `include "<Child>/Architecture.kdl"` | `include` = local file in `model/`, **`child "<Name>"`** = `<Name>/model/Architecture.kdl` |
| C6 | Variants | Feature matrix and variant nodes | Variability by **binding time**: Post-Build (SBOM / commissioning parameters, `activeWhen: sbom == "…"`, primary), Link-Time (HW implementations of one base interface), Pre-Compile (rare). Gated signals become **optional / present-checked ports**. `icd validate` checks feature dependencies and mutual exclusions |
| C7 | Versioning | `MAJOR.MINOR` | **`MAJOR.MINOR.PATCH`**; doc/binding changes = PATCH. Transitive checks: datatype propagation, facade rollup snapshots (own `model/releases/`), immutability gate. "Tighten command security roles" = MAJOR; "add optional input" = MINOR |
| C8 | Traceability | `trace requirement= hazard= test=` in the model | **No test IDs in the model.** Only `trace.requirement`. Tests in `<Component>/tests/` tag themselves with requirement / element IDs; `icd trace` joins CI results (JUnit/CTest). Requirement IDs validated against Visure/STAM export. `icd trace` verifies the symbol exists in `gen/` |
| C9 | Command preconditions | Documentation, partly enforced by guards | Role checks = generated Security dispatcher; **operational preconditions = native C++ handler** |
| C10 | Safety path | not covered | `gen/` vs `src/` split for MISRA GEP/GRP, `-Wall -Wextra -Wpedantic -Werror`, immutable IDs, CI gates (`icd gen --check`, requirement validation) |
| C11 | Format | KDL | Format-agnostic metamodel (KDL 2.0 is the current front-end) |
| – | Unchanged | template layers (contract / binding / doc), `extends` / `requires` / `facade`, stable element IDs, `attach.jsonl` + `architecture.mmd` + `model.json` export, parameter tag `/Turbine/<path>/<Name>Px` | |

## 2. Brake compliance (review before the implementation)

Baseline from the existing tooling: `validate` 0 errors / 26 warnings, `gen --check` clean, `check` passes, 51 tests pass. This only proves conformance with the **old** model; `tools/` still implements it.

| Section | Requirement | Status | Finding in `brake/` |
|---|---|---|---|
| §1 Scope boundary (C1) | No behaviour in the model | ✅ | No `Behavior.kdl`; logic is hand-written C++ (`C*Impl.*`) |
| | | ⚠️ | The 26 `ALM002` warnings ("no supervision in Behavior.kdl") are an old-model rule; under the new model alarm raising is native C++ and the warning is wrong. `tools/` still has `statemachine` / `supervision` / `expr.py` / behaviour hash in `compat.py` |
| §2 Hierarchy (C3) | Namespace = functional path, variant not in namespace | ❌ | Node `BrakeVariant1` is `kind="variant"`; namespace is `Turbine::BrakeVariant1::CBrakeVariant1`. No functional node `Brake` and no base interface `IBrake`. Legacy `Turbine::Brake` (`CBrake`) already exists and is out of scope, so the target name needs a decision (see §4) |
| §2 Layout (C4) | `model/ gen/ src/ tests/` per component, none at root | ❌ | Generated `C*.h/.cpp`, hand-written `C*Impl.*` and all KDL sit in one folder per component. `tests/` and `releases/` are at the project root. Two components share one node via the `folder` extension (new layout: one leaf directory per component, node is a container with `model/` only) |
| §2 Include (C5) | `child` entries | ❌ | `include "CBrakeVariant1/Interface.kdl"` reaches into component folders; no `child` support in `tools/` |
| §3 Definition files | Optional files per node, mandatory `Architecture` | ⚠️ | Architecture, Datatypes, Interface, Signals, Parameters, Alarms, Variants, Versioning present. **`Commands.kdl` fully commented out, no `Security.kdl`** (23 command candidates, no roles). `Groups.kdl` / `signal-group` is a brake extension that is **not in the new definition**. `Variants.kdl` sits at the Turbine root, not in the owning node |
| §3 Layers | contract / binding / doc | ✅ | `templates/element-templates.kdl` has the same three layers; `internalName`, `gate`, `attach=` are binding/doc |
| §3 Alarms | Contract + metadata in model, logic in C++ | ✅ | 26 alarms with vmp ids, uuid, ack, iec, shutdown |
| §4 Interfaces | `requires`, `extends`, `facade` | ⚠️ | `requires IBrakeApplyAllowedRotorSpeed version="1.0"` ✅. No `extends` (needs a base `IBrake` once C3 is applied); no facade (optional) |
| §5 Variants (C6) | SBOM-gated elements, binding time, constraints | ⚠️ | The 7 features are post-build `Px_` switches, which matches the primary binding time, but they carry no `activeWhen`/SBOM key. No constraints: `SafetyProtocolBrakeControl` vs `DirectValveControl` and `ApplyErrorWarningMode` vs `ApplyErrorAlarmMode` are mutually exclusive in the runtime but not declared. 22 elements use `feature=`, yet the generated component **exposes and publishes every port** (friction M3), not optional/present-checked ones. BrakeType Variant 0/1/2/3 is the Link-Time case and is modelled as a namespace node instead |
| §6 Versioning (C7) | `MAJOR.MINOR.PATCH`, snapshots under `<Node>/model/releases/` | ⚠️ | Versions are 3-part, but `Versioning.kdl` still says `scheme="MAJOR.MINOR"`, `since` template comment says MAJOR.MINOR. Snapshots are in the root `releases/`. `compat.py` has no PATCH classification, no security-role rule, no facade rollup; datatype propagation is not implemented (only a type lookup) |
| §7 Codegen (C2) | `final` Ports adapter, composition, Inputs/Outputs, quality, command dispatcher | ❌ | `class C… : public dao::component_base` (not `final`) with `virtual applicationStep()`; hand-written `CBrakeVariant1Impl : CBrakeVariant1` overrides it (**1129 lines** of inheritance-based logic). No Inputs/Outputs structs, no `SignalView`/quality, no `AlarmHandle`, no `attachAll/readInputs/writeOutputs`, `kCommandCount = 0` (no dispatcher). The tagged [CBrakeApplyAllowedRotorSpeed.cpp](Turbine/BrakeVariant1/CBrakeApplyAllowedRotorSpeed/CBrakeApplyAllowedRotorSpeed.cpp) shows the old shape (`step()` calls `applicationStep()`, then publishes the group) |
| | Metadata tables, header with version + hash | ✅ | `kSignals`, `kParameters`, `kAlarms`, interface version, contract sha256 |
| §8 Traceability (C8) | Only `trace.requirement`; no test IDs; real requirement IDs | ❌ | **86 `test="BrakeVariant1Test.cpp:…"`** links in the model; **161 `REQ-BRK-TBD`** placeholders (would fail Visure validation). No test tagging in a component `tests/`; `icd trace` reads `trace.test` from the model |
| | Stable IDs | ✅ | 47 SIG, 59 PAR, 26 ALM, 23 CMD (candidates), 6 GRP |
| §9 Export | `attach.jsonl`, `architecture.mmd`, `model.json` | ✅ | present in `exports/`; will change with C3/C4 (paths, namespaces) |
| §10 Safety path | `gen/` vs `src/` boundary; `-Werror` | ❌ / ✅ | No boundary: generated and hand code in the same folder, so no separate GEP/GRP globs. `build.sh` compiles everything with `-Wall -Wextra -Wpedantic -Werror` ✅ |
| §11 CI gates | validate, `gen --check`, check, requirement validation | ⚠️ | First three pass (old rules). No requirement/Visure check, no test-report join |
| §12 Command preconditions (C9) | Roles in dispatcher, preconditions in C++ | ⛔ | Command roles undecided. The `command` template still treats `preconditions`/`response` as MAJOR contract attributes (the new text moves operational preconditions into C++); decide whether to keep them as documentation |
| §12 Parameter tags | `/Turbine/<path>/<Name>Px` | ⚠️ | Brake uses `/Turbine/BrakeVariant1/<Name>Px` (legacy tags, must not change). Moving the logical path to `Turbine::Brake` is safe for peers only because tags are binding-layer (`internalName`, PATCH) |

**Brake is not compliant with the new definition.** The ❌ rows (hierarchy, layout, `child` includes, code generation, traceability, gen/src boundary) are structural. It is a faithful instance of the previous model.

## 3. Why Brake diverges (cause, not blame)

1. It was made with the old generator, so C2 / C3 / C4 / C8 are inherited from the tooling, not from modelling choices.
2. Its experiment answered "can legacy code be described and merged by hand?" Friction items M1-M10 in [Brake-ICD-Manual-Merge.md](Brake-ICD-Manual-Merge.md) map onto the new model: M2 (no input status) = `SignalView` with quality (C2); M3 (gated ports not reflected) = present-checked ports (C6); M5 (commands not generated) = Security dispatcher (C2/C9); M10 (contract change does not break the build) = `Logic::step(in, out, dt)` takes generated structs, so a missing member fails to compile.
3. `signal-group`, `gate` and optional externals are legacy accommodations absent from the new text. The `Inputs/Outputs` structs of C2 are the new model's answer to "consistent snapshot"; groups may need to be kept as an agreed extension or mapped onto them.

## 4. Suggested migration (done up to the scope of section 0; each step kept `validate`/`check`/tests green)

1. **Tooling first** (`tools/`, templates, tests): add `child`, `model/` + `gen/` + `src/` + `tests/` layout, `MAJOR.MINOR.PATCH` classification, `Ports` generator (`final`, structs, `SignalView`, `AlarmHandle`, dispatcher), drop `test=` from the trace template, remove `ALM002`, `Behavior.kdl` and `applicationStep`. Port it to `fireprotection/tools` at the same time (the two copies are meant to converge).
2. **Brake model, mechanical**: `Versioning.kdl` scheme, drop `test=` (86), move files into `model/`, split `releases/`, add `child` nodes, make `BrakeVariant1` a component under a container node.
3. **Brake model, structural**: introduce functional node `Turbine::BrakeSystem` + `IBrakeSystem`, make `BrakeVariant1` a hardware component that extends it (§5, §6).
4. **Variants**: add `activeWhen` SBOM keys and the two mutual-exclusion constraints; generate present-checked ports for the 22 gated elements.
5. **Code**: rewrite `CBrakeVariant1Impl` as `CBrakeVariant1Logic::step(in, out, dt)` in `src/`, move scenario tests into the component `tests/` tagged with element IDs.
6. **Release**: freeze new snapshots (the contract changes only through C3 / signal-group mapping; everything else is PATCH).

## 5. Decisions

Decided:

* Functional node is **`Turbine::BrakeSystem`** (base interface `IBrakeSystem`); `BrakeVariant1` is a hardware component under it that extends it.
  `IBrakeSystem` holds the variant-neutral part (my proposal, to be confirmed by the brake owner): the groups `BrakeStatus` and `BrakePermissions`
  with their enums. Everything hydraulic stays in `IBrakeVariant1`.
* Signals stay groupable, **declared on the signal** (section 6). `signal-group` / `Groups.kdl` / `GRP-` ids are gone.
* `BrakeValves` was split: `BrakeDirectValves` (the three `DirectValveControl` signals) is a group, `BrakeSupplyValveOpen` is a standalone signal
  and is therefore published when it is set, not at the end of the cycle (friction M4).
* Requirement ids come from Visure or StaM (SysML v2), not yet defined: opaque strings, placeholders `TBD-<NODE>` (section 8).

Open:

* Command roles for `Security.kdl`.
* SBOM / feature key catalogue for `activeWhen`.
* Is `preconditions`/`response` of a command still a contract attribute?
* Confirm the split of the brake contract between `IBrakeSystem` and `IBrakeVariant1`.

## 6. Signal grouping declared at the signal (implemented)

A group is a name on each member signal. Same intent (one port, one consistent snapshot), one place to edit.

| Where | What changed |
|---|---|
| `templates/element-templates.kdl` | `signal-group` template removed; `group` (contract, `change="major"`) added next to `feature`; `provenance` (doc) added |
| `*/model/Signals.kdl` | `group="<Name>"` on 27 member signals (`BrakeStatus` 5, `BrakePermissions` 4, `BrakeDirectValves` 3, `SafetySystemRequests` 5, `BrakeDiagnostics` 7, `RotorSpeedLimit` 3); member order = order in the file |
| `*/Groups.kdl` | deleted; the group description is a comment above the first member |
| `*/model/Interface.kdl` | the signals are listed, not the group |
| `tools/icdlib/model.py` | `Model._derive_groups` builds the group from the signals (id `GRP-<node path>-<Group>`, tag `Turbine/<node path>/<Group>`); `effective_items` folds the members of a group into ONE `signal-group` item, so codegen, compat, export and the generated code see the same group port as before |
| `tools/icdlib/validate.py` | rules below |
| `tools/icdlib/compat.py` | the group is one interface item; a new member is MINOR for a provider, MAJOR for a receiver that lists the group; moving a signal in/out, renaming or reordering is MAJOR |

Rules: all members of a group are **listed all-or-none by an interface** (`GRP010`, provided and required: the group is the port, so a receiver
lists every member), members share `sampleRateHz` and `timeoutMs` (`GRP006`), a signal with `gate` cannot be a member (`GRP007`), the name is a C++
identifier (`GRP009`) and does not collide with a signal or parameter (`GRP005`), the port tag does not collide with a signal tag (`DUP002`), a
group is not listed as an interface item (`IFC011`), a single-member group (`GRP011`) and members with different `feature` (`GRP012`) are warnings.
Groups cannot span nodes by construction.

## 7. Still not compliant

| Topic | State | Next step |
|---|---|---|
| C2 code generation | generator still emits a `dao::component_base` subclass with `applicationStep()`; `C*Impl` subclass in `src/` (1129 lines) | `final` `<X>Ports` with Inputs/Outputs structs (groups become nested structs), `SignalView` + quality, `AlarmHandle`, command dispatcher; `Logic::step(in, out, dt)` |
| C6 variants | features have no `activeWhen`, no mutual-exclusion constraints, gated members are not present-checked | SBOM key catalogue, `VAR` rules, present flags in the generated structs |
| C9 commands | `Commands.kdl` commented out, no `Security.kdl` | roles decision |
| C8 requirements | placeholders `TBD-*` (3 warnings) | source (Visure / StaM), then `--requirements` |
| C8 tests | `icd trace` has no CI report join; `tests/` of a component is not harvested | JUnit/CTest ingestion, tag convention |
| facade | none | optional: `IBrake` facade over `IBrakeSystem` |
| tooling | behaviour code (`expr.py`, behaviour parts of codegen/compat/export, `BEH` rules) is dead since `Behavior.kdl` is rejected; the `fireprotection/tools` copy was not updated | remove with the generator rewrite; port the tool changes back |
| generated files | `gen/` also holds `Datatypes.h` and `README.md` of container nodes (extension: the model puts them in `gen/`, container nodes otherwise have only `model/`) | confirm with the model owner |
| analysis | `build_icd.py` / `extend_icd.py` write the old layout; guarded by `ICD_REBUILD_DRAFT=1` | retire or port |

## 8. Requirement IDs (Visure or StaM, source undecided; implemented)

* `trace requirement="..."` is an **opaque string** (no `REQ-` pattern): StaM SysML v2 ids may be qualified names or UUIDs. Several ids are
  comma-separated.
* Validation is a pluggable gate in `tools/`, not in the model: `icd --requirements <ids.json|ids.csv> validate` makes unknown ids an error (`REQ002`).
  Without a catalogue nothing is checked, and placeholders `TBD-<NODE>` give one `REQ001` warning per node.
* `trace` may only carry `requirement` (`TRC001` for `test=`, `TRC002` for other keys). Test ids are harvested from `<component>/tests/` and CI.
* The legacy provenance keys (`attach=`, `source=`, `evidence=`, `datamodel=`, `yml=`, `pmx=`) moved to a `provenance` doc-layer child; `icd trace` ignores it.
