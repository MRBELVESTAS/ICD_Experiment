# Modular ICD model: FireProtection example

A small but complete slice of the turbine ICD that demonstrates

1. an **architecture hierarchy** that *is* the namespace and folder hierarchy,
2. an **interface hierarchy** (facade, inheritance, required/provided dependencies),
3. **versioned, diffable contracts** with automatic compatibility classification,
4. **traceability** from requirement to ICD element, behaviour, alarm, generated code and test,
5. **code generation** of `component.h` / `component.cpp` from the model,
6. **visualization compatibility** with SWIM and the interface visualizer.

```
Turbine
 └─ FireProtection                       subsystem   IFireProtection 1.0.0        (facade)
     ├─ FireDetection                    function
     │   └─ Variant1                     variant     IFireDetectionVariant1 1.0.0
     │       └─ CFireDetectionVariant1   component
     └─ FireSuppression                  function    IFireSuppression 1.0.0       (variant-neutral base)
         └─ Variant3                     variant     IFireSuppressionVariant3 1.1.0
             └─ CFireSuppressionVariant3 component
```

## Layout

```
Turbine/                          folder path = C++ namespace path = architecture path
  Architecture.kdl                one `node` + `include` lines: the include/import hierarchy
  Datatypes.kdl  Interface.kdl  Signals.kdl  Parameters.kdl  Commands.kdl  Alarms.kdl
  Behavior.kdl   Variants.kdl   Security.kdl  Versioning.kdl     (every file is optional)
  README.md                       generated, one per level
  <Child>/Architecture.kdl ...
templates/element-templates.kdl   which attributes are mandatory / optional, contract vs binding, change class
templates/codegen/*.j2            C++ templates
runtime/                          stand-in for the platform `dao` framework so the generated code builds stand-alone
releases/                         frozen contract snapshots, one per released interface version
exports/                          attach.jsonl, idl.kdl, model.json, architecture.mmd (generated)
tools/icd.py                      the command line (package tools/icdlib)
tests/                            unit tests (Python) and a C++ smoke test of the generated components
```

A node's `Architecture.kdl` lists what it contains. A parent includes its children's manifests, so any level can
be inspected and aggregated (`icd rollup Turbine::FireProtection`). Merging another subsystem into a larger model
is one `include "Yaw/Architecture.kdl"` line in the parent.

### Naming rules

* The folder name must equal the node name; `icd validate` fails otherwise.
* A node with a `component` declares a class that is **also a namespace level**
  (`...::Variant3::CFireSuppressionVariant3::CFireSuppressionVariant3`), as required by the architecture rules.
  Generated code does not indent nested namespaces.
* References are `[Path::]name`, resolved relative to the node, then each ancestor, then from the root.
  A plain name searches the node and its ancestors.

## Element model

Attributes come from `templates/element-templates.kdl`. Each attribute is `required` or optional, has an optional
`default`, a `layer` and a `change` class:

| layer | meaning |
|---|---|
| `contract` | visible to peers. Part of the snapshot; changes are classified. |
| `binding` | where the value comes from internally (`internalName`, `internalPath`, `internalSource`, VMP ids). Never breaks a peer. |
| `doc` | editorial. |

Every element has a stable `id` (`SIG-FS3-0001`, never reused), `since`, and optionally `deprecated`/`removal`/`feature`
and `trace requirement= hazard= test=`.

An **interface** lists `provided` and `required` items. `provided` signals are outputs, `required` signals are inputs;
commands provided are accepted by the component; alarms provided are raised by it. `extends` inherits a base interface,
`requires interface=... version=...` declares which provider (and minimum MINOR) the required items come from, and a
facade (`IFireProtection`) promotes items owned by descendants.

## Versioning and incompatibility detection

* Interface version is `MAJOR.MINOR`, owned by the provider, independent of the architecture.
* `icd snapshot` freezes the contract of the current version into `releases/`. The snapshot contains only contract-layer
  attributes, so binding and editorial changes do not show up.
* `icd check` (or `icd diff <old snapshot>`) classifies every change using the rules of ICD section 9.3 and fails if
  the declared version is smaller than the required step, or if a released version was edited.
* `requires ... version=X.Y` is checked against the provider's current version (same MAJOR, provider MINOR >= Y).

```
$ python tools/icd.py diff releases/...IFireSuppressionVariant3@1.0.0.contract.kdl
  MINOR ATTR-RANGE    FS3_AgentPressure: range widened {...}
  MINOR ITEM-ADDED    FS3_CylinderTemperature: new provided signal
  NONE  DEPRECATED    FS3_AgentPressureLowFlag: deprecated in 1.1.0
required step: MINOR (minimum next version 1.1), declared 1.1.0: OK
```

## Commands

Run from this folder with a Python that has `ckdl` and `jinja2` (the SWIM virtualenv works).

| Command | Purpose |
|---|---|
| `icd validate` | templates, references, uniqueness, enums, features, versions, behaviour, security |
| `icd gen [--check]` | write (or verify) `*.h`, `*.cpp`, `Datatypes.h`, `README.md` |
| `icd tree [node] [--elements]` | architecture tree |
| `icd rollup <node>` | aggregate everything below a node, with internal / incoming / outgoing / unresolved signals |
| `icd snapshot` / `icd diff` / `icd check` | release baselines and compatibility |
| `icd trace [--format csv]` | traceability table |
| `icd export` | `attach.jsonl`, `model.json`, `architecture.mmd` |

`make all` runs validation, generation check, compatibility check and all tests (`make test CXX="..."` selects the compiler).

## Code generation

`component.h/.cpp` contain, per component: ports (`dao::input/output/parameter`, attached by tag exactly like the
existing components), alarms, command handlers with role checks from `Security.kdl`, metadata tables for every ICD
element, a state machine from `Behavior.kdl`, and alarm supervisions. Hand-written logic goes into a subclass that
overrides `applicationStep()`; it can read inputs and drive outputs because ports are `protected`. Generated files carry
the interface version and contract hash and must not be edited.

Behaviour semantics: `step()` runs `applicationStep()`, then supervisions, then the state machine (first matching
transition in file order), then clears pending commands. A command is an event that is true for exactly one cycle.

## Visualization compatibility

`icd export` writes `attach.jsonl` in the schema of the attach parser, using the same `attach()` call signatures and
tags as the generated sources (callsites point at real lines of the generated `.cpp`). Both consumers load it unchanged:

* SWIM: `python -m swim.cli.incubator exports/attach.jsonl` produces `exports/idl.kdl`, the same format as
  `software-interface-management/model/idl.kdl`.
* The visualizer's `JsonViewerIndex` shows the hierarchy `Turbine > FireProtection > ... > CFireSuppressionVariant3`
  and four signal-flow edges between the two components.

`architecture.mmd` (Mermaid) and `model.json` (fully resolved tree) serve other viewers.

## Limits

* The runtime in `runtime/` is a stand-in. Real `halo::si` quantities may need explicit construction of default values.
* Command preconditions are documentation. The generated code enforces authorization; preconditions are enforced by
  the guards of the state machine.
* Behaviour and supervision changes are always classified MAJOR (the ICD treats sequencing as contract).
* Guards are C++-like expressions over names, not a full expression language; unknown names fail validation.
