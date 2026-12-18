# Brake ICD - delta analysis against the runtime implementation

> Historical document (stage 1/2 of the first draft). Paths, namespaces (`Turbine::BrakeVariant1`) and the `signal-group` element are those of the layout before `Turbine::BrakeSystem`; see [README.md](README.md) and [Brake-ICD-Compliance.md](Brake-ICD-Compliance.md) for the current model.

Baseline: the ICD built from `attach.jsonl` ([Brake-ICD-Analysis.md](Brake-ICD-Analysis.md), `Turbine/BrakeVariant1`, 2 components, 2 interfaces, 6 signal groups).
Final source of truth: `currentRepo/phBrakeVariant1/` (C++ source, unit tests, PMX, docs) + `currentRepo/BrakeVariant1/*.yml` and `currentRepo/DataModel/` (data model).

Nothing was redesigned. The baseline generator ([`analysis/build_icd.py`](analysis/build_icd.py)) is unchanged and still reproduces the baseline byte for byte.
The runtime evidence is applied as a second stage ([`analysis/extract_runtime.py`](analysis/extract_runtime.py) → [`analysis/data/runtime_evidence.json`](analysis/data/runtime_evidence.json) → [`analysis/extend_icd.py`](analysis/extend_icd.py), `make evidence`).

| Marker | Meaning |
|---|---|
| ✅ | confirmed by the runtime |
| ✏️ | modified (baseline value replaced by runtime evidence) |
| ➕ | added (runtime has it, baseline did not) |
| ➖ | removed / retracted |
| ❓ | still open (no source can decide it) |

## 0. Verdict

* The baseline **structure** is correct and fully preserved: node `Turbine::BrakeVariant1`, components `CBrakeVariant1` / `CBrakeApplyAllowedRotorSpeed`, interfaces `IBrakeVariant1` / `IBrakeApplyAllowedRotorSpeed` 1.0.0, the 5 + 1 signal groups, all 59 parameters, all 26 alarms, all 32 required inputs, all 25 + 3 outputs, the composition edge.
* The baseline **content** was incomplete and partly wrong, mostly because `attach.jsonl` does not see `gate::COutput` (`AttachGate`), `command::cmds`, `ExternalCommand`, conditional attaching, and because the data-model alarm export had two text fields swapped.
* After the delta: `icd validate` 0 errors (26 `ALM002` warnings remain: no `Behavior.kdl`), `icd gen --check` clean, `icd check` passes, generated C++ compiles (`g++ -Wall -Wextra -Wpedantic -Werror`, foreign legacy types stubbed), the exported `attach.jsonl` reloads in SWIM, 47 tests pass (36 existing + 11 new runtime-conformance tests; the suite now takes 10 s instead of 834 s, see §6).

| | baseline | now |
|---|--:|--:|
| `IBrakeVariant1` provided signals (in groups / standalone) | 25 / 0 | 25 / **19** (17 gate outputs + 2 operation-control return states) |
| `IBrakeVariant1` required inputs (optional) | 31 (0) | 32 (**19**) - + operation-manager command |
| Parameters with a runtime default | 0 | **38** of 59 (the other 21 are set by PMX relations, see §3.3) |
| Alarms with corrected panel/log text | 0 | **26** |
| Alarms with a different shutdown type | - | **7** |
| Commands | 0 ("none attached") | **23 specified** (18 `command::cmds` + 5 `ExternalCommand`), still commented, see §5 |
| Variant features (`Turbine/Variants.kdl`) | 0 | **7** |
| Unresolved inputs ("class C") | 1 | **0** |
| Opaque enums with real enumerators | 0 | 4 |

## 1. Evidence used

| Source | Used for |
|---|---|
| `BrakeVariant1.cpp/.h`, `BrakeApplyAllowedRotorSpeed.cpp/.h`, `public.h` | every `attach`, `AttachGate`, `Cix_*.attach`, `ExternalCommand::Attach`, conditional attach logic (`AttachOptional` and helpers), enums, tag literals, behaviour |
| `Models/SubSys/BrakeVariant1/BrakeVariant1.pmx` | 60 parameters (type, SI unit, `ConstValue`, `UpdateCondition`, `Writable`), 13 relations (turbine type, safety hardware → `Px_` flags), `BrakeType` variant relation |
| `BrakeVariant1/*Sx.yml`, `*Parameters.yml`, `*Signals.yml`, `*Logs.yml` | alarm definitions (the 26 alarms exactly), parameter / signal descriptions, 2 operation logs |
| `Source/.../Test/*.cpp`, `ContacT/*.sui` | unit tests: 17 test classes / 320+ `TEST_DESCR`, each run in 3 configurations (`parameters.ini`, `parametersVidar.ini`, `parametersSafety.ini`); element → test links |
| `BrakeVariant1SafetySystemSim.h`, `Stub/*.cpp` | which neighbour provides which input (safety system, test functions, drive train, hydraulic station) |
| `docs/**`, `BrakeVariant1Integration.yml`, `BrakeVariant1.yml` | functional description, deployment sequences per release type, build dependencies |
| `DataModel/Catalog/MeasurementAndAction/**` | owner system, data type, domain, `[Rate]`, `[Sequence]` for 37 of the brake signal tags |

## 2. What is already correct (kept unchanged)

| Item | Runtime evidence |
|---|---|
| Node `Turbine::BrakeVariant1`, kind `variant`, 2 components in one namespace, `CBrakeVariant1Deployment` is only the allocator wrapper (`app_subsystem_allocator`) | `BrakeVariant1.cpp` last lines; `BrakeVariant1.yml` builds `BrakeVariant1.cpp` + `BrakeApplyAllowedRotorSpeed.cpp` into one loadable |
| Interface names, ids, version 1.0.0, `requires IBrakeApplyAllowedRotorSpeed 1.0` | `app::component<IBrakeApplyAllowedRotorSpeed>`; C++ interface exists |
| 56 + 3 parameters (names, count, C++ types) | 59 `attach(Px_…)` in source = 59 PMX `TargetParameters` (+ `SignalFaultDelay`, a shared `Turbine` parameter, 60 in total) |
| 31 inputs of `CBrakeVariant1` + 1 of the sub-component (names, types) | header declarations |
| 25 + 3 outputs (names, types, derived-status outputs `BrakeFeedbackApplied/Released`, `BrakeState`) | header declarations |
| 26 alarms: names, ids, UUIDs (except one), `initial-type`, `ack-type-required`, IEC category, engineering system | `BrakeVariant1/*Sx.yml` (26 files = 26 ICD alarms); 23 are attached as `CSupervisionObject` |
| The 7 datamodel alarms with only `/Turbine/Brake/…` names stay **excluded** | not in `BrakeVariant1/*.yml`, no `Sx_` in the source |
| `BrakeStatus`, `BrakePermissions`, `BrakeValves`, `SafetySystemRequests`, `BrakeDiagnostics`, `RotorSpeedLimit` groups and their members | contract construct; the runtime has none of them (every signal is its own tag). Kept as agreed; migration note in §7 |
| Cycle time 100 ms | DataModel `[Rate]`=100 ms / `Brake_Seq`; unit-test harness `create_test_component("CBrakeVariant1Deployment", …, 100)` (DFIG: `Brake_50_seq` = 50 ms) |
| `CBrake` stays out of scope; 7 alarms and `Brake/MotorModeAllowed` are shared with it | `Xx_MotorModeAllowed = "Brake/MotorModeAllowed"` |
| `BrakeVariant1Deployment`, stubs, Sim, test functions are not ICD nodes | `Stub/*`, `*Sim.cpp` |
| Feedback signals are flows, not `requires` edges (cycle via safety / ProdCtrl) | `Ix_ProdCtrlMainState` is a plain `dao::input` |

## 3. What was modified (✏️)

### 3.1 Incorrect in the baseline

| # | Baseline | Runtime | Change |
|--:|---|---|---|
| 1 | `paneltext` / `logtext` of all 26 alarms (panel = long text, log = short text) | `*Sx.yml`: `paneltext` is the short panel text (e.g. `BrakeAccumulatorPressLow___bar`), `logtext` the long one. The data-model export's GlobalText/ClassicText were mapped the wrong way round | swapped for all 26; explicit yml values override |
| 2 | `shutdown-type "none"` for `BrakeApplyError`, `BrakeAccDrainingTooOften`, `BrakeAccumulatorPressLow`, `BrakeLeakageLevel1`, 3 × `…CBActivated` | `pause-slow` in the yml (`Run` was read as "none") | 7 alarms → `pause-slow` (**contract**) |
| 3 | `BrakeSignalFault` uuid `1ef8dbb8-…` (shared with BrakeVariant2) | BrakeVariant1 defines its own `a645d7d5-…` (`is-a Turbine.BrakeSignalFault`) | uuid corrected, shared uuid kept in a comment (**contract**) |
| 4 | `sampleRateHz 100` on 5 signals | datamodel `Rate` is `100` with prefix *milli* = 100 ms = **10 Hz** (100 was read as Hz) | all signals `sampleRateHz 10` (group rule GRP006 holds) |
| 5 | "`CBrakeVariant1` attaches no command" | 18 `Cix_BrakeManualCtrl.attach` + 5 `ExternalCommand::Attach` in the constructor; **exactly the 23 datamodel candidates** (name by name) | §5 |
| 6 | "`RotorSpeedTooHigh` (sub-component) and input `BrakeRotorSpeedTooHigh` are probably one signal" | different: the input is the safety system's rotor-speed limit (used only if `!Px_BrakeApplyAllowedInterfaceUpdated`); `RotorSpeedTooHigh` reaches `CBrakeVariant1` through the **C++ call** `IBrakeApplyAllowedRotorSpeed::RotorSpeedTooHigh()`, only if `Px_BrakeApplyRotorSpeedLimitationEnabled` | speculation removed, both documented |
| 7 | `BrakeTestInProgress` "fully unresolved, no production provider" | `CBrakeVariant1TTFStub`: "simulating a software signal from TurbineTestFunctions subsystem"; the test function is production (it issues the `Cx_Start…TestValveControl` commands). Not an IO signal (absent from the DataModel) | provider `Turbine::TurbineTestFunctions` |
| 8 | 8 inputs "with no counterpart anywhere" | `BrakeThermistor*`, `BrakeWearIndicator*` = PTR `HS brake system`; `Brake*CBOk` = WIC/PIA (all 100 ms, `Brake_Seq`); the valve `…Faulty` tags exist only as `UndefinedSystem/UndefinedFunction` | counterparts documented (table in §4) |
| 9 | 8 + 10 inputs classed as "IO layer" / "injected by Sim" | the Sim comment: "safety system protocol signals owned by BrakeVariant1"; 14 inputs are produced by the **Safety System** (`BrakeVariant1SafetySystemSim.h` outputs) | provider `Turbine::SafetySystem` (binding layer, not in the snapshot) |
| 10 | enumerators of `BrakeState`, `BrakeApplyNotAllowedReason`, `BrakeReleaseNotAllowedReason`, `BrakeRequest` unknown (opaque) | `public.h` | real `enum`s (3 / 9 / 3 / 6 values, same numbering as the C++ enums). `docs/signals.md` also lists `Undefined` for `BrakeState`: the code has only `InTransition/Applied/Released` → code wins |
| 11 | `VolumeFlowRate` unit `m3/s` ("inferred") | PMX `SIUnit` = L/min | root datatype and `BrakeAccumulatorFlowRequest` → `L/min` |
| 12 | parameter placeholders (`default 0.0`, `access` unknown, `persistent` unknown, 59 × TODO description) | PMX `ConstValue`, units (`ThermalConditionStabilizeTime` is in hours, `BrakeApplyMaxTime` in minutes → converted to seconds), `UpdateCondition` (Production / Upgrade / Idle → `activation`), parameter server (→ `persistent #true` evidenced) | §3.3 |
| 13 | alarms `BrakeSignalFault`, `BrakeAccumulatorPressSignalFault`, `BrakePressSignalFault` "without attach evidence" | the status inputs are attached with `tag::Px_SignalFaultDelay` (`StatusSignalSupervision`, thermistor/valve ones with `tag::Sx_BrakeSignalFault`) and the yml defines the alarms with their `signals:` (e.g. `IO.BrakeAccumulatorPress`) | evidence upgraded (input → alarm mapping is by yml, not by an explicit attach) |
| 14 | alarms missing `max-auto-count/-period`, `stabilize-period` (5 alarms) | in the yml (`1 year` for `BrakeAccDrainingTooOften` is not a `Period`: kept omitted, commented) | added |
| 15 | `cycleMs 100  // TODO` | see §2 | evidence comment; sub-component is an `app::Subcomponent` scanned by its parent |

### 3.2 Conditional availability (was not modelled: everything looked mandatory)

`AttachOptional()` attaches by configuration. The ICD now says so: **19 required inputs are `optional=#true`** (MANDATORY→OPTIONAL = MINOR in the compatibility rules) and **7 features** are declared in the new [`Turbine/Variants.kdl`](Turbine/Variants.kdl) (variant-point `Brake`, variant `Variant1` ↔ PMX relation `BrakeVariant1Installed`; Variants 0/2/3 map to *NotInstalled*). Elements gated with `feature=`:

| Feature (runtime condition) | Provided elements | Optional inputs |
|---|---|---|
| `SafetyProtocolBrakeControl` (`SafetyProtocolInterface && BrakeApplyProtocolInterfaceUpdated`) | the 5 `SafetySystemBrake…Request` | – |
| `DirectValveControl` (the else branch) | `BrakeApplyValve1Open`, `BrakeApplyValve2Open`, `BrakeDrainValveOpen` | – |
| `ValveFaultSupervision` (`BrakeValveSupervisionEnabled`) | 3 `…Faulty` alarms, 3 acoustic requests | `Brake*Faulty` ×3 |
| `ValveCBFeedback` (`BrakeValvesCBFeedbackInstalled`) | 3 `…CBActivated` alarms, 1 acoustic request | `Brake*CBOk` ×3 |
| `EPitchBySafety` (`BrakeEPitchBySafetyEnabled`) | `BrakeEmergencyPitchActivated`, gate `BrakeSafetySystemAlarmDetected` | `SafetySystemBrakeAppliedEPitchActivate` |
| `ApplyErrorWarningMode` / `ApplyErrorAlarmMode` (`BrakeApplyErrorSupervisionType`) | `BrakeApplyError` / `BrakeApplyError1` (mutually exclusive) | – |
| *(no feature, optional only)* | – | `BrakeThermistorOK` ↔ `Thermistor1/2Ok`; `BrakeWearIndicatorOK` ↔ `WearIndicator1/2Ok`; `SafetySystemBrakeApplyAllowed` + `ApplyFailReason` ↔ `BrakeRotorSpeedTooHigh`; `SafetySystemBrakeReleaseAllowed` + `ReleaseFailReason`; `RotorLockSystemPosition` |

The sub-component interface is attached only if `Px_BrakeApplyRotorSpeedLimitationEnabled` (PMX default `false`): the `requires` is annotated; `requires` has no `optional` flag in the tooling.

The signal groups are kept as they are: `BrakeValves` mixes the always-present `BrakeSupplyValveOpen` with three feature-gated members, and `SafetySystemRequests` is entirely gated. A group is one struct, so a disabled member simply stays at its default; if a gated group must be absent as a whole, split it (that is a MAJOR change of the group).

### 3.3 Parameters: where the PMX decides

* 38 parameters have a single `ConstValue` → `default` set (e.g. `AccumulatorPressureHyst` 2 bar, `BrakeLeakageLevel1` 50, `ThermalConditionStabilizeTime` 3600 s, `BrakeApplyRotorSpeedMax` 0.5 rpm, `RotorSpeedMeanTime` 20 s, `BrakeManualModeReconnectTime` 2 s).
* 9 pressure limits are set **per turbine type** by the PMX relation `TurbineType` (e.g. `BrakeReleasePressureMinLimit` 45 … 130 bar): no single default exists; `default 0.0` stays, flagged as placeholder, the range of configured values is in the comment.
* 11 flags / enums come from relations on `SafetyHardware`, `SafetyApplicationVariant`, installed options, rotor-lock type (`ValveSupervisionEnabled`, `ApplyAllowedInterfaceUpdated`, `ReleaseAllowedInterfaceUpdated` (always `false` today), `SafetyProtocolInterface`, `BrakeApplyProtocolInterfaceUpdated`, `BrakeApplyErrorSupervisionType`, …); `GearRatio` is a formula over `HelperParameters.GearRatioValue`.
* `access` stays `RestrictedWrite` (PMX `Writable=true` only says "writable"; no role source exists, least privilege kept). `UpdateCondition` goes to `activation`; the 9 `Upgrade` parameters are the installation flags (50 are `Production`, 1 `Idle`).
* 30 parameter descriptions written from the source usage / yml; 0 `description "TODO"` remain.

## 4. What was added (➕)

| # | Item | Evidence |
|--:|---|---|
| 1 | **17 gate outputs** of `IBrakeVariant1` as provided signals with a new binding attribute `gate`: 9 `…AcousticSignallingRequest` (`Gx_AcousticSignallingRequest`), `ModeSelectorLEDFlashingRequest`, `HydrSupplyRequest`, `HydrPress{Max,Min}Request`, `HydrFlow{Max,Min}Request`, `MotorModeAllowed`, `BrakeSafetySystemAlarmDetected` | `AttachGate(…)` in the constructor / `AttachEmergencyPitchSignals`; invisible in `attach.jsonl` (that is why the baseline listed "no consumer of any kind" for most outputs). They cannot join a signal group: each one feeds a different consumer-owned gate. Tag literals: 5 from `public.h` (`HydrStation/BrakeVariant1/NormalOperation/PitchHydr/…`, `Brake/MotorModeAllowed`), the others follow `Turbine/BrakeVariant1/<Name>` (proven by the data-model signal `BrakeApplyTimeExceededAcousticSignallingRequest`; the generated `mpublic.h` is not in the repo) |
| 2 | Operation-manager ports: provided `BrakeCtrlReturnState`, `BrakeSupplyValveCtrlReturnState` (`SubOprCtrl::COprState`); required `BrakeVariant1OperationCommand` (`SubOprCtrl::COprCmd`, `m_OprCmd.Attach`) | constructor; VAX `SubOprCtrl/Turbine/BrakeVariant1/ManualCmdState`. Type name/tag of the command are inferred (marked) |
| 3 | `Turbine/Variants.kdl` + 7 features | §3.2 |
| 4 | Real enums; opaque `AcousticSignallingRequest`, `OprState`, `OprCmd` | `public.h`, source |
| 5 | Documented bit masks of the safety fail reasons (comments on the externals) | `BrakeApplyNotAllowedReason()`: bit0..4 = `SafetyRotorSpeedTooHigh`, `ModeSelectorPositionWrong`, `PitchAngleTooLow`, `SignalFaultAwaitingShutdown`, `AwaitingIdlePitchAngle`; release: **bit3 (0b01000)** = `RotorLockInTransit` |
| 6 | `RotorLockSystemPosition` observed values (1 = Retracted, 2 = Inserted) | `DetermineBrakeAppliedTooLong`, constructor |
| 7 | Trace enrichment: `source=` (runtime line), `test=` (unit-test class), `pmx=`, `yml=` on signals, parameters, alarms | all 26 alarms and 43 of 47 signals are exercised by a unit test class (not covered: `AccDrainingActive`, `RunningNumberOfBrakeAccDrainingActivations`, the 2 return states). Parameters are driven through the `parameters*.ini` files, so a per-parameter link is not derivable from the test source |
| 8 | Archive of the attach-only baseline contracts + machine-readable diff (`releases/archive/`) | §6 |
| 9 | Tooling: signal attribute `gate`; `compat.py` no longer reports an `optional` change of an external input as `EXTERNAL-CHANGED` (it is MINOR / MAJOR by direction, like internal inputs); test scratch copies no longer copy `currentRepo` | – |

### 4.1 Updated unresolved-input analysis (32 distinct tags; replaces §6 "UNRESOLVED INPUTS")

| Input | baseline provider | **runtime provider** | attached | catalog (owner/system, rate) |
|---|---|---|---|---|
| `BrakeAccumulatorPress`, `BrakePress` | IoLayer | IoLayer (`io::tag`) | always | WIC / Hydraulic Nacelle / Brake system, 100 ms |
| `BrakeApplyValve1/2CBOk`, `BrakeDrainValveCBOk` | IoLayer | IoLayer | `BrakeValvesCBFeedbackInstalled` | WIC / PIA, 100 ms |
| `BrakeThermistorOK` / `…1Ok` / `…2Ok` | IoLayer | IoLayer | `!`/`BrakeThermistorTwoSignalsInstalled` | PTR / HS brake system, 100 ms |
| `BrakeWearIndicatorOK` / `…1Ok` / `…2Ok` | IoLayer | IoLayer | `!`/`BrakeWearIndicatorTwoSignalsInstalled` | PTR / HS brake system, 100 ms |
| `GeneratorTachoSpeed` (sub-component) | IoLayer | IoLayer (`io::tag`) | with the sub-component | CCI / Control System Software, 100 ms |
| `BrakeApplyValve1/2Faulty`, `BrakeDrainValveFaulty` | IoLayer | **SafetySystem** | `BrakeValveSupervisionEnabled` | UndefinedSystem/UndefinedFunction ❓ no owner in the DataModel |
| `SafetySystemBrakeApplied`, `BrakeManualSwitchApplied`, `BrakeApplyValve1/2Opened`, `BrakeDrainValveOpened` | IoLayer | **SafetySystem** | always | CCI / Control System Software + PilzNac |
| `SafetySystemBrakeApplyAllowed`, `…ApplyFailReason`, `BrakeRotorSpeedTooHigh` | IoLayer / Sys8000MissingSignals | **SafetySystem** (on System-8000 the fail reason comes from the software component `CSys8000MissingSignals`) | `BrakeApplyAllowedInterfaceUpdated` (the last one: `!`) | CCI / Safety system / Protocol Signals; rate 10 ms (`SafetySystemProtocolDebug_Seq`) |
| `SafetySystemBrakeReleaseAllowed`, `…ReleaseFailReason` | IoLayer | **SafetySystem** | `BrakeReleaseAllowedInterfaceUpdated` (false in every config today) | CCI / Safety system |
| `SafetySystemBrakeAppliedEPitchActivate` | IoLayer | **SafetySystem** | `BrakeEPitchBySafetyEnabled` | CCI / Control System Software |
| `RotorLockSystemPosition` | IoLayer | **RotorLock** | `RotorLockFeedbackSignalAvailable` (PMX: true for rotor lock "Variant 1") | NLE / RotorLock, domain Safety |
| `BrakeTestInProgress` | **Unresolved** | **TurbineTestFunctions** | always | not an IO signal |
| `WindSpeedExpMean100s`, `ProductionControllerMainState`, `MainTurbineCommandOutput`, `MainTurbineState` | WIS / ProdCtrl / OperationManagerImpl | unchanged | always | software |

Class A (5), class B (26 → 12 IoLayer, 14 SafetySystem) and class C (1) of the baseline collapse into: **production-software providers 6, IO hardware 12, Safety System 14**, 0 unresolved. All of them are still `external=#true` because none of these neighbours has an ICD interface yet (§8).

### 4.2 Updated output / consumer view

* The 5 `SafetySystemBrake…Request` and 3 valve outputs are consumed by the Safety System (`CBrakeVariant1SafetySystemSim` inputs) - baseline said "only Sim consumers".
* The gate outputs have **consumer-owned gates**: `Gx_AcousticSignallingRequest`, `Gx_HydrSupplyRequest`, `Gx_Hydr{Press,Flow}{Max,Min}Request` (hydraulic station, `HydrStationCommon.h`), `Gx_ModeSelectorLEDFlashingRequest`, `Gx_MotorModeAllowed` (shared with `CBrake`), `Gx_SafetySystemAlarmDetected`. Their owners have no ICD interface yet.
* `BrakeFeedbackApplied` keeps its 5 production consumers; the group migration risk (§7) stays.

## 5. Commands (decision needed)

All 23 command candidates are real and owned by `CBrakeVariant1`. [`Commands.kdl`](Turbine/BrakeVariant1/CBrakeVariant1/Commands.kdl) now carries description, preconditions, response and the runtime handler for each (derived from the handlers); it stays **commented out** because a `command` requires a `Security.kdl` `authorize` entry (SEC001) and **no source defines roles for the brake commands**. Enabling them needs one decision by the owner (role names), nothing else. The 8 `…TestValveControl` commands are issued by the TurbineTestFunctions brake test (`BrakeTestInProgress`).

## 6. Versioning and compatibility

* Per `Brake-ICD-Analysis.md` §13.1 the 1.0.0 contracts are an **unreleased draft** ("fill the placeholders … `icd snapshot --force` only while no real release exists"), and nothing pins them: the only `requires` is intra-node. Therefore both interfaces **stay 1.0.0** and are re-baselined; the interface names, ids, versions and the `requires … 1.0` pin are unchanged.
* The attach-only 1.0.0 contracts are archived untouched in [`releases/archive/`](releases/archive) together with the tool's own classification of what changed:
  `IBrakeVariant1`: **55 MAJOR** (35 parameter defaults, 7 shutdown types, 5 sample-rate decreases 100→10 Hz, 5 type changes = 4 enums opaque→real + the `VolumeFlowRate` unit, 1 parameter unit, 1 uuid, 1 new mandatory input), **69 MINOR** (19 inputs became optional, 19 new provided items, 16 sample-rate increases, 15 alarm auto-reset attributes), 17 NONE (features).
  `IBrakeApplyAllowedRotorSpeed`: 2 MAJOR (defaults of `BrakeApplyRotorSpeedMax`, `RotorSpeedMeanTime`), 3 MINOR (sample rates).
* If anybody already consumed the attach-only 1.0.0, declare **2.0.0 / 2.0.0** instead: it is mechanical (`version=` + `Versioning.kdl` + `requires … version="2.0"` + `icd snapshot`), and the diff above is exactly the release note.
* Compatibility matrix (updated): `IBrakeApplyAllowedRotorSpeed 1.0.0` → `IBrakeVariant1` (`requires 1.0`) ✅ compatible; all other edges are still unversioned externals (§8); the 19 optional inputs and 8 gate consumers cannot be version-checked until their owners model an interface.
* Tests: the full suite took 834 s because every test copied `currentRepo` (550 MB DataModel); excluding it makes the 47 tests run in 10 s. `tests/test_runtime_evidence.py` (new, 11 tests) fails if the model drifts from the runtime: every runtime output / gate / input / parameter / supervision / command is present, conditional inputs are optional, conditional outputs carry a declared feature, defaults equal the PMX, alarm fields equal the yml, enums equal `public.h`.

## 7. Items to remove / retract (➖)

| Item | Why |
|---|---|
| Baseline statement "no production command attach calls" (`Commands.kdl` header, §5) | wrong, §3.1 #5 |
| `Turbine::Unresolved::BrakeTestInProgress` (class C) | §3.1 #7 |
| "probably one signal" pairing of `RotorSpeedTooHigh` / `BrakeRotorSpeedTooHigh` | §3.1 #6 |
| "Ownership of the 24 command interfaces unconfirmed" | confirmed: 23 attached by `CBrakeVariant1` (the 24th, a BrakeVariant2 pump command, stays excluded) |
| `sampleRateHz 100`, `shutdown-type "none"` on 7 alarms, `m3/s` for the brake flow, opaque enum placeholders, 59 × `TODO: description`, `cycleMs … TODO` | replaced by evidence |
| "26 `ALM002` warnings are not recoverable" | still true as a whole (`when` expressions are not in any data source), but the `Supervise*` functions show that the simple ones can be modelled (see §8) |

## 8. Still open (❓) - cannot be decided from the runtime sources

| Item | Needed from |
|---|---|
| `timeoutMs` of all 47 signals (the DataModel only has `[Latency]`, which is not a staleness timeout) | signal owner |
| `quality` of plain `dao::input/output` ports (only `signals::S*AndStatus` ports are known to carry a status) | framework owner |
| 21 parameter defaults that depend on turbine type / safety hardware (a single default does not exist); formal `range`s | parameter owner |
| Roles for the 23 commands (`Security.kdl`) | security owner |
| `requirement=` ids (`REQ-BRK-TBD`): `readme.md` names FD DMS 0002-3549 but says the number "may be incorrect" | requirements owner |
| `Behavior.kdl` supervision expressions for the 26 alarms (the logic exists in `Supervise*` functions and `docs/functions/supervise_*.md`; trivial ones, e.g. `BrakeApplyValve1Faulty = Ix_BrakeApplyValve1Faulty`, `BrakeWorn = !BrakeWearIndicatorOK`, are ready to be modelled, the timer / HSM based ones are not) | modelling effort, not evidence |
| Literal tag strings of 12 gate outputs (1 of them proven by the data model) + `BrakeVariant1OperationCommand` | generated `mpublic.h` / operation-manager owner |
| ICD interfaces for the neighbours (Safety System, IO layer, WIS, ProdCtrl, OperationManager, TurbineTestFunctions, HydrStation, acoustic signalling, RotorLock) so that the externals become `requires … version=…` | owners |
| Valve `…Faulty` tags exist only as `UndefinedSystem/UndefinedFunction` in the DataModel | datamodel owner |
| HSM state outputs (`BrakeCtrlState`, `ActualBrakeState`, `BrakeSupplyValveState`, `FeedbackState`, `BrakeExpectedStateCtrlState`, `MonitorLowAccPress`) and the 2 operation logs (`Lx_BrakeApplied/Released`) are published by the runtime but deliberately **not** in the contract (diagnostics, enum numbering of 3 of 6 unknown); add them if a consumer appears | decision |
| Group migration: the runtime publishes 25 individual tags, the ICD one tag per group; the 5 consumers of `BrakeFeedbackApplied` must agree before groups are rolled out | consumer owners |

## 9. Runtime findings worth a look (not ICD errors)

| Finding | Where |
|---|---|
| Doc vs code: `ReleaseFailReason` bit for `RotorLockInTransit` is **bit 3** in the code (and its comment), `docs/signals.md` says Bit0. `docs/signals.md` also lists `BrakeState = Undefined`, typo `SafetySystemBrakeReleasedAllowed`, `Px_BrakeReleasedAllowedInterfaceUpdated` (code: `…ReleaseAllowed…`) | `BrakeReleaseNotAllowedReason()` |
| `SetBrakeValves()` tests only `Px_BrakeApplyProtocolInterfaceUpdated`, while the ports are attached only if `Px_SafetyProtocolInterface && Px_BrakeApplyProtocolInterfaceUpdated`. The PMX relations never produce `ApplyProtocolInterfaceUpdated=true` without `SafetyProtocolInterface=true`, so it is latent, but it is an undocumented invariant (add it as a PMX/ICD constraint) | `BrakeVariant1.cpp` |
| `Px_BrakeReleaseAllowedInterfaceUpdated` is `false` in every PMX relation ("until these signals are available"): the two release-allowed inputs are currently dead | PMX, `AttachReleaseAllowedSignals` |
| `BrakeApplyError` / `BrakeApplyError1` are mutually exclusive by `Px_BrakeApplyErrorSupervisionType`; if the string is neither value, **no** apply error is ever reported | `SetBrakeApplySupervision` |
| Alarm texts: `BreakVariant1 - …` typo (2 alarms), `BrakeDrainValveCBActivated` says "Brake Apply Valve 3 CB Activated" | `*Sx.yml` (kept verbatim in the ICD) |
| `brake_apply_allowed_rotor.md` mentions `Px_RotorSpeedFilterConstant`; the parameter is `Px_RotorSpeedMeanTime` | docs |
| `Makefile` target `cpp-test` calls `tests/run_cpp_tests.sh`, which does not exist | pre-existing, untouched |

## 10. Files

Changed: `Turbine/Architecture.kdl`, `Turbine/Datatypes.kdl`, `Turbine/BrakeVariant1/**` (`*.kdl`, generated `.h/.cpp/README`), `releases/*@1.0.0*` (re-baselined), `exports/*`, `templates/element-templates.kdl` (+`gate`), `tools/icdlib/compat.py`, `tests/test_multi_component.py` (copy ignore, one brittle literal), `Makefile`, `Brake-ICD-Analysis.md` (pointer).
New: `Turbine/Variants.kdl`, `analysis/extract_runtime.py`, `analysis/extend_icd.py`, `analysis/data/runtime_evidence.json`, `tests/test_runtime_evidence.py`, `releases/archive/*`, this file.

Reproduce:

```bash
cd icd-experiment/brake
make evidence                                   # extract_runtime -> build_icd (baseline) -> extend_icd
PY=/home/mrbel/software-interface-management/model/.venv/bin/python
$PY tools/icd.py gen && rm releases/*.kdl && $PY tools/icd.py snapshot      # only while the interfaces are an unreleased draft
$PY tools/icd.py validate && $PY tools/icd.py gen --check && $PY tools/icd.py check
$PY tools/icd.py export --out exports
$PY -m unittest discover -s tests
```
