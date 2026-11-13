# Modular ICD Model: one model, many outputs

> **How to publish this page:** open `confluence-overview.html` (same content, screenshots embedded) in a browser, select all, copy, and paste into an empty Confluence Cloud page; the screenshots normally upload as attachments. If a screenshot does not paste, drag the matching file from `docs/images/` into the page. The Markdown file in this folder is the editable source. If you have a Mermaid macro, `exports/architecture.mmd` gives a rendered architecture diagram.

**Status:** worked example (FireProtection slice), all tooling runs and is tested. Values such as IEC paths, VMP ids and requirement/test ids are illustrative.
**Repository folder:** `icd-fireprotection/` (README.md has the command reference)

---

## 1. The idea in one minute

Today the interface description of the turbine software lives in several places that drift apart: the ICD document, the code, the alarm lists, and the exported IDL. This project makes **one hierarchical, versioned model the single source of truth** and derives everything else from it.

```
                    ┌───────────────────────────────┐
                    │  ICD model (KDL files)        │   written and reviewed by people
                    │  Turbine/FireProtection/...   │
                    └──────────────┬────────────────┘
                                   │  tools/icd.py
   ┌──────────────┬────────────────┼─────────────────┬──────────────────┐
   ▼              ▼                ▼                 ▼                  ▼
 validate     generate C++     contract snapshots  traceability     export for
 (rules)      .h / .cpp        + compatibility     table            SWIM / visualizer
                               check (versions)                     (attach.jsonl, idl.kdl)
```

Four properties drive the design:

| Property | What it means |
|---|---|
| **Hierarchy is the namespace** | The architecture tree, the folder tree and the C++ namespace are the same thing. |
| **Modular and mergeable** | Every node owns its own files. A parent *includes* its children, so any level can be browsed and aggregated, and a new subsystem is merged with one include line. |
| **Versioned contracts** | Each interface has a version. Released versions are frozen, and the tool tells you whether a change is breaking. |
| **Generated, not copied** | Code, README files, traceability and visualization data come from the model, so they cannot disagree with it. |

---

## 2. Architecture hierarchy = namespace = folders

```
Turbine                                  system
 └─ FireProtection                       subsystem   IFireProtection 1.0.0        (facade)
     ├─ FireDetection                    function
     │   └─ Variant1                     variant     IFireDetectionVariant1 1.0.0
     │       └─ CFireDetectionVariant1   component
     └─ FireSuppression                  function    IFireSuppression 1.0.0       (variant-neutral base)
         └─ Variant3                     variant     IFireSuppressionVariant3 1.1.0
             └─ CFireSuppressionVariant3 component
```

The tool prints the tree from the model (`icd tree`):

![icd tree output: the architecture tree with node kinds, versions, element counts and interfaces](images/04-cli-tree.png)

The same path is used for the folders and the C++ namespaces:

```
Turbine/FireProtection/FireSuppression/Variant3/
    Architecture.kdl  Interface.kdl  Signals.kdl  Parameters.kdl  Commands.kdl
    Alarms.kdl  Behavior.kdl  Security.kdl  Versioning.kdl  README.md
    CFireSuppressionVariant3.h  CFireSuppressionVariant3.cpp      (generated)
```

```cpp
namespace Turbine { namespace FireProtection { namespace FireSuppression {
namespace Variant3 { namespace CFireSuppressionVariant3 {
    class CFireSuppressionVariant3 { ... };
}}}}}
```

Rules enforced by the tool:

* A folder name must equal the node name in its `Architecture.kdl`.
* The component is itself a namespace level (as required by the architecture rules).
* Every file is optional. A node only has the files it needs.

### Include hierarchy (how aggregation works)

Each node has an `Architecture.kdl` that lists its own definition files and its children's manifests:

```kdl
node "FireProtection" kind="subsystem" version="1.0.0" {
    include "Interface.kdl"
    include "FireDetection/Architecture.kdl"
    include "FireSuppression/Architecture.kdl"
}
```

`icd rollup Turbine::FireProtection` then aggregates everything below: all signals, parameters, commands, alarms, interfaces, and which signal flows are internal, incoming, outgoing or unresolved.

---

## 3. What a node can define

| Definition | File | Purpose |
|---|---|---|
| Datatypes | `Datatypes.kdl` | enums and quantity types, inherited by all descendants |
| Architecture | `Architecture.kdl` | node identity, component, includes |
| Interfaces | `Interface.kdl` | what is provided and required |
| Signals / Parameters / Commands / Alarms | `Signals.kdl` ... | the ICD elements |
| Behavior | `Behavior.kdl` | state machines and alarm supervisions |
| Variants | `Variants.kdl` | feature matrix, elements gated by a feature |
| Security | `Security.kdl` | roles, who may execute or write what |
| Versioning | `Versioning.kdl` | release history |

### Elements are template-driven

`templates/element-templates.kdl` states which attributes are mandatory or optional for each element kind, and classifies each attribute:

| Layer | Meaning | Effect of a change |
|---|---|---|
| **contract** | visible to peers (type, unit, range, rate, timeout, iecPath...) | classified MINOR or MAJOR |
| **binding** | where the value comes from internally (`internalName`, `internalPath`, `internalSource`, VMP ids) | never breaks a peer |
| **doc** | descriptions and texts | none |

Example signal:

```kdl
signal "FS3_AgentPressure" id="SIG-FS3-0001" since="1.0.0" {
    description "Extinguishing agent cylinder pressure"
    internalName "FS3_AgentPressure"
    iecPath "WNAC.FireSupprPres"
    type "Pressure"  unit "bar"  resolution 0.1  range min=0.0 max=250.0
    quality "good" "invalid" "substituted"  sampleRateHz 10  timeoutMs 500
    ipProtected #false  recordedLocally #true
    trace requirement="REQ-FP-040" test="TC-FS3-001"
}
```

Alarms carry the supervision fields of the existing alarm definition (`vmp-global-id`, `uuid`, `ack-type-required`, `iec-category`, `shutdown-type`, ...), converted from YAML to KDL.

---

## 4. Interface hierarchy

An interface lists items and gives each a direction:

* `provided`: signals the component outputs, commands it accepts, alarms it raises, parameters it owns
* `required`: signals it consumes (can be `optional=#true`)

Three relations build the hierarchy:

| Relation | Example | Why |
|---|---|---|
| **extends** | `IFireSuppressionVariant3` extends `IFireSuppression` | every variant offers the same minimum contract |
| **requires** | Variant3 requires `IFireDetectionVariant1` >= 1.0 | provider and minimum MINOR are explicit, so mismatches are detected |
| **facade** | `IFireProtection` promotes selected items of descendants | peers see one stable interface while the internal structure may change |

```
IFireProtection 1.0.0 (facade)  ── promotes ──▶  FS_SuppressionState, FD_DetectorHealth, alarms ...
IFireSuppressionVariant3 1.1.0  ── extends ──▶   IFireSuppression 1.0.0
                                ── requires ─▶   IFireDetectionVariant1 >= 1.0
```

---

## 5. Versioning and incompatibility detection

Principles (from the ICD versioning strategy): interfaces are versioned independently of the architecture, `MAJOR.MINOR`, breaking change means MAJOR, and the contract is separate from the binding.

How it works:

1. `icd snapshot` freezes the **contract** of a released interface version into `releases/`. Binding and editorial attributes are not part of it.
2. `icd check` compares the current model with the previous release and classifies every change.
3. The check fails if the declared version step is too small, or if a released version was edited.

Classification examples (all implemented and tested):

| Change | Class |
|---|---|
| add a provided signal, widen a range, add an enum value | MINOR |
| add an optional input, deprecate an element | MINOR / none |
| narrow a range, change unit/type, change timeout, remove or rename an item | MAJOR |
| make an optional input mandatory, add a mandatory input | MAJOR |
| change a state machine or supervision | MAJOR |
| change `internalPath`, `internalName`, a description | none (invisible in the contract) |

Output for the example (1.0.0 to 1.1.0):

```
MINOR ATTR-RANGE  FS3_AgentPressure: range widened {min: 0, max: 200} -> {min: 0, max: 250}
MINOR ITEM-ADDED  FS3_CylinderTemperature: new provided signal
NONE  DEPRECATED  FS3_AgentPressureLowFlag: deprecated in 1.1.0
required step: MINOR, declared 1.1.0: OK
```

![icd diff output: two MINOR changes and one deprecation, declared version 1.1.0 is a valid step](images/05-cli-diff.png)

Compatibility rule: a consumer built for `X.Y` works with a provider `X.Z` where `Z >= Y`. This is also checked for `requires` and `extends`.

---

## 6. Behavior and code generation

Behavior is modelled, not just described. `Behavior.kdl` holds a state machine and alarm supervisions:

```kdl
statemachine "SuppressionControl" initial="Idle" {
    state "Idle" { output "FS_SuppressionState" "Idle" }
    transition from="PreDischarge" to="Discharging" on="step"
        guard="stateTimeMs >= FS3_PreDischargeDelay * 1000.0 && FS3_AgentPressure >= FS3_AgentPressureLowLimit"
    transition from="Discharged" to="Idle" on="FS3_ResetFault" guard="FS3_AgentPressure >= FS3_AgentPressureLowLimit"
}
supervision "AgentPressureLowFault" when="FS3_AgentPressure < FS3_AgentPressureLowLimit" hold="FS3_SignalInvalidDelay"
```

The validator checks every name used in a guard against the component's interface, so behavior cannot reference something that is not in the ICD.

`icd gen` produces, per component:

| In `component.h` / `component.cpp` | Comes from |
|---|---|
| namespace chain and folder location | architecture path |
| `dao::input / output / parameter` members and their `attach(...)` calls with the tags | interface items, `internalName` |
| command handlers with role checks | commands + `Security.kdl` |
| `State` enum, `runBehavior()`, `applyOutputs()` | `Behavior.kdl` |
| `runSupervisions()` with hold times | supervisions |
| metadata tables (`kSignals`, `kParameters`, `kCommands`, `kAlarms`) with iecPath, unit, rate, timeout, ipProtected, since | element attributes |
| interface name, version and contract hash in the file header | versioning |

Hand-written logic goes into a subclass that overrides `applicationStep()`; generated files are never edited.

Verification done: the generated code compiles with `-Wall -Wextra -Wpedantic -Werror`, and a C++ smoke test wires the detection and suppression components by tag and walks through detection, pre-discharge, discharge, reset, inhibit, low-pressure fault and unauthorized commands.

> **Note:** the build uses a small stand-in for the platform `dao` framework (`runtime/`). It provides the same `attach()` signatures that the attach parser recognises. Swap in the real headers to build inside the turbine software.

---

## 7. Traceability

Every element can carry `trace requirement= hazard= test=`. `icd trace` joins this with the other layers and verifies that each code symbol really exists in the generated header:

| Requirement | Architecture node | Interface (version) | ICD element | Behavior / alarm | Code symbol | Test |
|---|---|---|---|---|---|---|
| REQ-FP-040 | ...::Variant3 | IFireSuppressionVariant3 1.1.0 | signal SIG-FS3-0001 FS3_AgentPressure | supervision AgentPressureLowFault | `m_FS3_AgentPressure`, `kSignals[]` | TC-FS3-001 |
| REQ-FP-042 | ...::Variant3 | IFireSuppressionVariant3 1.1.0 | alarm ALM-FS3-0001 | state Fault | `m_alarm_AgentPressureLowFault` | TC-FS3-020 |
| REQ-FP-050 | ...::Variant3 | IFireSuppressionVariant3 1.1.0 | command CMD-FS3-0001 FS3_ManualDischarge | on=FS3_ManualDischarge | `FS3_ManualDischarge()` | TC-FS3-010 |
| REQ-FP-030 | ...::FireSuppression | IFireSuppression 1.0.0, IFireProtection 1.0.0 | signal SIG-FS-0001 FS_SuppressionState | driven by all states | `m_FS_SuppressionState` | TC-FS-001 |

Stable ids (`SIG-...`, `ALM-...`) are never reused. They are the key used to detect renames and moves between versions.

---

## 8. Visualization compatibility

`icd export` writes `attach.jsonl` in the same schema as the C++ attach parser, using the same `attach()` call signatures and tags as the generated code. Existing tools read it unchanged:

```
ICD model ──icd gen──▶ generated .cpp ──icd export──▶ attach.jsonl ──┬─▶ SWIM incubator ─▶ idl.kdl (same format as today)
                                                                     └─▶ interface visualizer (hierarchy + signal flows)
```

Checked: SWIM reproduces every port of the model, and the visualizer shows the hierarchy `Turbine > FireProtection > ... > CFireSuppressionVariant3` with four signal-flow edges between the two components. A Mermaid diagram (`architecture.mmd`) and a resolved `model.json` are exported for other viewers.

### Screenshots from the interface visualizer

The screenshots below were taken from the existing *Wind turbine JSON interface viewer*, with `exports/attach.jsonl` loaded through **Open JSONL**. Nothing in the viewer was changed. The sidebar and breadcrumb show the namespace hierarchy that comes straight from the folder structure.

**Subsystem level (`Turbine::FireProtection`).** The viewer aggregates both components. The four signal flows between them stay inside the scope, so no edge crosses the boundary. The one unresolved input is the external raw smoke measurement that is declared but not provided inside this model.

![Visualizer: subsystem view of Turbine::FireProtection](images/01-subsystem-fireprotection.png)

**Component level, consumer (`CFireSuppressionVariant3`).** The detection component feeds the suppression component. The ports listed below the diagram are the generated outputs and inputs, with their C++ types (`halo::si::pressure`, `Turbine::FireProtection::SuppressionState`, ...).

![Visualizer: CFireSuppressionVariant3 with its provider CFireDetectionVariant1](images/02-component-variant3.png)

**Component level, provider (`CFireDetectionVariant1`).** The same flow seen from the other side. Signals without a consumer in the model, such as the nacelle temperature, are shown as unresolved outputs rather than hidden.

![Visualizer: CFireDetectionVariant1 with its consumer CFireSuppressionVariant3](images/00-visualizer-component-variant1.png)

**Reproduce it:**

1. `python tools/icd.py export --out exports`
2. In `wind-turbine-interface-visualizer/`, run `npm run dev` and open the printed URL.
3. Click **Open JSONL** and choose `icd-fireprotection/exports/attach.jsonl`.

---

## 9. Daily workflow

1. Edit the KDL files of the node you own (signal, alarm, behavior...).
2. `icd validate`: templates, references, uniqueness, enums, features, versions, behavior, security.
3. `icd gen`: regenerate code and README files. `icd gen --check` in CI fails on stale files.
4. `icd check`: compatibility against the last release. Bump the interface version if required.
5. On release: `icd snapshot` freezes the contract.
6. `icd trace`, `icd rollup <node>`, `icd export` as needed.

Current state of the example: the model validates, generated files are current, the compatibility check passes and all 25 tests pass.

![validate, gen --check, check and unit tests all passing](images/07-cli-validate-tests.png)

To merge another subsystem: put its folder under `Turbine/` and add one `include "<Name>/Architecture.kdl"` line to the parent.

---

## 10. Design decisions and limits

| Topic | Decision / limit |
|---|---|
| Format | KDL, because the existing IDL export already uses it. YAML would work, but KDL keeps nested nodes readable. |
| Guards | C++-like expressions over names, not a full language. Unknown names fail validation. |
| Preconditions | Command preconditions are documentation. Role checks are generated, conditions are enforced by guards. |
| Behavior changes | Always MAJOR, following the ICD (sequencing is contract). |
| Parameters tags | Follow the existing convention `/Turbine/<path>/<Name>Px`. |
| Illustrative data | IEC paths, ids, VMP numbers, requirement and test ids are examples. |
| Runtime | Stand-in for `dao`; real `halo::si` types may need explicit construction of default values. |

### Open questions for the team

* Who owns each interface version (provider team), and where are releases approved?
* Should the requirement/hazard/test ids be validated against a requirements tool export?
* Should `icd check` and `icd gen --check` run as a mandatory CI gate?
* Import path: can the existing alarm YAML be converted automatically to `Alarms.kdl`?
* Which existing subsystem should be migrated next (for example Yaw or Brake)?

---

## 11. Quick reference

| Command | Purpose |
|---|---|
| `icd validate` | check the whole model |
| `icd gen [--check]` | generate code, datatypes and READMEs |
| `icd tree [node] [--elements]` | architecture tree |
| `icd rollup <node>` | aggregated view of a subtree |
| `icd snapshot` | freeze current interface versions |
| `icd diff <snapshot>` / `icd check` | classify changes and check version steps |
| `icd trace [--format csv]` | traceability table |
| `icd export` | `attach.jsonl`, `model.json`, `architecture.mmd` |

Run with `python tools/icd.py <command>` using a Python that has `ckdl` and `jinja2` (the SWIM virtualenv works).
