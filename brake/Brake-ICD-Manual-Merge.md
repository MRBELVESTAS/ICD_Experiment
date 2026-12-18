# Brake ICD - manual merge: generated skeleton + hand-written logic

> Paths and namespaces in this document are those of the layout before `Turbine::BrakeSystem` (`Turbine/BrakeVariant1/CBrakeVariant1/C*.{h,cpp}`, `C*Impl.*` next to them). They are now `Turbine/BrakeSystem/BrakeVariant1/{gen,src}/`, see [README.md](README.md). Friction items M1-M10 still apply; `BrakeSupplyValveOpen` is no longer a group member.

Branch `experiment/manual-merge`. The behaviour KDL is **removed**; the model is the interface-only contract (`icd check` passes against the 1.0.0 snapshots).
The generator only produces the component skeleton; the logic of `phBrakeVariant1/Source` is merged **by hand**, the way a developer would, into separate files.

```
Turbine/BrakeVariant1/CBrakeVariant1/
    CBrakeVariant1.{h,cpp}            GENERATED  ports, parameters (PMX defaults), alarms, group publishing, contract metadata, applicationStep() hook
    CBrakeVariant1Impl.{h,cpp}        MANUAL     880 + 216 lines: class CBrakeVariant1Impl : CBrakeVariant1 - the whole legacy Scan() in applicationStep()
Turbine/BrakeVariant1/CBrakeApplyAllowedRotorSpeed/
    CBrakeApplyAllowedRotorSpeed.{h,cpp}        GENERATED
    CBrakeApplyAllowedRotorSpeedImpl.{h,cpp}    MANUAL   24 + 25 lines: the rotor-speed sub-component
runtime/legacy/platform_stub.h        STAND-INS  206 lines: HSM engine, timers, filters, ConditionMonitor, SubOprCtrl, enums, DontCare constants (all ASSUMED semantics)
tests/manual_scenarios.cpp            TEST       56 checks, 11 scenarios, built against the generated skeleton
build.sh / make build / make scenarios           one executable: -Wall -Wextra -Wpedantic -Werror
```

The hand-written files live **next to the generated ones**, one `*Impl` pair per component, so a component folder is the complete unit:
generated header, generated source, hand-written logic, its KDL. The generator never touches `*Impl.*` (it writes only the files it owns; the orphan
check looks at `*.kdl` only), and `tests/test_manual_impl.py` fails if a `C*.cpp` that is not an `Impl` loses its `DO NOT EDIT` banner or an `Impl` gains one.

Result: **builds with zero warnings, 56 of 56 scenario checks pass**, the generated files are untouched (`icd gen --check` clean).

## 1. What was merged

| Runtime (`BrakeVariant1.cpp`, 2125 lines + `.h` 477) | Manual merge |
|---|---|
| 6 hierarchical state machines (BrakeCtrl, SupplyValveCtrl, ExpectedState, ActualState, Feedback, MonitorLowAccPress) incl. entry/scan/exit | **all 6**, same structure and function names (a diff against the runtime stays readable) |
| 26 alarms | **23** set by logic; the 3 `*SignalFault` need input status (not portable) |
| 18 command handlers + 5 `ExternalCommand` | 18 handlers as public methods; **no registration, no security, no ExternalCommand feedback** (not generated) |
| sub-component via `attach<CBrakeApplyAllowedRotorSpeed>` | owned `unique_ptr`, created when `Px_BrakeApplyRotorSpeedLimitationEnabled`; parent calls `RotorSpeedTooHigh()` |
| counters, sliding windows (`RunningMeanFilter`), 12 timers, 2 `ConditionMonitor`s, 2 operation logs | all, on stand-ins |
| `Active()`, parameter-change callbacks, timers | `onActive()` hook (generated), `Px.attach(this,&Handler)` (as in the runtime), timers driven by the platform clock: the impl has no lifecycle, polling or tick code |
| acoustic / hydraulic / LED / motor-mode gates | `m_X.set(...)` on the generated gate ports |

Size: the runtime logic + declarations are 2602 lines; the hand-written part is 1096 lines because the generator absorbs the 56 + 3 parameter
declarations/attaches, the alarm objects, the port declarations and the group publishing (544 generated lines). That is **not** logic compression: the
function bodies are ported one to one.

## 2. What the generated skeleton gave

* Typed ports with the runtime tags, enums (`BrakeState`, `BrakeRequest`, the two reason enums) and group structs: the logic reads `m_BrakeAccumulatorPress.get()` and writes `status().BrakeState = St::Applied`; a rename in the model breaks the build.
* Parameters with the **PMX defaults** and alarms as objects (`m_alarm_BrakeWorn.set(...)`); the 26 alarm records and 76 signal records as metadata.
* `OprCmd` mapped onto the real class (`cpp="SubOprCtrl::COprCmd"`) so `IsManInTurbine()` etc. are callable (the behaviour-KDL branch had to flatten it to an enum).
* The **D2 name collisions disappear**: `BrakeAccumulatorPressTooHigh` is `diag().BrakeAccumulatorPressTooHigh` (group member) vs `m_alarm_BrakeAccumulatorPressTooHigh`; C++ keeps them apart where the expression language could not.

## 3. Friction a manual developer meets (numbered M1..M10)

| # | Issue | Consequence | Workaround used |
|--:|---|---|---|
| M1 | **No initial values on ports.** A generated `dao::input` starts at `false`; the runtime constructor initialises health inputs `true`. **Measured**: a fresh component raised `BrakeWorn` and `BrakeHotLowBrakePressure` in the first cycle | false alarms at start-up | HACK: the constructor publishes the runtime defaults over the name-based bus (there is no setter). Needs `initial=` in the model |
| M2 | **No input status** (`Ix_BrakePress.Status`): 3 alarms and 3 HSM guards depend on it | `*SignalFault` alarms not portable; guards assume valid | virtual seam `brakePressValid()` (default `true`), overridable by the platform layer |
| M3 | **Optional / feature-gated ports are not reflected.** The class has every port and **publishes every group**, including members the runtime would not attach (protocol requests *and* direct valve outputs) | consumers see two sets of valve signals; verified in the `protocolInterface` scenario | none (the integrator must ignore them); model: gated group members or split groups |
| M4 | **Publication semantics changed.** Runtime: each output is visible as soon as it is set. Generated: group members are published once at the end of `step()`, gate outputs immediately | same-cycle visibility to other components differs between groups and gates | accepted; needs a decision before consumers migrate |
| M5 | **Commands are not generated** (`Commands.kdl` commented out): handlers are plain methods, no registration, no role check, no `ExternalCommand` feedback | the 23 commands are invisible to the command layer | public handlers, to be registered by the platform |
| M6 | **Platform libraries are missing from the repo**: HSM engine (`state`), timers, `RunningMeanFilter`, `bam::ConditionMonitor`, `logsys`, `HydrStation` constants, `SubOprCtrl`. 206 lines of stand-ins with **assumed semantics** | the port is only as right as these guesses; biggest risk: HSM scan order (parent first, stop on transition) and "transition to self re-enters" | every assumption marked `ASSUMED` in `runtime/legacy/platform_stub.h` |
| M7 | **Units are not types**: `halo::si::*` are `double` in the stand-ins; the ICD stores seconds / bar / rpm / L/min | a unit mix-up compiles silently (e.g. `ThermalConditionStabilizeTime` is hours in the PMX, seconds in the ICD) | none; real `si` types needed in the build |
| M8 | **Lifecycle and parameter-change callbacks** are not provided by the generated class / stand-in framework (first version: `start()`, `tickTimers()`, `pollParameterChanges()` in the impl, which are framework jobs) | resolved: the generator now emits an `onActive()` hook (called once before the first `step()`, the platform's `Active()`), the stand-in `dao::parameter` has `attach(this,&Handler)`, and `legacy::Stopwatch/Countdown` read a platform `Clock` that the scheduler advances | verify against the real framework API (names and call shapes assumed) |
| M9 | **Constructor state beyond inputs** (`Ox_BrakeReleaseAllowed(true)`, expected state `Released`) | set by hand through `edit()` in the constructor | same hack class as M1 |
| M10 | **Contract changes do not break the build.** Adding a parameter or changing a default in the model regenerates silently; the impl compiles unchanged and just does not use it | the manual logic can drift from the contract | the existing `test_runtime_evidence.py` guards model vs runtime, not model vs impl: needs a check that every provided signal is written and every parameter read |

Runtime findings made while porting (not caused by the ICD): `BrakeRequest::ManualValveCtrl` is **never published** (dead enumerator; `ValveCtrl` has no entry action, the previous request stays); the Hot-Low / Hot-High alarms are only cleared together when the thermistor is OK; `GearRatio` defaults to 0 until the integrator sets it (division yields `inf`, as in the runtime).

## 4. Compared with the behaviour-KDL route (`experiment/behavior`)

| | behaviour in KDL | manual merge |
|---|---|---|
| state machines carried | 1 of 6 (+5 as documentation only) | **6 of 6** |
| alarms raised by logic | 16 of 26 (approximations for 4) | **23 of 26**, exact structure |
| counters / filters / timers / commands / sub-component | no | yes (on stand-ins) |
| contract impact | 17 × MAJOR (behaviour hashed), `check` fails | **none** (`check` passes) |
| fidelity verified | differential test against a C++ port of one machine | 56 scenario checks written from the source; **not** run against the original code or its unit tests |
| what the model guarantees | logic generated and versioned | contract only; logic stays unverified by the model (M10) |
| principal risk | language ceiling (19 gaps) | platform-library assumptions (M6), drift (M10) |

## 5. What is not proven

* The scenarios were written from the source by the same author as the port; they are not the original **unit tests** (`Test/BrakeVariant1Test.cpp`, 3.2k lines, 17 classes, run in 3 configurations). Porting those is the real validation and needs the real platform (or faithful stand-ins) for timing.
* All `legacy::` semantics are assumptions (M6). The first thing to do inside the turbine software is to delete `runtime/legacy/platform_stub.h` and compile against the real headers.
* No differential run against the original `BrakeVariant1.cpp` was possible (it does not build without the platform).

## 6. Reproduce

```bash
cd icd-experiment/brake                    # branch experiment/manual-merge
make build                                 # generated skeleton + the C*Impl files -> build/scenarios  (needs only g++)
make scenarios                             # 56 checks
PY=/home/mrbel/software-interface-management/model/.venv/bin/python
$PY tools/icd.py validate && $PY tools/icd.py gen --check && $PY tools/icd.py check
$PY -m unittest discover -s tests          # 51 tests (incl. tests.test_manual_impl)
```
