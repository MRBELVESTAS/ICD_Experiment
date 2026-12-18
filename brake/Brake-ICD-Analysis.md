# ICD model of `CBrakeVariant1` and `CBrakeApplyAllowedRotorSpeed`

> Historical document (stage 1/2 of the first draft). Paths, namespaces (`Turbine::BrakeVariant1`) and the `signal-group` element are those of the layout before `Turbine::BrakeSystem`; see [README.md](README.md) and [Brake-ICD-Compliance.md](Brake-ICD-Compliance.md) for the current model.

Source: `software-interface-management/model/attach.jsonl`. Reference methodology: [`fireprotection`](../fireprotection).
**Scope (decided with the model owner):** only the two components of namespace `Turbine::BrakeVariant1`. `CBrake`
(`Turbine::Brake`) is out of scope and not modelled. No new functions, variants, facades or interfaces are invented; the
existing namespace is reused. Both components are modelled as **separate components with their own interface** in the same node
`Turbine::BrakeVariant1`; for this the ICD tooling was adapted to allow several components per node (§0.1).

> **Update - validated against the runtime implementation.** This document is the attach.jsonl baseline and is kept as written.
> The delta against `currentRepo/phBrakeVariant1` (what stays, what was corrected, added, removed, what is still open) is in
> [Brake-ICD-Delta.md](Brake-ICD-Delta.md). Statements below that the runtime contradicts: "no command attached" (§5), "unresolved class C /
> 8 inputs without counterpart" (§6), "probably one signal" (§6), alarm panel/log texts and 7 shutdown types (§5/§8), `sampleRateHz`, parameter
> placeholders and opaque enums (§8), the component cycle time. Pipeline: `make evidence` (build_icd.py → extend_icd.py).

| Marker | Meaning |
|---|---|
| ✅ | **Observed** in `attach.jsonl` (or measured by running the tools) |
| ⚠️ | **Inferred** from topology/naming, or taken from `combined_datamodel.json` |
| 💡 | **Recommended** ICD design |

## 0. Summary

```
Turbine
└─ BrakeVariant1   Turbine::BrakeVariant1   [variant]   IBrakeVariant1 1.0.0, IBrakeApplyAllowedRotorSpeed 1.0.0
    ├─ CBrakeVariant1                [component] implements IBrakeVariant1
    └─ CBrakeApplyAllowedRotorSpeed  [component] implements IBrakeApplyAllowedRotorSpeed
```

| | `IBrakeVariant1` 1.0.0 (`CBrakeVariant1`) | `IBrakeApplyAllowedRotorSpeed` 1.0.0 (`CBrakeApplyAllowedRotorSpeed`) |
|---|--:|--:|
| Signal groups provided (signals inside) | 5 (25) | 1 (3) |
| Signals provided individually | 0 | 0 |
| Parameters | 56 | 3 |
| Alarms | 26 | 0 |
| Required signals (all `external`) | 31 | 1 (`GeneratorTachoSpeed`) |
| `requires` | `IBrakeApplyAllowedRotorSpeed` 1.0 | – |
| Commands | 23 commented candidates | – |

* ✅ `icd validate` **0 errors** (26 `ALM002` warnings: alarms without a supervision expression, not recoverable from
  attach.jsonl), `icd gen --check` clean, `icd check` passes, 2 baselines frozen (`releases/`), 36 unit tests pass (incl. a `g++ -Werror` build and run of generated group code).
* ✅ The exported synthetic `attach.jsonl` reloads in SWIM with 0 errors. Inputs and parameters keep the original counts (`CBrakeVariant1` 31 in / 56 par, `CBrakeApplyAllowedRotorSpeed` 1 in / 3 par);
  the 25 + 3 outputs are now **5 + 1 group ports**, each typed with a generated C++ structure (e.g. `Turbine::BrakeVariant1::BrakeStatus`).
* ⚠️ Values without a source (parameter defaults/ranges/access, `timeoutMs`, cycle time, enum values, behaviour, command details)
  are explicit `// TODO` placeholders.
* ✅ Namespaces and component names are unchanged: `Turbine::BrakeVariant1::CBrakeVariant1` and `Turbine::BrakeVariant1::CBrakeApplyAllowedRotorSpeed`.

### 0.1 Tooling change: several components per node

Changed in `brake/tools/icdlib/` only (the reference `fireprotection` is untouched; its committed model gives identical results, see "Verification").

| Area | Before | After |
|---|---|---|
| `model.py` | `Node.component` (one dict; a 2nd `component` silently overwrote the 1st) | `Node.components` (list); `Model.components()` yields all; new `Model.supervisions_of(comp)` |
| Namespace | `node::component` | unchanged |
| Interface | one component → one interface | each component `implements` its own interface; elements stay owned by the node |
| Files | all files of the node in the node folder | optional `folder "X"` in a `component`: the component's `Interface/Signals/Parameters/Commands/Alarms.kdl` and its generated `.h/.cpp` live in the subfolder `X/`. **Pure file grouping**: the subfolder has no `Architecture.kdl`, so it is *not* a node and the namespace stays `node::component` |
| Supervisions (`Behavior.kdl`) | all supervisions of the node belong to *the* component | a supervision belongs to the component whose interface **provides the alarm**; used by validation, codegen and the contract snapshot |
| New checks | – | `ARC005` duplicate component name in a node · `ARC006` component name equals a child-node name (same namespace) · `ARC007` two components implement the same interface · `ARC008` an alarm supervision is provided by several components · `ARC009` `folder` is not an existing direct subfolder, or it holds an `Architecture.kdl` (that would make it a child node with a different namespace) · `ARC010` two components share a folder · `DUP003` `security`/`versioning` defined twice in a node (previously silently overwritten) · `INC002` orphan check now also covers component folders · `REF001` (reworded) supervision of an alarm that no component of the node provides |
| `codegen.py`, `compat.py`, `export.py` | single component | per-component `.h/.cpp`; snapshot hash per interface; `tree`, README, `model.json` (`components` list; `component` kept when exactly one), mermaid |

Verification ✅: on the **committed** FireProtection model, the modified tools give `validate` 0 errors/0 warnings, `gen --check` clean, `check` passes against the unchanged
release snapshots (same hashes), all 25 original unit tests pass, and the exports differ only by the added `components` key and the build path. New tests:
`tests/test_multi_component.py` (15 cases: two components keep their namespaces, own interface and generated files; the new error codes; supervision assignment;
a change in one component only affects its own snapshot; component folders: placement of files and generated code, no folder = node folder, missing folder, folder with a manifest, shared folder, orphan file, duplicate `versioning`). The generated code of FireProtection is byte-identical (`gen --check` clean). ⚠️ The working-tree edits in `fireprotection` (`signalsgroup`, `struct wind`) are not supported by the original tools either and were not used.

Deliverable map: 1 architecture §1 · 2 components §2 · 3 interfaces §3 · 4 signals §4 · 5–7 commands/parameters/alarms §5 ·
8 dependency graph §6 · 9 compatibility matrix §10 · 10 KDL §8 · 11 gaps §11 · 12 compliance §12 · 13 next steps §13.
Full per-tag tables: [`analysis/INVENTORY.md`](analysis/INVENTORY.md).

### 0.2 Tooling change: signal groups

A **signal-group** is a named, ordered structure of signals. An interface provides or requires it as **one item**; the receiver fetches all members together.
Implemented in `brake/tools/icdlib/` (+ templates, runtime stand-in); FireProtection output is unchanged (see Verification).

```kdl
// Groups.kdl                                                  // Interface.kdl (provider)            // Interface.kdl (receiver)
signal-group "BrakeStatus" id="GRP-BRV1-0001" since="1.0.0" {    provided { signal-group "BrakeStatus" }   requires interface="IBrakeVariant1" version="1.0"
    description "…"                                                                                          required { signal-group "BrakeVariant1::BrakeStatus" }
    internalName "Turbine/BrakeVariant1/BrakeStatus"     // tag of the one port (binding layer)
    signals "BrakeState" "BrakeExpectedState" "BrakeFeedbackApplied" …   // contract layer, ordered
}
```

| Topic | Rule |
|---|---|
| Definition | element kind `signal-group` (`Groups.kdl`, template in `element-templates.kdl`): `description`, `internalName`, `signals` (ordered `RefList:signal`), id/since/trace like any element. Counted as `G` in `tree`/`rollup` |
| Members | ordinary `signal` elements, defined in `Signals.kdl` with their own contract (type, unit, range, …). **Same node as the group** (`GRP002`), distinct (`GRP003`), **at most one group per signal** (`GRP004`), group name ≠ signal/parameter name (`GRP005`), all members share `sampleRateHz` and `timeoutMs` (`GRP006`) |
| Strict grouping | a grouped signal can only be provided/required through its group (`IFC009`); a group tag may not equal a signal tag (`DUP002`) |
| Interfaces | `signal-group` is a normal item: ownership (`IFC004`), `requires` lookup (`IFC005`), `extends`, optional; `external` is signals only (`IFC010`); an unknown item kind is now an error (`IFC008`) instead of a crash |
| Behaviour | members are readable/writable by name in `Behavior.kdl` expressions and `output` statements; they count as used (`IFC006`) |
| Compatibility | the snapshot stores the group and the **contract of every member**. Provider: members **appended** = MINOR; removed, reordered, inserted in the middle or renamed = MAJOR; a change of a member's contract is classified as for a signal (`ATTR-UNIT` …). **Receiver**: growth of a required group = MAJOR (every provider must supply it) |
| C++ | the structure is generated in the owner node's `Datatypes.h`; the component has one `dao::output<G>` / `dao::input<G>` per group and **no port or accessor per member signal**: members are read as `m_Group.get().Signal` and driven as `m_Group.edit().Signal` (`Behavior.kdl` expressions are translated accordingly); provided groups are **published once per cycle**, at the end of `step()` |
| Export | one port per group in the synthetic `attach.jsonl` (same tag provider↔receiver, so SWIM connects them); `trace` lists member signals with their group |

Verification ✅: `tests/test_signal_groups.py` (21 cases): all rules above, compatibility classification from the provider's and the receiver's side, and a **real build with
`g++ -std=c++17 -Wall -Wextra -Wpedantic -Werror` and run**: nothing is published before the cycle ends, then the receiver sees the whole structure, including a member driven by a state machine.
On the committed FireProtection model the new tools still give `validate` 0/0, `gen --check` clean, `check` passes, 25/25 original tests, and identical `rollup`, `trace` and `tree --elements`.
⚠️ The generated code only needs `dao::output<G>::edit()` (in-place access to the structure) from the stand-in `runtime/dao/component_base.h`; the real platform `dao` framework needs an equivalent.

---

## 1. Architecture hierarchy

✅ Observed in `attach.jsonl` (this namespace only):

```
Turbine::BrakeVariant1
 ├─ CBrakeVariant1                (23 supervision objects, 34 dao::state, 12 timers, 2 SubOprCtrl::COprState)
 │    └─ attaches app::component<IBrakeApplyAllowedRotorSpeed>  m_BrakeApplyAllowedRotorSpeed
 ├─ CBrakeApplyAllowedRotorSpeed  (the attached sub-component; its C++ interface IBrakeApplyAllowedRotorSpeed exists in the source)
 └─ CBrakeVariant1Deployment      (wrapper: app::component<CBrakeVariant1>; not modelled)
```

⚠️ **Node-type mapping.** The data does not declare node kinds. The ICD node is the namespace `BrakeVariant1` with `kind="variant"` (name
suffix, same convention as `FireSuppression::Variant3`). FireProtection's `subsystem`/`function` levels have no counterpart in the
existing namespaces and are **not invented**; consequently no `variant-point` can be declared (`VAR003` needs the variant node *below* the
node holding the variant point). Both components share the node because they share the namespace `Turbine::BrakeVariant1`. Stubs (`Sim::*`, `*Stub*`), test functions and the deployment wrapper are not ICD nodes.

---

## 2. Component inventory

| Component | Role | In / Out / Par | Supervisions | Other attaches | ICD placement |
|---|---|--:|--:|---|---|
| `CBrakeVariant1` ✅ | production | 31 / 25 / 56 | 23 | 34 states, 12 timers, 2 operation-state objects, 1 sub-component | node `BrakeVariant1`, component 1, implements `IBrakeVariant1` |
| `CBrakeApplyAllowedRotorSpeed` ✅ | production (sub-component) | 1 / 3 / 3 | 0 | – | node `BrakeVariant1`, component 2, implements `IBrakeApplyAllowedRotorSpeed` |

Context (not in scope): the file also holds 25 other Brake-related components (`CBrake`, stubs, Sim, test functions) listed in
[INVENTORY.md §1](analysis/INVENTORY.md).

SWIM's `component.ports` reports 28 inputs for `CBrakeVariant1` against 31 in the raw pass ✅: it omits `OperationManager/MainTurbineState`,
`ProductionControllerMainState` and `RotorLockSystemPosition`. ⚠️ Likely a system-wide type conflict for these tags (SWIM README); they are kept and flagged.

---

## 3. Interface inventory

| Interface | Version | Owner (provider owns the version) | Provider component | Requires | Consumers | Provides (G/P/A) | Required |
|---|---|---|---|---|---|---|---|
| `IBrakeVariant1` (`IF-BRV1`) | 1.0.0 | `Turbine::BrakeVariant1` | `CBrakeVariant1` | `IBrakeApplyAllowedRotorSpeed` 1.0 (composition) | ✅ `BrakeFeedbackApplied` is input of `CTurnerGearVariant1_dao`, `CPiRM_dao`, `CSafetyApplicationVariant4/6/7`; others only Sim/test | 5 groups (25 signals) / 56 / 26 | 31 external |
| `IBrakeApplyAllowedRotorSpeed` (`IF-BRS`) | 1.0.0 | `Turbine::BrakeVariant1` | `CBrakeApplyAllowedRotorSpeed` | – | ✅ `CBrakeVariant1` (attaches `app::component<IBrakeApplyAllowedRotorSpeed>`) | 1 group (3 signals) / 3 / 0 | 1 external |

The names follow the FireProtection convention *"I" + component name without "C"*; `IBrakeApplyAllowedRotorSpeed` is the existing C++ interface type ✅. 💡 The version `1.0.0` is an assumption: attach.jsonl has no interface version
(the datamodel's `master.2341` is a release string).

---

## 4. Signal inventory

**Provided (outputs) ✅** (`CBrakeVariant1` 25 + `CBrakeApplyAllowedRotorSpeed` 3 signals) - direction from the SWIM signature class (`dao::output`, `signals::SOutputAndStatus[Derived]`). **Proposal ⚠️/💡:** they are provided as 6 signal groups (grouping inferred from the names, *not* in attach.jsonl; the group name is also the tag of the new port):

| Group (proposal) | Signals |
|---|---|
| `BrakeStatus` – brake state | `BrakeState`, `BrakeExpectedState`, `BrakeFeedbackApplied` *(derived)*, `BrakeFeedbackReleased`, `BrakeOperationRequest` |
| `BrakePermissions` | `BrakeApplyAllowed`, `BrakeReleaseAllowed`, `BrakeApplyNotAllowedReason`, `BrakeReleaseNotAllowedReason` |
| `BrakeValves` | `BrakeApplyValve1Open`, `BrakeApplyValve2Open`, `BrakeDrainValveOpen`, `BrakeSupplyValveOpen` |
| `SafetySystemRequests` – to safety system | `SafetySystemBrakeManualControlRequest`, `SafetySystemBrakeApplyRequest`, `SafetySystemBrakeApplyValve1ManualOpenRequest`, `…Valve2ManualOpenRequest`, `SafetySystemBrakeDrainValveManualOpenRequest` |
| `BrakeDiagnostics` | `ActivationCounter`, `BrakeAccDrainingCounter`, `RunningNumberOfSupplyValveActivations`, `RunningNumberOfBrakeAccDrainingActivations`, `AccDrainingActive`, `TurbineControlBrakeApplied`, `BrakeAccumulatorPressTooHigh` |
| `RotorSpeedLimit` – *`CBrakeApplyAllowedRotorSpeed`* (own interface) | `RotorSpeedTooHigh`, `FilteredRotorSpeed`, `BrakeApplyRotorSpeedMax` |

**Required (inputs) ✅** (`CBrakeVariant1` 31 + `CBrakeApplyAllowedRotorSpeed` 1): valve circuit-breaker / fault feedbacks (6), thermistor and wear indicators (6), `BrakeAccumulatorPress`, `BrakePress`,
`SafetySystemBrake{Applied, AppliedEPitchActivate, ApplyAllowed, ApplyFailReason, ReleaseAllowed, ReleaseFailReason}`, `BrakeRotorSpeedTooHigh`,
`BrakeManualSwitchApplied`, `BrakeApplyValve1/2Opened`, `BrakeDrainValveOpened`, `BrakeTestInProgress`, `RotorLockSystemPosition`,
`ProductionControllerMainState`, `OperationManager/MainTurbineState`, `OperationManager/MainTurbineCommandOutput`, `WindSpeedExpMean100s`,
`CBrakeApplyAllowedRotorSpeed`: `GeneratorTachoSpeed`.

⚠️ Descriptions, IEC paths and rates exist for 15 of the 28 provided signals via exact datamodel tag match; the other 13 have `TODO` descriptions.
Types are the C++ types of the attach call ✅ (`bool`, `halo::si::pressure`, enum classes `EBrakeState`, …).

---

## 5. Commands, parameters, alarms

**Commands.** ✅ `CBrakeVariant1` attaches no command (the 20 `command::cmds` attach calls in this area are in Sim components such as
`CBrakeVariant1SafetySystemSim`). ⚠️ `combined_datamodel.json` lists 24 brake command interfaces (valve open/close, apply/release, valve test control,
`ManCommand`s); 23 are carried as **commented candidates** `CMD-BRV1-0001…` in `Commands.kdl` (one `BrakeVariant2` pump command excluded). A valid
`command` needs preconditions, response and `Security.kdl` roles that nothing provides. ⚠️ Ownership is unconfirmed: only 2 of the 24 interface paths
contain `BrakeVariant1`, the rest use the prefix `Brake/`.

**Parameters.** ✅ 59 tagged `dao::parameter` calls: 56 in `CBrakeVariant1` + 3 in `CBrakeApplyAllowedRotorSpeed` (own interface: `GearRatio`, `BrakeApplyRotorSpeedMax`,
`RotorSpeedMeanTime`); 3 more untagged `parameter_base` calls cannot be modelled. Types: 20 time, 17 pressure, 11 bool, 7 unsigned int, 1 each volume-flow,
string, float, angular velocity. ⚠️ The datamodel has no entry for any `…Px` tag, so defaults/ranges/access/persistence are placeholders.

**Alarms.** ✅ 23 `CSupervisionObject` attach calls (`/Turbine/BrakeVariant1/<Name>Sx`). ⚠️ The datamodel `$.Supervisions` confirm all 23 and add 3 with a
`/Turbine/BrakeVariant1/` name but no attach call (26 alarms). The datamodel provides UUID, ids, initial type, acknowledgement, shutdown reaction (11 `PauseSlow`,
8 `StopSlow`, 7 `Run`→`none`), IEC category, texts and engineering system, which map 1:1 onto the ICD `alarm` template. 2 alarms (`BrakeSignalFault`,
`BrakeAppliedInProductionState`) are shared with `BrakeVariant2` in the datamodel (same UUID). **7 datamodel alarms with only `/Turbine/Brake/…` names
are excluded** (4 belong to `CBrake`; `BrakeHot`, `BrakeNotApplied`, `BrakeNotReleased` are shared with `BrakeVariant2` but have no `BrakeVariant1` name or attach
evidence). Vocabulary gaps: `StopSlow` added as `stop-slow`; `WarningTimeoutSeconds = -1` cannot be a `Period` (attribute omitted for 7 alarms).

---

## 6. Dependency graph

### 6.1 Interface level (modelled)

```
IBrakeVariant1 1.0.0 (CBrakeVariant1) ──requires interface="IBrakeApplyAllowedRotorSpeed" version="1.0"──▶ IBrakeApplyAllowedRotorSpeed 1.0.0 (CBrakeApplyAllowedRotorSpeed)
                                          ✅ composition evidence: app::component<IBrakeApplyAllowedRotorSpeed> attached by CBrakeVariant1
```

This is the only dependency edge between ICD interfaces ✅ (same node, same namespace). Neither interface has an `extends`; all 32 required signals come from outside the model.
⚠️ The edge is a composition, not a signal flow: no signal of `IBrakeApplyAllowedRotorSpeed` is consumed by `IBrakeVariant1` in attach.jsonl.

### 6.2 Signal flows ✅ (same-tag join over the whole attach.jsonl)

```
INPUTS to CBrakeVariant1                                                    OUTPUTS of CBrakeVariant1
Turbine::WIS (CWIS_dao) ── WindSpeedExpMean100s ─────────▶                  ── BrakeFeedbackApplied ─▶ Hydraulics::TurnerGear::Variant1 (CTurnerGearVariant1_dao)
Turbine::ProdCtrl (CPSC_dao) ── ProductionControllerMainState ─▶                                       PitchCtrl::CPiRM_dao
OperationManagerImpl ── MainTurbineState, MainTurbineCommandOutput ─▶                                  SafetySystem::Variant4 (CSafetyApplicationVariant4/6/7)
Turbine::Sys8000MissingSignals ── SafetySystemBrakeApplyFailReason ─▶       ── 5 × SafetySystemBrake…Request, BrakeApplyValve1/2Open, BrakeDrainValveOpen,
IO layer (no component) ── 26 tags ─▶                                          BrakeSupplyValveOpen ─▶ Sim only (CBrakeVariant1SafetySystemSim, CBrakeVariant1Sim, hydraulic Sim stubs)
```

Shortest production cycle ✅: `CBrakeVariant1 ─BrakeFeedbackApplied (in group BrakeStatus)▶ CSafetyApplicationVariant6 ─SafetySystemPitchControlReleased▶ CPSC_dao ─ProductionControllerMainState▶
CBrakeVariant1` (inside a strongly connected set of 132 production components). Feedback signals must therefore stay flows, not `requires` edges.

### UNRESOLVED INPUTS (32 distinct tags)

| Class | Tags | Reason |
|---|---|---|
| **A. Production provider exists, no ICD interface (5) ✅** | `WindSpeedExpMean100s` (`CWIS_dao`), `ProductionControllerMainState` (`CPSC_dao`), `OperationManager/MainTurbineState`, `OperationManager/MainTurbineCommandOutput` (`COperationManager`), `SafetySystemBrakeApplyFailReason` (`CSys8000MissingSignals`) | other subsystems' interfaces/versions do not exist, so nothing can be pinned; modelled as `Turbine::<Subsystem>::<tag>` externals |
| **B. IO-layer signals, no producing component (26) ⚠️** | 10 with a Sim port provider: `BrakeAccumulatorPress`, `BrakePress`, `BrakeThermistorOK`, `SafetySystemBrakeApplied`, `SafetySystemBrakeReleaseFailReason`, `RotorLockSystemPosition`, `BrakeApplyValve1/2Opened`, `BrakeDrainValveOpened`, `GeneratorTachoSpeed` · 8 injected by `CDigitalSensorSim` commands of the same name in `CBrakeVariant1SafetySystemSim`: `SafetySystemBrakeApplyAllowed`, `…ReleaseAllowed`, `…AppliedEPitchActivate`, `BrakeRotorSpeedTooHigh`, `BrakeManualSwitchApplied`, `BrakeApplyValve1/2Faulty`, `BrakeDrainValveFaulty` · **8 with no counterpart anywhere**: `BrakeApplyValve1CBOk`, `BrakeApplyValve2CBOk`, `BrakeDrainValveCBOk`, `BrakeThermistor1Ok`, `BrakeThermistor2Ok`, `BrakeWearIndicatorOK`, `BrakeWearIndicator1Ok`, `BrakeWearIndicator2Ok` | datamodel `Sources` are IO hardware paths (`IO/…/IOSignals/<tag>`); modelled as `Turbine::IoLayer::<tag>` (same precedent as `RawNacelleSmokeObscuration` in FireProtection) |
| **C. Fully unresolved (1) ❌** | `BrakeTestInProgress` | only `CBrakeVariant1TTFStub` (Sim) and `CBrakeTestFunction` (test code that outputs it); no production provider; modelled as `Turbine::Unresolved::BrakeTestInProgress` |

### UNRESOLVED OUTPUTS (28 signals, provided as 6 groups)

Classification is per signal (from the same-tag join over attach.jsonl). With grouping, the legacy per-signal tags disappear and the group tag is new: **no existing consumer is connected to a group port until it is migrated** (see §11).

| Class | Count | Signals |
|---|--:|---|
| Production consumer found ✅ | 1 | `BrakeFeedbackApplied` |
| Only Sim/test consumers | 10 | 5 `SafetySystemBrake…Request`, `BrakeApplyValve1Open`, `BrakeApplyValve2Open`, `BrakeDrainValveOpen`, `BrakeSupplyValveOpen`, `BrakeApplyAllowed` (test function) |
| **No consumer of any kind** | 17 | `BrakeState`, `BrakeExpectedState`, `BrakeReleaseAllowed`, both `…NotAllowedReason`, `BrakeOperationRequest`, `BrakeFeedbackReleased`, 7 counters/flags, and all 3 outputs of `CBrakeApplyAllowedRotorSpeed` (`RotorSpeedTooHigh`, `FilteredRotorSpeed`, `BrakeApplyRotorSpeedMax`) |

⚠️ "No consumer" means *unknown consumer*: HMI/SCADA, data logging and C++-interface consumers are invisible to attach.jsonl.
`RotorSpeedTooHigh` (output of `CBrakeApplyAllowedRotorSpeed`, tag `Turbine/BrakeVariant1/…`) and the input `BrakeRotorSpeedTooHigh` of `CBrakeVariant1` have different tags but are probably one signal: the pairing
presumably travels through the C++ sub-component interface ⚠️ (not visible in attach.jsonl).

---

## 7. Folder structure (compliant with fireprotection)

```
brake/
├─ Turbine/
│  ├─ Architecture.kdl  Datatypes.kdl           root manifest; shared quantity types + foreign enums (codegen resolves external input types from the root scope)
│  └─ BrakeVariant1/                            namespace Turbine::BrakeVariant1
│      ├─ Architecture.kdl  Datatypes.kdl  Versioning.kdl  README.md      node-level files (shared by both components)
│      ├─ CBrakeVariant1/                      component folder, NOT a namespace
│      │   ├─ Interface.kdl  Signals.kdl  Groups.kdl  Parameters.kdl  Commands.kdl  Alarms.kdl
│      │   └─ CBrakeVariant1.h  CBrakeVariant1.cpp                        (generated)
│      └─ CBrakeApplyAllowedRotorSpeed/        component folder, NOT a namespace
│          ├─ Interface.kdl  Signals.kdl  Groups.kdl  Parameters.kdl
│          └─ CBrakeApplyAllowedRotorSpeed.h  CBrakeApplyAllowedRotorSpeed.cpp  (generated)
├─ releases/   Turbine.BrakeVariant1.IBrakeVariant1@1.0.0 and …IBrakeApplyAllowedRotorSpeed@1.0.0 contract snapshots
├─ exports/    model.json, attach.jsonl (synthetic, SWIM-loadable), architecture.mmd
├─ analysis/   extract_attach.py, build_icd.py, make_inventory.py, data/*.json, INVENTORY.md
├─ tests/      test_multi_component.py  test_signal_groups.py
└─ tools/      copied from fireprotection and adapted (§0.1, §0.2);  templates/ runtime/ Makefile unchanged
```

**Justification.** Folder = namespace for *nodes*, so `Turbine/BrakeVariant1/` is the only node folder that keeps the existing namespace. A subfolder with its own `Architecture.kdl`
(`BrakeVariant1/CBrakeVariant1/`) would be a child node and change the namespace to `Turbine::BrakeVariant1::CBrakeVariant1::CBrakeVariant1`, so the per-component folders are plain
file groups declared with `folder` (§0.1). Files that the ICD loads once per node stay at node level: `Datatypes.kdl` (shared enums; the group structures are generated into the node's `Datatypes.h`), `Versioning.kdl` and, later, `Security.kdl` (single-valued, hence `DUP003`).
Elements are still owned by the node. Enums live in the node's `Datatypes.kdl`; quantity types and foreign enums that appear in *external* inputs
(`Speed`, `AngularVelocity`, `VolumeFlowRate`, `Integer`, `ProdCtrlMainState`, `MainCommandType`, `MainStateType`) must be in the root `Datatypes.kdl`, because
codegen resolves external types from the root scope.

---

## 8. Draft ICD files

Generated by [`analysis/build_icd.py`](analysis/build_icd.py) into [`Turbine/`](Turbine). IDs: `SIG/PAR-BRV1-nnnn` (25 / 56), `GRP-BRV1-nnnn` (5 groups) and `ALM-BRV1-nnnn` (26), `CMD-BRV1-nnnn` (23 candidates) for `CBrakeVariant1`; `SIG/PAR-BRS-nnnn` (3 / 3) for
`CBrakeApplyAllowedRotorSpeed`; interfaces `IF-BRV1`, `IF-BRS`.

```kdl
// Turbine/Architecture.kdl
node "Turbine" kind="system" version="1.0.0" {
    include "Datatypes.kdl"
    include "BrakeVariant1/Architecture.kdl"
}

// Turbine/BrakeVariant1/Architecture.kdl
node "BrakeVariant1" kind="variant" version="1.0.0" {
    component "CBrakeVariant1" {
        implements "IBrakeVariant1"
        folder "CBrakeVariant1"  // files of this component; the namespace stays Turbine::BrakeVariant1::CBrakeVariant1
        cycleMs 100  // TODO: cycle time is not recorded in attach.jsonl (placeholder)
    }
    component "CBrakeApplyAllowedRotorSpeed" {
        implements "IBrakeApplyAllowedRotorSpeed"
        folder "CBrakeApplyAllowedRotorSpeed"
        cycleMs 100  // TODO: cycle time is not recorded in attach.jsonl (placeholder)
    }
    include "Datatypes.kdl"
    include "CBrakeVariant1/Interface.kdl"   include "CBrakeVariant1/Signals.kdl"   include "CBrakeVariant1/Groups.kdl"   include "CBrakeVariant1/Parameters.kdl"
    include "CBrakeVariant1/Commands.kdl"    include "CBrakeVariant1/Alarms.kdl"
    include "CBrakeApplyAllowedRotorSpeed/Interface.kdl"  include "CBrakeApplyAllowedRotorSpeed/Signals.kdl"  include "CBrakeApplyAllowedRotorSpeed/Groups.kdl"  include "CBrakeApplyAllowedRotorSpeed/Parameters.kdl"
    include "Versioning.kdl"
}

// Turbine/BrakeVariant1/CBrakeVariant1/Interface.kdl  and  …/CBrakeApplyAllowedRotorSpeed/Interface.kdl
interface "IBrakeVariant1" id="IF-BRV1" since="1.0.0" version="1.0.0" {
    requires interface="IBrakeApplyAllowedRotorSpeed" version="1.0"  // composition (attach.jsonl)
    provided {
        signal-group "BrakeStatus"  signal-group "BrakePermissions"  signal-group "BrakeValves"
        signal-group "SafetySystemRequests"  signal-group "BrakeDiagnostics"                       // 5 groups = the 25 signals
        parameter "BrakeReleasePressureMinLimit"  …                                               // 56 parameters
        alarm "BrakeWorn"  …                                                                      // 26 alarms
    }
    required {
        signal "Turbine::WIS::WindSpeedExpMean100s" external=#true type="Speed"                    // provider in attach.jsonl
        signal "Turbine::IoLayer::BrakeApplyValve1CBOk" external=#true type="Boolean"              // IO layer (datamodel)
        signal "Turbine::Unresolved::BrakeTestInProgress" external=#true type="Boolean"            // UNRESOLVED
        …                                                                                          // 31 required
    }
}
interface "IBrakeApplyAllowedRotorSpeed" id="IF-BRS" since="1.0.0" version="1.0.0" {
    provided { signal-group "RotorSpeedLimit"   // = RotorSpeedTooHigh, FilteredRotorSpeed, BrakeApplyRotorSpeedMax
               parameter "GearRatio"  parameter "BrakeApplyRotorSpeedMax"  parameter "RotorSpeedMeanTime" }
    required { signal "Turbine::IoLayer::GeneratorTachoSpeed" external=#true type="AngularVelocity" }
}
```

```kdl
// CBrakeVariant1/Groups.kdl (generated; the member signals stay in Signals.kdl)
signal-group "BrakeStatus" id="GRP-BRV1-0001" since="1.0.0" {
    description "PROPOSAL (grouping inferred from signal names, not in attach.jsonl): brake state, expected state, feedback and operation request"
    internalName "Turbine/BrakeVariant1/BrakeStatus"          // tag of the single port
    signals "BrakeState" "BrakeExpectedState" "BrakeFeedbackApplied" "BrakeFeedbackReleased" "BrakeOperationRequest"
    trace requirement="REQ-BRK-TBD" origin="proposal"
}
```

```kdl
// Signals.kdl of each component folder - one derived signal with datamodel enrichment (CBrakeVariant1/), one of the second component (CBrakeApplyAllowedRotorSpeed/)
signal "BrakeFeedbackApplied" id="SIG-BRV1-0018" since="1.0.0" {
    description "Feedback signal from the brake pressure switch hardware."          // datamodel, exact tag match
    internalName "BrakeFeedbackApplied"                                             // attach tag
    internalPath "IO.Digital.Input.S208"                                            // datamodel AP.Path
    type "Boolean"  unit "none"  timestamp #false
    quality "good" "invalid"  // TODO: confirm (status signal exists)
    sampleRateHz 0  // TODO: no sample rate source
    timeoutMs 0  // TODO: no timeout source
    trace requirement="REQ-BRK-TBD" attach="application/phBrakeVariant1/Source/BrakeVariant1/BrakeVariant1.cpp:1918:3"
}
// ---- CBrakeApplyAllowedRotorSpeed (IBrakeApplyAllowedRotorSpeed)
signal "RotorSpeedTooHigh" id="SIG-BRS-0001" since="1.0.0" {
    description "TODO: description (no source)"
    internalName "Turbine/BrakeVariant1/RotorSpeedTooHigh"
    type "Boolean"  unit "none"  …
    trace requirement="REQ-BRK-TBD" attach="…/BrakeApplyAllowedRotorSpeed.cpp:58:3"
}

// Parameters.kdl
parameter "BrakeReleasePressureMinLimit" id="PAR-BRV1-0001" since="1.0.0" {
    internalName "Turbine/BrakeVariant1/BrakeReleasePressureMinLimitPx"
    type "Pressure"  unit "bar"
    default 0.0  // TODO: real default unknown (placeholder)
    access "RestrictedWrite"  // TODO: unknown
    persistent #true  // TODO: unknown
    trace requirement="REQ-BRK-TBD" attach="…/BrakeVariant1.h:205:3"
}
```

Alarms (`Alarms.kdl`) are complete (UUID, ids, ack, shutdown, IEC, texts from the datamodel; `trace … evidence="attach.jsonl Supervision attach"` or
`"combined_datamodel.json only"`). `Commands.kdl` is comment-only. 28 signals (15 datamodel-enriched) in 6 groups, 59 parameters, 26 alarms, 32 external required signals, 2 interfaces.

---

## 9. Versioning model

| Interface | Version | Owner | Provider component | Consumers | Dependency declarations |
|---|---|---|---|---|---|
| `IBrakeApplyAllowedRotorSpeed` | 1.0.0 (assumed) | `Turbine::BrakeVariant1` | `CBrakeApplyAllowedRotorSpeed` | `CBrakeVariant1` ✅ | none (1 `external=#true`) |
| `IBrakeVariant1` | 1.0.0 (assumed) | `Turbine::BrakeVariant1` | `CBrakeVariant1` | `CTurnerGearVariant1_dao`, `CPiRM_dao`, `CSafetyApplicationVariant4/6/7` (⚠️ same tag, no ICD interface) | `requires interface="IBrakeApplyAllowedRotorSpeed" version="1.0"`; 31 `external=#true` |

`Versioning.kdl` records `release "1.0.0" … baseline=#true` for each interface; `icd snapshot` froze both contracts (hash-checked by `icd check`). Each component versions independently (the member list of each group is part of the contract: appending a signal is MINOR, removing or reordering is MAJOR, §0.2):
changing `IBrakeApplyAllowedRotorSpeed` does not touch the snapshot of `IBrakeVariant1` (`requires` stores only the minimum version; tested). No `requires` toward other subsystems can be written yet: every provider is
either outside the model (A, B) or missing (C).

---

## 10. Compatibility matrix

Rule (`validate.compatible`): same MAJOR and provider MINOR ≥ required MINOR. Only **one** edge between ICD interfaces exists; the other rows document why nothing else is version-checkable.

| Provider interface | Version | Consumer interface | Required version | Compatible |
|---|---|---|---|---|
| `IBrakeApplyAllowedRotorSpeed` | 1.0.0 | `IBrakeVariant1` (`requires`) | 1.0 | ✅ Yes (1 = 1, 0 ≥ 0) |
| 5 production providers (WIS, ProdCtrl/PSC, OperationManager, Sys8000MissingSignals) | none | `IBrakeVariant1` | – | ⚠️ unresolved: provider has no ICD interface |
| `Turbine::IoLayer` (26 tags) | – | `IBrakeVariant1` (25), `IBrakeApplyAllowedRotorSpeed` (`GeneratorTachoSpeed`) | – | ⚠️ unresolved: IO layer not modelled |
| `Turbine::Unresolved::BrakeTestInProgress` | – | `IBrakeVariant1` | – | ❌ no production provider found |
| `IBrakeVariant1` (`BrakeStatus` group, contains `BrakeFeedbackApplied`) | 1.0.0 | TurnerGear V1, PitchCtrl `CPiRM`, SafetySystem V4/V6/V7 | – | ⚠️ unresolved: consumers have no ICD interface / required version |

✅ Tooling result: `validate` 0 errors, `check` passes; the one `requires` is checked by `VER010` (version) and the interface lookup.

---

## 11. Gap analysis

| Category | Finding | Evidence | Impact |
|---|---|---|---|
| **Missing providers** | 5 inputs have a production provider without an ICD interface; 26 are IO-layer signals (8 with no counterpart anywhere); 1 has no production provider | §6 | No `requires` edge can be declared or version-checked; the contract has no verified inputs |
| **Missing consumers** | 27 of 28 outputs have no production consumer; consumers of `BrakeFeedbackApplied` have no ICD interface | §6 | No impact analysis ("who breaks if `BrakeState` changes?") |
| **Unresolved inputs** | `BrakeTestInProgress` (no production provider) | §6 C | `external=#true` needs only a type, so `icd` accepts it silently |
| **Unresolved outputs** | 17 outputs with no consumer of any kind (3 are outputs of `CBrakeApplyAllowedRotorSpeed`) | §6 | Dead surface or hidden consumers |
| **Duplicate signals** | `BrakeDrainValveOpen` and `BrakeFeedbackReleased` are also attached as outputs by the out-of-scope `CBrake`; inputs `BrakeThermistorOK`, `WindSpeedExpMean100s`, `SafetySystemBrakeApplied`, `GeneratorTachoSpeed` are also inputs of `CBrake` | ✅ same-tag join | The ICD is correct for this scope; if `CBrake` is ever modelled, one owner per output is required (DUP002) |
| **Ambiguous ownership** | (a) 3 datamodel alarms and the 24 command interfaces use the prefix `Brake/` or `/Turbine/Brake/` - unclear whether `BrakeVariant1` owns them; (b) 2 alarms shared with `BrakeVariant2`, which has no component in attach.jsonl; (c) mixed path prefixes (`Brake/ApplyValve1Command` vs `Turbine/BrakeVariant1/ApplyValve2Command`) | ⚠️ | Excluded 7 alarms may belong to this interface; command candidates are unconfirmed |
| **Sub-component interface** | `IBrakeApplyAllowedRotorSpeed` has 3 outputs nobody consumes and one composition edge from `IBrakeVariant1`; `RotorSpeedTooHigh` ↔ `BrakeRotorSpeedTooHigh` pairing is not visible | ✅ / ⚠️ | If the sub-component is an implementation detail, its interface should perhaps stay internal; today it is a separately versioned contract |
| **Grouping / legacy compatibility** | the 6 groups are a proposal; the port tag changes from 25 + 3 signal tags to 6 group tags. `BrakeFeedbackApplied` has 5 production consumers (`CTurnerGearVariant1_dao`, `CPiRM_dao`, `CSafetyApplicationVariant4/6/7`) that read it individually; wiring and C++ interfaces of those consumers must change to read `BrakeStatus` | ✅ consumers / ⚠️ proposal | Do not roll the groups out before the consumer owners agree |
| **Group stability** | adding a signal to a group is MINOR for providers but MAJOR for receivers that `required` the group; a group mixing signals with different change rates couples their consumers | ⚠️ | Keep groups small and functional; share rate/timeout (`GRP006`) |
| **Potential cyclic dependencies** | `CBrakeVariant1 → CSafetyApplicationVariant6 → CPSC_dao → CBrakeVariant1`; Sim loop with `CBrakeVariant1SafetySystemSim` | ✅ SCC | Must be modelled as flows, not `requires` |
| **Versioning risks** | no version in the source (1.0.0 assumed); placeholders frozen in the 1.0.0 baseline; PATCH ignored by `vtuple`; externals unpinned; provider→consumer snapshot copy-coupling once consumers exist | `Versionning.md` | Replacing placeholders after release is a contract change |
| **Type risks** | 3 inputs dropped by SWIM for type conflicts; `GeneratorTachoSpeed` appears with two aliases of the same dimension in different TUs | ✅ | Wrong `type` on cross-subsystem signals |
| **Traceability gaps** | `REQ-BRK-TBD` everywhere; 13 of 28 signals and 59/59 parameters without datamodel metadata; 3 alarms without attach evidence; no `Behavior.kdl` (34 state names only) → 26 `ALM002` warnings | validator | No behaviour codegen, no requirement/test links; the `BrakeTestFunction` / `BrakeTestVariant1TestFunction` tests are the likely `test=` links but unmapped |
| **Placeholders** | cycle time, parameter defaults/ranges/access, `timeoutMs`, 4 own + 3 foreign opaque enums, SI-inferred units for `Speed`, `VolumeFlowRate` | ⚠️ | Never invented; each is a visible `// TODO` |

---

## 12. FireProtection compliance review

| Aspect | FireProtection | `BrakeVariant1` model | Status | Deviation / correction |
|---|---|---|---|---|
| Architecture hierarchy | subsystem → function → variant → component | `Turbine` → `BrakeVariant1` → component | ⚠️ partial (by design) | Real namespace is flat; no level invented. 💡 add a parent only if the C++ namespace gets one |
| Interface hierarchy | facade + variant-neutral base + `extends` | two peer interfaces, one `requires` | ⚠️ deviation | Not invented. A variant-neutral base would only be justified once a second variant exists |
| Required/provided usage | required items come from a `requires`d interface (IFC005) | 32 `external=#true`, 0 internal items | ⚠️ deviation | Externals bypass IFC005. 💡 model WIS / ProdCtrl / OperationManager / IO layer as interfaces |
| Dependency declarations | `requires interface=… version=…` | 1 `requires` (same node); none toward other subsystems | ⚠️ partial | See §10 |
| Version ownership | provider owns version; `Versioning.kdl` | owned by `Turbine::BrakeVariant1`, release record present | ✅ | `1.0.0` assumed |
| Contract ownership | one owner per element; contract vs binding layers | single owner; contract fields partly `TODO` | ⚠️ partial | `timeoutMs`, `sampleRateHz`, `quality` need owners |
| Signal grouping | not available (signals only) | `signal-group` provided/required as one item | ⚠️ deviation (tooling extended) | New element kind (§0.2), verified against FireProtection (no output change); 💡 port to `fireprotection` with the multi-component change if accepted |
| Components per node | exactly one | two, one interface each | ⚠️ deviation (rule adapted) | Tooling extended (§0.1) and verified against the committed FireProtection model; 💡 port the change to `fireprotection` if you adopt it as a rule |
| Traceability | `trace requirement= hazard= test=` | `requirement="REQ-BRK-TBD"` + `attach=` call site | ⚠️ partial | Real ids missing; the call-site trace is an extension (doc layer, no version impact) |
| Behaviour / security | `Behavior.kdl`, `Security.kdl` | none | ❌ gap | Blocks behaviour codegen and promoting the command candidates |
| Vocabulary | ICD enums | `stop-slow` added; `-1` timeout not expressible | ⚠️ deviation | extend the templates |
| Compatibility validation readiness | `icd snapshot/check` + requires check | 0 errors, 2 baselines frozen, `check` passes | ✅ ready for single-interface diffs | Cross-interface checks need `requires`; inherits the issues of `Versionning.md` |
| Code generation / round trip | `icd gen`, `icd export` → SWIM | `gen --check` clean; SWIM reload 0 errors; inputs/parameters identical, outputs = 1 port per group | ✅ | – |

---

## 13. Recommended next steps 💡

1. **Fill the contract placeholders from the owners/spec before a real 1.0.0:** `timeoutMs`, `sampleRateHz` (13 signals without datamodel entry), `quality`, units, cycle time,
   59 parameter defaults/ranges/access, enumerators of the 7 opaque enums. Re-run `build_icd.py`; use `icd snapshot --force` only while no real release exists.
2. **Resolve the inputs:** model the neighbours that already exist as components (WIS, ProdCtrl/PSC, OperationManager, Sys8000) and the IO layer as interfaces so the
   32 externals become `requires … version=…` edges; find the producer of `BrakeTestInProgress` and of the 8 counterpart-less IO inputs.
3. **Confirm ownership** of the 3 excluded `Brake/`-prefixed alarms, the 24 command interfaces and the `BrakeVariant2` links.
4. **Decide on the multi-component rule:** adopt it in `fireprotection` (patch is small and backward compatible) or keep it local to `brake`; decide whether `IBrakeApplyAllowedRotorSpeed` should be a public contract.
5. **Add behaviour and security:** extract the `BrakeCtrl…` state machines (34 state names are listed), add supervision `when` expressions for the 26 alarms, add
   `Security.kdl`, then promote the command candidates.
6. **Traceability:** map the brake test functions to `test=` links; replace `REQ-BRK-TBD`.
7. **Resolve the type conflicts** (`GeneratorTachoSpeed`, the 3 tags SWIM drops) before promoting inputs to the contract.
8. **Process:** apply the `Versionning.md` fixes before scaling (consumer-snapshot decoupling, PATCH semantics, append-only `releases/`, CI gate).
9. **Validate the grouping:** review the 6 proposed groups with the component owners, agree the migration of the 5 legacy consumers of `BrakeFeedbackApplied`, and confirm the real `dao` framework offers a structured output (`output<Struct>` with in-place access, as `edit()` in the stand-in).
10. **Integrate:** add `include "BrakeVariant1/Architecture.kdl"` to the main `Turbine/Architecture.kdl`.

---

## Appendix: reproduce

```bash
cd icd-experiment/brake
git show HEAD:fireprotection/Turbine/Datatypes.kdl > Turbine/Datatypes.kdl   # pristine root types (the script re-applies its additions)
rm -rf Turbine/BrakeVariant1 releases exports
python3 analysis/extract_attach.py /home/mrbel/software-interface-management/model/attach.jsonl
python3 analysis/build_icd.py --datamodel /mnt/c/Users/mrbel/Downloads/combined_datamodel.json
python3 analysis/make_inventory.py
PY=/home/mrbel/software-interface-management/model/.venv/bin/python
$PY tools/icd.py gen && $PY tools/icd.py snapshot && $PY tools/icd.py validate && $PY tools/icd.py gen --check && $PY tools/icd.py check
$PY -m unittest discover -s tests        # 36 tests (15 multi-component + 21 signal-group)
```
