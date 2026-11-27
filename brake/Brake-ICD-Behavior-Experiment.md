# Brake ICD - behaviour experiment: merging the runtime logic into the model

Question: can the **logic** of `phBrakeVariant1/Source` (not only its interface) be carried by the ICD behaviour language
(`Behavior.kdl`: `statemachine`, `supervision`), generated back to C++, and still behave like the runtime?
Scope: source only, no unit tests. Branch `experiment/behavior`; the released 1.0.0 contracts in `releases/` were **not** re-snapshotted.

## 0. Result in one paragraph

**Partially, with a hard ceiling.** What carries over exactly: a flat, guard-driven machine with constant outputs
(`BrakeActualState`: generated code is cycle-identical to the runtime on 259 samples) and 16 of 26 alarms as `when`/`hold`
supervisions. What does not: 5 of the 6 runtime state machines, 10 of 26 alarms, every counter / filter / latch / hysteresis /
edge, input status, entry actions, commands. The language models a **single flat Moore machine per component**; the runtime is
**six concurrent hierarchical machines plus imperative helpers**. Merging therefore needs language extensions (§3) or a
hybrid in which the model owns the contract and the hand-written code owns the logic (§5). Along the way the experiment found
**four defects in the existing tooling/model** (§4); three are fixed on this branch, one is a standing risk.

## 1. What was done

| Step | Artifact |
|---|---|
| All 6 HSMs written as `statemachine`: 1 attached to the component (generated), 5 abstract (`codegen=#false`) | [`Behavior.kdl`](Turbine/BrakeVariant1/CBrakeVariant1/Behavior.kdl) |
| 16 supervisions (`when` / `hold`) | same file |
| Hook-up that survives regeneration (`behavior "BrakeActualState"` + include) | `analysis/extend_icd.py` |
| `icd validate` / `gen` / compile (`-Wall -Wextra -Wpedantic -Werror`) / `export` | green: 0 errors, 12 warnings (10 × `ALM002`, 2 × `BEH003`) |
| Differential test: generated component vs an exact C++ port of the runtime logic | [`tests/test_behavior_experiment.py`](tests/test_behavior_experiment.py) (4 tests) |
| Tooling fixes found on the way | §4 |
| Suite | 53 tests pass (was 47) |

## 2. What carried over

| Runtime | ICD | Fidelity |
|---|---|---|
| `Hx_BrakeActualState` (Undefined/Released/Applied, pressure hysteresis) → `BrakeState`, `BrakeFeedbackApplied/Released`, `ModeSelectorLEDFlashingRequest`, `MotorModeAllowed` | `statemachine BrakeActualState` (generated) | **identical** over a full ramp up/down, except invalid input status (GAP-3) |
| `SuperviseCircuitBreakers`, `SuperviseBrakeValves`, `SuperviseBrakeWearIndicator`, `SuperviseThermistor` (2 alarms), `SuperviseBrakeAppliedInProduction`, `SuperviseBrakeApplyTimeout`, `SuperviseAccumulatorDrainingTooOften` | 12 `supervision … when=` | same truth function; see GAP-15/18/19 |
| `BrakeDrainingDurationError`, `BrakeAppliedTooLongTime` (timer) | `when=… hold=<parameter>` | equivalent to a stopwatch that restarts when the condition drops |
| `BrakePressureTooHigh`, `BrakeAccumulatorPressTooHigh` (hysteresis + delay) | `when=… hold=` | **approximation**: no hysteresis (GAP-16/17); measured: differs |
| The other 5 HSMs | abstract `statemachine` (states, transitions, guards parse and resolve) | documentation + validation only: no code, **not in the contract hash** |

## 3. Language gaps (numbered as in `Behavior.kdl`)

Severity: **B** blocks merging that logic, **A** approximation possible, **I** informational.

| # | Gap | Runtime construct | Sev. | Workaround today | Needed |
|--:|---|---|:-:|---|---|
| 1 | no accumulation | `Ox_BrakeAccDrainingCounter += 1`, `Ox_ActivationCounter++`, sliding-window running means (`RunningMeanFilter`) | B | hand-written `applicationStep()` | counters / windowed filters as first-class elements |
| 2 | no "condition held for T" in transitions | `Tx_*Timer.restart()` while a condition is false, `timeout()` | B | `hold=` exists only on supervisions; `stateTimeMs` measures time in state, and a **self-transition does not reset it** (`if (next != m_state)`) | `hold=` on guards; or re-entering self-transition |
| 3 | input status not addressable | `Ix_BrakePress.Status == status::Valid` in every actual-state guard; the 3 `*SignalFault` alarms | B | none (guard evaluates the value only). **Measured**: 4 samples with invalid status → the runtime drops to `Undefined`, the generated machine stays `Applied` for 4 cycles (4 of 259 differ) | `Input.valid` / quality accessor (the `quality` attribute exists in the contract but is not readable) |
| 4 | no entry/exit actions | `LogBrakeApplied()`, timer restarts on entry, `SetBrakeValves*` on entry | B | hook | `on-entry` / `on-exit` with `log` and assignment actions |
| 5 | no hierarchy | `Normal{Release,Apply,Drain}` / `Manual{…}` / `Inactive`; common exits written once | A | flatten, repeat the exit transitions on every substate | nested `state` |
| 6 | outputs are per-state constants/expressions | `Ox_TurbineControlBrakeApplied` in manual valve control is an expression over latched `m_ManualOpen*` | B | none | machine-local variables |
| 7 | foreign objects have methods | `m_OprCmd.IsManInTurbine()`, `IsServiceMode()`, `ActualPointOfOperation()` (Operation Manager) | B | reduce to the 4 command constants (assumed enum) | model the Operation Manager interface |
| 8 | commands latch flags | `ManualApplyBrakeCmd()` sets `m_ManualApplyBrake`; `on="<command>"` needs the command in the interface, and commands are still commented out (`Security.kdl`) | B | 2 manual states unreachable (`BEH003`) | commands + variables |
| 9 | outputs cannot be feature-conditional | `SetBrakeValves()` drives protocol requests **or** direct valves by `Px_BrakeApplyProtocolInterfaceUpdated` | B | none (`BEH005`: an output must be set in every state) | `output … when=<feature>` |
| 10 | foreign constants | `Hydraulics::HydrStation::Interface::DontCare{Min,Max}{Flow,Press}` (not in the repo) | B | none | constants in the neighbour's ICD |
| 11 | no memory / edge detection | `Ox_BrakeExpectedState != m_BrakeMonitorState` re-arms `MonitorLowAccPress` | B | split states per expected value (state explosion) | `previous(x)` / `changed(x)` |
| 12 | opaque foreign enums as output values | `EAcousticSignallingRequest` (Deactivate/Caution/Startup) | A | string literal, not validated for abstract machines | real enum from the owner |
| 13 | filters / counters / latches | feedback supervision: toggle counts, `m_BrakeFeedbackInconsistent` | B | the whole `BrakeFeedback` machine is documentation only | see 1 |
| 14 | *(not a gap)* time depends on the expected state | – | I | conditional expression works | – |
| 15 | latch between two alarms | thermistor trips → only one of Hot-Low/Hot-High is set and the other is **not** cleared until the thermistor is OK | A | `when` per alarm (approximation, differs on pressure crossing) | latch / set-reset |
| 16 | hysteresis monitor | `bam::ConditionMonitor` (`eError` / `eOkImmediate` / `eUnchanged`) | A | **measured** difference: 16 of 259 cycles on the sweep (pressure parked between High-Hyst and High: the runtime keeps the error, the model clears it). The reference port ASSUMES the semantics of `bam::ConditionMonitor` (library not in the repo) | `when-set=`/`when-clear=` supervision |
| 17 | stopwatch + hysteresis latch | `SuperviseHighAccumulatorPressure` | A | as 16 | as 16 |
| 18 | evaluation order | generated `step()`: `applicationStep` → **supervisions** → machine; runtime `Scan()`: machines → supervisions | A | alarms lag one cycle behind outputs they read | `order=` or supervisions after the machine |
| 19 | no initial value for inputs | runtime constructor: `Ix_BrakeWearIndicatorOK(true)` …; generated `bool{}` = false | B | **measured**: `BrakeWorn` is raised on the first cycle before any sample | `initial=` on required signals |

Counts: 12 blockers (1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 13, 19), 6 approximations (5, 12, 15, 16, 17, 18), 1 informational (14).

## 4. Defects in the existing tooling / model found by the experiment

| # | Finding | Impact | Status |
|--:|---|---|---|
| D1 | **Generated parameter tags were wrong**: `/Turbine/BrakeVariant1/Turbine/BrakeVariant1/<Name>Px` (path prefixed twice). Codegen prefixes the node path (FireProtection convention: `internalName` = leaf), `build_icd.py` stored the full tag. All 59 parameters of both generated components would never bind. Present in the pushed baseline; no test compared generated tags with runtime tags | **High** (generated code unusable as a drop-in) | **Fixed** (`build_icd.py` emits the leaf) + test `GeneratedTags` |
| D2 | **Name collisions between element kinds are silent and scope-dependent.** 4 names exist twice: `BrakeAccumulatorPressTooHigh` (signal+alarm), `BrakeApplyRotorSpeedMax` (signal+parameter), `BrakeLeakageLevel1/2` (parameter+alarm). The runtime separates them by prefix (`Ox_`/`Sx_`/`Px_`), the ICD dropped the prefixes. In a guard the component scope resolves the alarm (last wins), the node scope the signal (first wins) | **High**: the same guard text means different things; silent miscompilation | **Open** - needs a rule (error `DUP005`, or kind-qualified references `alarm:X`). Not fixed here: renaming is a contract change |
| D3 | **Duplicate `supervision` / `statemachine` names overwrite silently** (last include wins, even a generated machine) | Medium | **Fixed**: `DUP004` + test |
| D4 | **Abstract machines could not read required external inputs** (`EXP001` on `BrakeTestInProgress`, `BrakeAccumulatorPress`, …): their scope was elements only | Medium (5 of 6 machines unvalidatable) | **Fixed**: `Scope.for_node` includes externals |
| D5 | Two existing tests encoded "no behaviour yet" (`supervisions_of == ['BrakeWorn']`, clean snapshot of the live model) | Low | **Fixed**: made independent of the live model |
| D6 | Stage-1 regeneration rewrites `Architecture.kdl` and would drop the hand-written `Behavior.kdl` include | Low | **Fixed** in `extend_icd.py` |

## 5. Consequences for the contract and for the transition

* **Behaviour is part of the contract hash.** Adding it: 17 × `MAJOR BEHAVIOR` (1 machine + 16 supervisions), 2 × `TYPE-CHANGED` (the two enums promoted), `icd check` **FAILS** against the 1.0.0 snapshot. Every later correction of a guard or `when` (e.g. fixing an approximation, GAP-15..17) is a MAJOR step. For a hand-maintained legacy this is the wrong granularity; the five abstract machines are not hashed at all, so **the part of the behaviour that is documentation is invisible to versioning, and the part that is code is over-sensitive**.
* **Foreign types are not interchangeable.** The model generates `enum class Turbine::BrakeVariant1::BrakeState` etc.; the runtime has `enum EBrakeState` in the same namespace with unscoped enumerators (`eBrakeStateApplied`) and `OperationManager::EMainStateType` elsewhere. Same names and numbering are not the same C++ type. To adopt generated code in place, either map by `cpp=` onto the existing enums (the language has `datatype cpp=` for opaque, but literals in guards then fail) or convert at the boundary. I modelled `MainStateType` and `OprCmd` as enums from `docs/signals.md` with **assumed numbering**: unverified, flagged in `Datatypes.kdl`.
* **Recommendation (hybrid, matches the migration plan step 4):** keep the model as the *contract* (interface, groups, alarms, parameters, features) plus the behaviour that is truly flat and combinational - `BrakeActualState`, the 16 simple alarms - and leave the other five machines hand-written behind `applicationStep()`, with the abstract machines kept as **reviewable documentation** (they already caught nothing wrong, but they validate names against the interface). Do **not** put `Behavior.kdl` into a released snapshot until GAP-3 (status), GAP-19 (initial values) and D2 (name collisions) are closed: otherwise the generated alarms are less safe than the runtime (false `BrakeWorn` on start-up, no signal-fault handling).
* Language extensions ordered by value: 19 (initial values) → 3 (status) → 4 (entry/exit + log) → 2 (hold on guards) → 1 (counters/windows) → 5 (hierarchy). With 1-6 + 11 + 19 the five abstract machines become generatable; GAP-7/8/9/10 need neighbour interfaces and the command/security decision.

## 6. Reproduce

```bash
cd icd-experiment/brake                     # branch experiment/behavior
make evidence                               # build_icd -> extend_icd (adds behavior + include)
PY=/home/mrbel/software-interface-management/model/.venv/bin/python
$PY tools/icd.py gen && $PY tools/icd.py validate && $PY tools/icd.py gen --check
$PY tools/icd.py check                      # FAILS on purpose: behaviour changes the 1.0.0 contract (§5)
$PY -m unittest discover -s tests           # 53 tests
```
