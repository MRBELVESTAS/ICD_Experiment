#!/usr/bin/env python3
"""Stage 2 of the Brake ICD pipeline: extend the generated draft model with the evidence of the RUNTIME implementation.

    build_icd.py      attach.jsonl  -> Turbine/**/*.kdl        (stage 1, unchanged: the baseline)
    extract_runtime.py  runtime source / PMX / DataModel / tests -> analysis/data/runtime_evidence.json
    extend_icd.py     runtime_evidence.json -> patches the stage-1 files in place   (this script)

The script EXTENDS, it does not redesign: element names, ids, groups, component structure and interface names are kept.
It replaces placeholders / inferred values by runtime evidence, adds what the runtime has and the baseline lacked
(17 gate outputs, operation-control ports, variant features, conditional availability), corrects what was wrong
(alarm panel/log texts, shutdown types, alarm UUID, sample rate, provider classification) and records the source of
every change in the `trace` of the element.  Run it exactly once after build_icd.py (it refuses to run twice).

Usage: python3 analysis/extend_icd.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = json.loads((Path(__file__).parent / 'data' / 'runtime_evidence.json').read_text())
T = ROOT / 'Turbine'
NODE = T / 'BrakeVariant1'
MAIN, SUB = NODE / 'CBrakeVariant1', NODE / 'CBrakeApplyAllowedRotorSpeed'
MARK = '// runtime-evidence: applied'
CPP = 'application/phBrakeVariant1/Source/BrakeVariant1/'

ports = {}
for p in EV['ports']:
    if p['kind'] in ('input', 'output', 'gate'):
        ports.setdefault((p['comp'], re.sub(r'^[IOPS]x_', '', p['member'])), p)
pmx = EV['pmx']
yml = EV['datamodel_yml']
cover = EV['tests']['coverage']
cat = EV['datamodel_catalog']

CYCLE = 'sampleRateHz 10  // runtime: DataModel [Rate]=100 ms (Brake_Seq) = 10 Hz; unit-test harness runs CBrakeVariant1Deployment at 100 ms (DFIG: Brake_50_seq 50 ms)'


# ------------------------------------------------------------------ text helpers
def q(s):
    s = re.sub(r'\s+', ' ', str(s)).strip()
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def blocks(text):
    """(preamble, [block, ...]) - blocks are top-level `kind "name" ... { ... }` elements."""
    ms = list(re.finditer(r'^(?:signal-group|signal|parameter|alarm|datatype|enum) "[^"]+".*?\{\n.*?\n\}\n', text, re.S | re.M))
    pre = text[:ms[0].start()] if ms else text
    return pre, [m.group(0) for m in ms]


def join(pre, bl):
    return pre + '\n'.join(bl)


def name_of(b):
    return re.match(r'^[\w-]+ "([^"]+)"', b).group(1)


def get(b, key):
    m = re.search(rf'^    {re.escape(key)} (.*)$', b, re.M)
    return m.group(1) if m else None


def setl(b, key, line, before='trace'):
    """Replace the attribute line `key` (or insert `line` before the trace line)."""
    pat = re.compile(rf'^    {re.escape(key)} .*$', re.M)
    if pat.search(b):
        return pat.sub(lambda _: '    ' + line, b, count=1)
    i = b.rfind(f'    {before} ')
    return b[:i] + '    ' + line + '\n' + b[i:] if i >= 0 else b.rstrip('}\n') + '    ' + line + '\n}\n'


def insert_before(b, key, line):
    i = b.find(f'    {key} ')
    return b[:i] + '    ' + line + '\n' + b[i:]


def dell(b, key):
    return re.sub(rf'^    {re.escape(key)} .*\n', '', b, flags=re.M)


def add_header_prop(b, prop):
    return re.sub(r'^([\w-]+ "[^"]+" id="[^"]+" since="[^"]+")', rf'\1 {prop}', b, count=1)


def add_trace(b, extra):
    m = re.search(r'^    trace (.*)$', b, re.M)
    if not m:
        return setl(b, 'trace', f'trace {extra}')
    return b[:m.end()] + ' ' + extra + b[m.end():] if extra not in m.group(1) else b


def short_loc(p):
    return p['loc'].split('Source/BrakeVariant1/')[-1]


def tests_for(name):
    cs = cover.get(name)
    cs = [c for c in (cs or []) if c != 'CBrakeVariant1Test']
    return ','.join(f'BrakeVariant1Test.cpp:{c}' for c in cs[:3]) if cs else None


# ------------------------------------------------------------------ features (variant matrix, from runtime conditions)
FEATURES = {
    'SafetyProtocolBrakeControl': 'Px_SafetyProtocolInterface && Px_BrakeApplyProtocolInterfaceUpdated: brake valves are commanded through safety-protocol requests',
    'DirectValveControl': 'NOT SafetyProtocolBrakeControl: the three valve outputs BrakeApplyValve1/2Open and BrakeDrainValveOpen are attached',
    'ValveFaultSupervision': 'Px_BrakeValveSupervisionEnabled: valve fault inputs and supervisions',
    'ValveCBFeedback': 'Px_BrakeValvesCBFeedbackInstalled: circuit-breaker feedback inputs and supervisions',
    'EPitchBySafety': 'Px_BrakeEPitchBySafetyEnabled: emergency pitch when the brake is applied too long',
    'ApplyErrorWarningMode': 'Px_BrakeApplyErrorSupervisionType == "WarningMode": brake apply error reported as warning (BrakeApplyError)',
    'ApplyErrorAlarmMode': 'Px_BrakeApplyErrorSupervisionType == "AlarmMode": brake apply error reported as alarm (BrakeApplyError1)',
}
SIG_FEATURE = {
    'SafetySystemBrakeManualControlRequest': 'SafetyProtocolBrakeControl', 'SafetySystemBrakeApplyRequest': 'SafetyProtocolBrakeControl',
    'SafetySystemBrakeApplyValve1ManualOpenRequest': 'SafetyProtocolBrakeControl',
    'SafetySystemBrakeApplyValve2ManualOpenRequest': 'SafetyProtocolBrakeControl',
    'SafetySystemBrakeDrainValveManualOpenRequest': 'SafetyProtocolBrakeControl',
    'BrakeApplyValve1Open': 'DirectValveControl', 'BrakeApplyValve2Open': 'DirectValveControl', 'BrakeDrainValveOpen': 'DirectValveControl',
    'BrakeSafetySystemAlarmDetected': 'EPitchBySafety',
    'BrakeApplyValvesCBAcousticSignallingRequest': 'ValveCBFeedback',
    'BrakeApplyValve1FaultyAcousticSignallingRequest': 'ValveFaultSupervision',
    'BrakeApplyValve2FaultyAcousticSignallingRequest': 'ValveFaultSupervision',
    'BrakeDrainValveFaultyAcousticSignallingRequest': 'ValveFaultSupervision',
}
ALARM_FEATURE = {
    'BrakeApplyValve1Faulty': 'ValveFaultSupervision', 'BrakeApplyValve2Faulty': 'ValveFaultSupervision',
    'BrakeDrainValveFaulty': 'ValveFaultSupervision',
    'BrakeApplyValve1CBActivated': 'ValveCBFeedback', 'BrakeApplyValve2CBActivated': 'ValveCBFeedback',
    'BrakeDrainValveCBActivated': 'ValveCBFeedback',
    'BrakeEmergencyPitchActivated': 'EPitchBySafety',
    'BrakeApplyError': 'ApplyErrorWarningMode', 'BrakeApplyError1': 'ApplyErrorAlarmMode',
}

# ------------------------------------------------------------------ descriptions (doc layer; only where the baseline says TODO)
DESC = {
    'SafetySystemBrakeManualControlRequest': 'Request to the Safety System to take manual control of the brake valves (set whenever the brake valves are driven through the safety protocol).',
    'SafetySystemBrakeApplyRequest': 'Request to the Safety System to apply the brake (safety protocol interface, Px_BrakeApplyProtocolInterfaceUpdated).',
    'SafetySystemBrakeApplyValve1ManualOpenRequest': 'Request to the Safety System to open brake apply valve 1 while manual valve control is requested.',
    'SafetySystemBrakeApplyValve2ManualOpenRequest': 'Request to the Safety System to open brake apply valve 2 while manual valve control is requested.',
    'SafetySystemBrakeDrainValveManualOpenRequest': 'Request to the Safety System to open the brake drain valve while manual valve control is requested.',
    'BrakeState': 'Actual brake state determined from the brake pressure: InTransition, Applied or Released (status follows the status of the BrakePress input).',
    'BrakeExpectedState': 'Brake state expected by the turbine control (Released or Applied); the brake feedback supervision compares it with BrakeState.',
    'BrakeFeedbackReleased': 'True when the brake pressure is below the release limit (brake released). Status follows the BrakePress input.',
    'BrakeOperationRequest': 'Request currently issued by the brake control state machine: Release, Apply, Drain, ManualRelease, ManualApply or ManualValveCtrl.',
    'BrakeApplyAllowed': 'True when the brake may be applied: the safety system allows it, the brake temperature is OK and the rotor speed is not too high.',
    'BrakeReleaseAllowed': 'True when the brake may be released: the safety system allows it (always true while Px_BrakeReleaseAllowedInterfaceUpdated is false).',
    'BrakeApplyNotAllowedReason': 'Reason why BrakeApplyAllowed is false (None, SafetyRotorSpeedTooHigh, ModeSelectorPositionWrong, PitchAngleTooLow, SignalFaultAwaitingShutdown, AwaitingIdlePitchAngle, BlockedBySafety, TemperatureTooHigh, RotorSpeedTooHigh).',
    'BrakeReleaseNotAllowedReason': 'Reason why BrakeReleaseAllowed is false (None, RotorLockInTransit, BlockedBySafety).',
    'ActivationCounter': 'Number of brake supply valve activations inside the leakage sliding window (Px_BrakeLeakageSlidingWindowTime).',
    'BrakeAccDrainingCounter': 'Number of brake accumulator draining activations inside the sliding window (Px_BrakeAccDrainingMaxActivationTime).',
    'TurbineControlBrakeApplied': 'True when the brake is applied on request of the turbine control (logged with Lx_BrakeApplied / Lx_BrakeReleased).',
    'BrakeAccumulatorPressTooHigh': 'True when the brake accumulator pressure exceeds Px_BrakeAccumulatorPressureMaxLimit; triggers accumulator draining.',
    'RunningNumberOfBrakeAccDrainingActivations': 'Running count of accumulator draining activations inside the current sliding window (debug).',
    'AccDrainingActive': 'True while the brake accumulator is being drained (debug); supervised by BrakeDrainingDurationError.',
    'RotorSpeedTooHigh': 'True when FilteredRotorSpeed exceeds BrakeApplyRotorSpeedMax. Also handed to CBrakeVariant1 through the C++ interface IBrakeApplyAllowedRotorSpeed::RotorSpeedTooHigh() (only when Px_BrakeApplyRotorSpeedLimitationEnabled).',
    'FilteredRotorSpeed': 'Rotor speed: generator tacho speed filtered by a running mean (Px_RotorSpeedMeanTime) and divided by Px_GearRatio.',
    'BrakeApplyRotorSpeedMax': 'Echo of parameter Px_BrakeApplyRotorSpeedMax, the rotor speed above which the brake must not be applied.',
}

DESC.update({
    'GearRatio': 'Gear ratio between generator and rotor; FilteredRotorSpeed = filtered GeneratorTachoSpeed / GearRatio. Set per turbine type (PMX HelperParameters.GearRatioValue).',
    'RotorSpeedMeanTime': 'Averaging time of the running-mean filter applied to the generator tacho speed (never below the scan time).',
    'BrakeReleasePressureMinLimit': 'Minimum brake accumulator pressure required to release the brake manually (IsManualReleaseRequested).',
    'BrakeAccDrainingPressLimit': 'Brake pressure limit used while draining the brake accumulator (BrakeCtrl DrainAccPress state).',
    'BrakeSupplyValvePressAppliedLimit': 'Brake pressure limit for the supply valve control when the brake is applied (valve closes above the limit + hysteresis).',
    'BrakeSupplyValvePressReleasedLimit': 'Brake pressure limit for the supply valve control when the brake is released (valve opens below the limit - hysteresis).',
    'BrakeSupplyValvePressHyst': 'Pressure hysteresis of the brake supply valve pressure limits.',
    'BrakeAccumulatorFlowRequest': 'Minimum flow requested from the hydraulic station while the supply valve is opened to charge the brake accumulator.',
    'BrakePressureSupervisionTime': 'Time the brake pressure must exceed BrakePressureHigh before the high-pressure condition monitor reports.',
    'BrakeStateSettleTime': 'Time the brake state must be stable before the low accumulator pressure supervision evaluates it.',
    'BrakeThermistorTwoSignalsInstalled': 'True if the brake has two thermistor signals (BrakeThermistor1Ok/2Ok) instead of one (BrakeThermistorOK).',
    'BrakeWearIndicatorTwoSignalsInstalled': 'True if the brake has two wear indicator signals (BrakeWearIndicator1Ok/2Ok) instead of one (BrakeWearIndicatorOK).',
    'BrakeValvesCBFeedbackInstalled': 'True if circuit-breaker feedback of the brake valves is installed (BrakeApplyValve1/2CBOk, BrakeDrainValveCBOk).',
    'BrakeFeedbackAppliedPress': 'Brake pressure above which (plus hysteresis) the brake is regarded as applied.',
    'BrakeFeedbackAppliedPressHyst': 'Hysteresis of the applied-brake pressure limit.',
    'BrakeFeedbackReleasedPress': 'Brake pressure below which (minus hysteresis) the brake is regarded as released.',
    'BrakeFeedbackReleasedPressHyst': 'Hysteresis of the released-brake pressure limit.',
    'BrakeLeakageBrakeReleaseStableTime': 'Time the brake must have been released before supply valve activations are counted for the leakage supervision.',
    'BrakeLeakageSlidingWindowBinTime': 'Bin size of the sliding window that counts brake supply valve activations.',
    'BrakeValveSupervisionEnabled': 'True if the safety system reports valve faults (BrakeApplyValve1/2Faulty, BrakeDrainValveFaulty) and the valve supervisions are active.',
    'BrakeSupplyValvePressStableTime': 'Time the brake pressure must be stable before the supply valve control changes state.',
    'BrakeAccDrainingSlidingWindowBinTime': 'Bin size of the sliding window that counts brake accumulator draining activations.',
    'BrakeAccDrainingBrakeReleaseStableTime': 'Time the brake must have been released before accumulator draining may be activated.',
    'BrakeApplyAllowedInterfaceUpdated': 'True if the safety system provides SafetySystemBrakeApplyAllowed / ApplyFailReason; false: the hardware signal BrakeRotorSpeedTooHigh is used.',
    'BrakeReleaseAllowedInterfaceUpdated': 'True if the safety system provides SafetySystemBrakeReleaseAllowed / ReleaseFailReason; false: release is always allowed.',
    'BrakeApplyErrorSupervisionType': 'How a brake apply error is reported: "WarningMode" raises BrakeApplyError, "AlarmMode" raises BrakeApplyError1.',
    'BrakeApplyRotorSpeedLimitationEnabled': 'Enables the optional rotor-speed limitation of brake apply (attaches CBrakeApplyAllowedRotorSpeed).',
    'SafetyProtocolInterface': 'True if the brake valves are connected to the safety system through a protocol instead of hardware signals.',
    'BrakeApplyProtocolInterfaceUpdated': 'True if the brake is commanded through the SafetySystemBrake*Request protocol signals (requires SafetyProtocolInterface).',
    'BrakeManualModeReconnectTime': 'Time allowed to re-enter service mode after leaving it before the manual brake control returns to normal.',
})

# new provided signals: (name, type, unit, gate, description, runtime tag symbol)
GATES = [
    ('BrakeApplyErrorAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request (Deactivate / Caution) while the brake apply/release feedback supervision reports an error.'),
    ('BrakePressLowAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request while the brake accumulator pressure is low.'),
    ('BrakeHotAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request (Caution) while the brake thermistor reports a hot brake.'),
    ('BrakeWornAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request (Caution) while the brake wear indicator reports a worn brake.'),
    ('BrakeApplyValvesCBAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request (Caution) when both apply-valve circuit breakers are activated (only with ValveCBFeedback).'),
    ('BrakeApplyValve1FaultyAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request (Caution) while brake apply valve 1 is reported faulty (only with ValveFaultSupervision).'),
    ('BrakeApplyValve2FaultyAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request (Caution) while brake apply valve 2 is reported faulty (only with ValveFaultSupervision).'),
    ('BrakeDrainValveFaultyAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Acoustic signalling request (Caution) while the brake drain valve is reported faulty (only with ValveFaultSupervision).'),
    ('BrakeApplyTimeExceededAcousticSignallingRequest', 'AcousticSignallingRequest', 'none', 'Gx_AcousticSignallingRequest', 'Signal to activate the acoustic signalling when the brake has been applied for too long (Px_BrakeApplyMaxTime).'),
    ('ModeSelectorLEDFlashingRequest', 'Boolean', 'none', 'Gx_ModeSelectorLEDFlashingRequest', 'Request to flash the mode-selector attention LED while the brake is not released.'),
    ('HydrSupplyRequest', 'Boolean', 'none', 'Gx_HydrSupplyRequest', 'Request to the hydraulic station to supply the brake circuit (brake supply valve control).'),
    ('HydrPressMaxRequest', 'Pressure', 'bar', 'Gx_HydrPressMaxRequest', 'Maximum pressure requested from the hydraulic station for the brake circuit ("don\'t care" value when not constrained).'),
    ('HydrPressMinRequest', 'Pressure', 'bar', 'Gx_HydrPressMinRequest', 'Minimum pressure requested from the hydraulic station for the brake circuit.'),
    ('HydrFlowMaxRequest', 'VolumeFlowRate', 'L/min', 'Gx_HydrFlowMaxRequest', 'Maximum flow requested from the hydraulic station for the brake circuit.'),
    ('HydrFlowMinRequest', 'VolumeFlowRate', 'L/min', 'Gx_HydrFlowMinRequest', 'Minimum flow requested from the hydraulic station for the brake circuit (Px_BrakeAccumulatorFlowRequest while the supply valve is opened for accumulator charging).'),
    ('MotorModeAllowed', 'Boolean', 'none', 'Gx_MotorModeAllowed', 'True only when the brake is fully released; motor mode is not allowed otherwise. Tag Brake/MotorModeAllowed is shared with CBrake.'),
    ('BrakeSafetySystemAlarmDetected', 'Boolean', 'none', 'Gx_SafetySystemAlarmDetected', 'True when the brake has been applied for too long (emergency pitch by the safety system); only with EPitchBySafety.'),
]
OPR = [('BrakeCtrlReturnState', 'OprState', 'Return state of the brake control to the Operation Manager (SubOprCtrl::COprState; Initialised / Manual / Auto / Stopped observed).'),
       ('BrakeSupplyValveCtrlReturnState', 'OprState', 'Return state of the brake supply valve control to the Operation Manager (SubOprCtrl::COprState).')]


def gate_port(name):
    return next(p for p in EV['ports'] if p['kind'] == 'gate' and p['member'] == f'Ox_{name}')


# ------------------------------------------------------------------ externals: classification by runtime evidence
SAFETY = set(EV['safety_sim']['outputs'])
PROVIDER = {  # tags with an explicit production provider elsewhere
    'WindSpeedExpMean100s': 'Turbine::WIS', 'ProductionControllerMainState': 'Turbine::ProdCtrl',
    'MainTurbineCommandOutput': 'OperationManagerImpl', 'MainTurbineState': 'OperationManagerImpl',
    'BrakeTestInProgress': 'Turbine::TurbineTestFunctions',  # CBrakeVariant1TTFStub: "simulating a software signal from TurbineTestFunctions"
    'RotorLockSystemPosition': 'Turbine::RotorLock',          # DataModel Catalog NLE/RotorLock
}


def provider_of(short):
    if short in PROVIDER:
        return PROVIDER[short], 'production provider (runtime evidence)'
    if short in SAFETY:
        return 'Turbine::SafetySystem', 'Safety System protocol/PilzNac signal ("owned by BrakeVariant1" in BrakeVariant1SafetySystemSim.h)'
    return 'Turbine::IoLayer', 'IO hardware (io::tag)'


EXT_NOTE = {
    'SafetySystemBrakeApplyFailReason': 'bit mask: Bit0 RotorSpeedTooHigh, Bit1 ModeSelectorPositionWrong, Bit2 PitchAngleTooLow, Bit3 SignalFaultAwaitingShutdown, Bit4 AwaitingIdlePitchAngle (BrakeVariant1.cpp BrakeApplyNotAllowedReason)',
    'SafetySystemBrakeReleaseFailReason': 'bit mask: Bit3 (0b01000) RotorLockInTransit - docs/signals.md says Bit0, the runtime code uses Bit3 (code wins)',
    'RotorLockSystemPosition': 'enum observed: 1 = Retracted (initial value), 2 = Inserted (DetermineBrakeAppliedTooLong); docs: Invalid, Retracted, Inserted, Transition',
    'BrakeRotorSpeedTooHigh': 'safety rotor-speed limit; NOT the output RotorSpeedTooHigh of CBrakeApplyAllowedRotorSpeed',
}


def rebuild_required(text):
    out, seen = [], set()
    for line in text.splitlines():
        m = re.match(r'^        signal "([^"]+)" external=#true type="([^"]+)"', line)
        if not m:
            out.append(line)
            continue
        short = m.group(1).split('::')[-1]
        seen.add(short)
        prov, why = provider_of(short)
        p = ports.get(('CBrakeVariant1', short)) or ports.get(('CBrakeApplyAllowedRotorSpeed', short))
        if short in ('MainTurbineCommandOutput', 'MainTurbineState'):
            p = ports.get(('CBrakeVariant1', {'MainTurbineCommandOutput': 'MainTurbineCmd', 'MainTurbineState': 'MainTurbineState'}[short]))
        cond = p['cond'] if p else None
        fq = f'{prov}::{short}'
        opt = ' optional=#true' if cond else ''
        note = f'// {why}'
        if cond:
            note += f'; attached only if {cond}'
        if short in EXT_NOTE:
            note += f'; {EXT_NOTE[short]}'
        out.append(f'        signal {q(fq)} external=#true type="{m.group(2)}"{opt}  {note}')
    return '\n'.join(out) + '\n'


# ------------------------------------------------------------------ parameters
def conv(p, icd_type):
    c = p['const']
    if c is None or c.startswith('='):
        return None
    if icd_type == 'Boolean':
        return '#true' if c.lower() == 'true' else '#false'
    v = float(c)
    u = p.get('si_unit') or ''
    if 'hour' in u:
        v *= 3600
    elif '(min)' in u:
        v *= 60
    return str(int(v)) if icd_type in ('Natural', 'Integer') else repr(float(v))


REL_BY_TARGET = {r['columns'][-1]: r for r in pmx['relations'] if r['columns'][-1].endswith('Px')}
TURBINE_REL = next(r for r in pmx['relations'] if r['name'] == 'TurbineType')


def patch_parameter(b, comp):
    name = name_of(b)
    pn = pmx['parameters'].get(f'{name}Px')
    y = yml['parameters'].get(name)
    if y and y.get('description') and 'TODO' in (get(b, 'description') or ''):
        b = setl(b, 'description', f'description {q(y["description"])}')
    if name in DESC and 'TODO' in (get(b, 'description') or ''):
        b = setl(b, 'description', f'description {q(DESC[name])}')
    if pn:
        t = (get(b, 'type') or '').strip('"')
        if t == 'VolumeFlowRate':
            b = setl(b, 'unit', 'unit "L/min"')
        d = conv(pn, t)
        if d is not None:
            b = setl(b, 'default', f'default {d}  // runtime: PMX TargetParameters.{name}Px ConstValue={pn["const"]} {pn["si_unit"] or ""}'.rstrip())
        elif f'{name}Px' in TURBINE_REL['columns']:
            i = TURBINE_REL['columns'].index(f'{name}Px')
            vals = sorted({float(r[i]) for r in TURBINE_REL['rows'] if re.fullmatch(r'[\d.]+', r[i])})
            b = setl(b, 'default', f'default 0.0  // no single default: PMX relation TurbineType sets it per turbine type ({vals[0]:g}..{vals[-1]:g} bar); 0.0 is a placeholder')
        elif f'{name}Px' in REL_BY_TARGET:
            r = REL_BY_TARGET[f'{name}Px']
            b = setl(b, 'default', f"default {get(b, 'default').split()[0]}  // no single default: PMX relation '{r['name']}' sets it from {', '.join(r['columns'][:-1])}")
        elif pn['const'] and pn['const'].startswith('='):
            b = setl(b, 'default', f"default {get(b, 'default').split()[0]}  // no single default: PMX ConstValue is a formula over HelperParameters.GearRatioValue (per turbine type)")
        b = setl(b, 'access', 'access "RestrictedWrite"  // PMX Writable=true; role restriction undecided (no role source anywhere) - kept conservative')
        b = setl(b, 'persistent', 'persistent #true  // runtime: parameter-server parameter (parameters.ini in the unit-test suites)')
        b = setl(b, 'activation', f'activation "PMX UpdateCondition={pn["update"]}"', before='trace')
        t_ = tests_for(name)
        b = add_trace(b, f'pmx="BrakeVariant1.pmx#TargetParameters.{name}Px"' + (f' test="{t_}"' if t_ else ''))
    return b


# ------------------------------------------------------------------ alarms
def per(v):
    m = re.match(r'(\d+)\s*(second|minute|hour|day|year)s?$', str(v or ''))
    if not m:
        return None
    n, u = int(m.group(1)), m.group(2)
    if u == 'year':
        return None
    return f'{n} {u}{"" if n == 1 else "s"}'


def patch_alarm(b):
    name = name_of(b)
    y = yml['alarms'].get(name, {})
    pt, lt = get(b, 'paneltext'), get(b, 'logtext')
    b = setl(b, 'paneltext', f'paneltext {lt}')  # baseline mapped GlobalText/ClassicText the wrong way round
    b = setl(b, 'logtext', f'logtext {pt}')
    for key, ykey in (('paneltext', 'paneltext'), ('logtext', 'logtext')):
        if y.get(ykey):
            b = setl(b, key, f'{key} {q(y[ykey])}')
    if y.get('shutdown-type'):
        b = setl(b, 'shutdown-type', f'shutdown-type {q(y["shutdown-type"])}')
    if name == 'BrakeSignalFault' and y.get('uuid'):
        old = get(b, 'uuid')
        b = setl(b, 'uuid', f'uuid {q(y["uuid"])}  // runtime BrakeVariant1 definition (is-a Turbine.BrakeSignalFault, shared uuid {old.strip(chr(34))})')
    if 'max-auto-period' in y and per(y['max-auto-period']) is None:
        b = insert_before(b, 'iec-category', f'// max-auto-count/-period omitted: runtime value "{y["max-auto-period"]}" is not a Period')
    else:
        for key in ('max-auto-count', 'max-auto-period', 'stabilize-period'):
            if key in y and get(b, key) is None:
                val = y[key] if key == 'max-auto-count' else per(y[key])
                if val is not None:
                    b = insert_before(b, 'iec-category', f'{key} {val if key == "max-auto-count" else q(val)}')
    if y.get('parameters'):
        ps = [p for p in y['parameters'] if p != 'SignalFaultDelay']
        if ps:
            b = setl(b, 'parameters', 'parameters ' + ' '.join(q(p) for p in ps), before='initial-type')
    if name in ALARM_FEATURE:
        b = add_header_prop(b, f'feature={q(ALARM_FEATURE[name])}')
    ev = ('runtime: attached supervision object (BrakeVariant1.cpp) + BrakeVariant1/%sSx.yml' % name)
    if name.endswith('SignalFault'):
        ev = 'runtime: raised by StatusSignalSupervision of the status inputs (attach with tag::Px_SignalFaultDelay / Sx_BrakeSignalFault) + BrakeVariant1/%sSx.yml' % name
    b = re.sub(r'datamodel="([^"]*)" evidence="[^"]*"', rf'datamodel="\1" evidence={q(ev)}', b)
    t_ = tests_for(name)
    return add_trace(b, f'yml="BrakeVariant1/{name}Sx.yml"' + (f' test="{t_}"' if t_ else ''))


# ------------------------------------------------------------------ signals
def patch_signal(b, comp):
    name = name_of(b)
    p = ports.get((comp, name))
    if 'TODO' in (get(b, 'description') or '') and name in DESC:
        b = setl(b, 'description', f'description {q(DESC[name])}')
    b = setl(b, 'sampleRateHz', CYCLE)
    if p and p['cls'] and 'AndStatus' in p['cls']:
        b = setl(b, 'quality', 'quality "good" "invalid"  // runtime: ' + p['cls'] + ' carries a status')
    elif p:
        b = setl(b, 'quality', 'quality "good" "invalid"  // TODO: plain ' + (p['cls'] or 'dao') + ' port; no status in the source, quality semantics unconfirmed')
    if name in SIG_FEATURE:
        b = add_header_prop(b, f'feature={q(SIG_FEATURE[name])}')
    t_ = tests_for(name)
    if p:
        b = add_trace(b, f'source="{short_loc(p)}"' + (f' test="{t_}"' if t_ else ''))
    return b


def new_signal(i, name, typ, unit, desc, tagsym, tagval, gate, loc, feature, kind_note, pfx='BRV1'):
    h = f'signal {q(name)} id="SIG-{pfx}-{i:04d}" since="1.0.0"' + (f' feature={q(feature)}' if feature else '') + ' {'
    L = [h, f'    description {q(desc)}', f'    internalName {q(tagval)}']
    if gate:
        L.append(f'    gate {q(gate)}')
    L += [f'    type {q(typ)}', f'    unit {q(unit)}', '    timestamp #false',
          '    quality "good" "invalid"  // TODO: no status on this port in the source; quality semantics unconfirmed',
          f'    {CYCLE}', '    timeoutMs 0  // TODO: no timeout source',
          f'    trace requirement="REQ-BRK-TBD" source="{loc}" evidence={q(kind_note)}']
    t_ = tests_for(name)
    if t_:
        L[-1] += f' test="{t_}"'
    L.append('}')
    return '\n'.join(L) + '\n'


# ------------------------------------------------------------------ commands (kept commented: SEC001 needs Security.kdl roles that no source provides)
CMD_TEXT = {
    'BrakeApplyBrake': ('BrakeCtrl is in its Manual state (Operation Manager ManCmd, service mode with MainTurbineCmd != Production, or auto-service) and BrakeApplyAllowed is true (IsManualApplyRequested)',
                        'Latches a manual apply request: BrakeCtrlManual enters Apply, BrakeOperationRequest = ManualApply, valves set through SetBrakeValves'),
    'BrakeReleaseBrake': ('BrakeCtrl is in its Manual state, BrakeAccumulatorPress > Px_BrakeReleasePressureMinLimit, manual brake switch not applied and BrakeReleaseAllowed (IsManualReleaseRequested)',
                          'Latches a manual release request: BrakeCtrlManual enters Release, BrakeOperationRequest = ManualRelease'),
}
VALVE_TEXT = ('BrakeCtrl is in its Manual state; the command starts manual valve control (BrakeCtrlManualValveCtrl)',
              'Latches the new target of this valve, the other valves keep their current feedback; hydraulic flow/pressure requests are updated (supply valve opened: HydrFlowMin = Px_BrakeAccumulatorFlowRequest, HydrPressMin = Px_BrakeAccumulatorPressureMaxLimit; otherwise the HydrStation DontCare values)')
TEST_TEXT = ('Issued by the Brake Test Function (TurbineTestFunctions) while the brake is in Manual valve control; BrakeTestInProgress is set by the test function',
             'Latches the valve pattern of the test step (supply/apply1/apply2/drain) and the matching hydraulic requests')
EXT_TEXT = ('External manual command (On/Off) while BrakeCtrl is Manual (externalcommand::ExternalCommand scanned with Hx_BrakeCtrlManual)',
            'On = open/apply handler, Off = close/release handler of the same manual command; state fed back to the command interface')


def write_commands():
    f = MAIN / 'Commands.kdl'
    t = f.read_text()
    cmds = {p['tag_symbol'].replace('tag::Cx_', ''): p for p in EV['ports'] if p['kind'] == 'command'}
    ext = {p['group']: p for p in EV['ports'] if p['kind'] == 'external-command'}

    def fix(m):
        blk, name = m.group(0), m.group(1)
        src = re.search(r'internalSource "([^"]+)"', blk).group(1)
        if name == 'ManCommand':
            g = src.split('/')[-2]
            p, (pre, resp) = ext[g], EXT_TEXT
            ev = f'runtime: externalcommand::ExternalCommand {p["member"]}, On handler {p["on"]}'
            blk = blk.replace('internalName "ManCommand"', f'internalName "ManCommand"  // external command group {g}')
        else:
            p = cmds[name]
            pre, resp = CMD_TEXT.get(name) or (TEST_TEXT if re.search(r'Test|Rebuild', name) else VALVE_TEXT)
            ev = f'runtime: command::cmds Cix_BrakeManualCtrl.attach(tag::Cx_{name}) -> CBrakeVariant1::{p["member"]}'
        blk = blk.replace('//     description "TODO"', f'//     description {q(("External manual command " + g) if name == "ManCommand" else "Manual brake command " + name + " (handler CBrakeVariant1::" + p["member"] + ")")}')
        blk = blk.replace('//     preconditions "TODO"', f'//     preconditions {q(pre)}').replace('//     response "TODO"', f'//     response {q(resp)}')
        return blk.replace('requirement="REQ-BRK-TBD"', f'requirement="REQ-BRK-TBD" source="{short_loc(p)}" evidence={q(ev)}')
    t = re.sub(r'^// command "(\w+)" id=.*?\n// \}\n', fix, t, flags=re.S | re.M)
    head = ('// COMMANDS OF CBrakeVariant1 - intentionally still commented out.\n'
            '// RUNTIME EVIDENCE: CBrakeVariant1 DOES attach commands: 18 via command::cmds Cix_BrakeManualCtrl (apply/release, 8 valve open/close,\n'
            '// 8 test-function commands) and 5 externalcommand::ExternalCommand objects (BrakeVariant1.cpp constructor). These are exactly the 23\n'
            '// candidates below (the baseline claim "no production command attach calls" was wrong - the attach.jsonl extraction did not capture them).\n'
            '// Ownership is therefore confirmed: Turbine::BrakeVariant1::CBrakeVariant1. Preconditions/response are derived from the handlers.\n'
            '// Only blocker for enabling them: a valid `command` needs a Security.kdl `authorize` entry (SEC001) and NO source defines roles for\n'
            '// the brake commands. Decide the roles, uncomment, add Security.kdl.\n\n')
    t = re.sub(r'\A(?://[^\n]*\n)+\n', head, t)
    f.write_text(t)


# ------------------------------------------------------------------ main
def main():
    ifile = MAIN / 'Interface.kdl'
    if MARK in ifile.read_text():
        sys.exit('already extended: run analysis/build_icd.py first to regenerate the stage-1 baseline')

    # ---- datatypes ----------------------------------------------------------------
    dt = (NODE / 'Datatypes.kdl')
    dt.write_text(
        '// Datatypes owned by Turbine::BrakeVariant1. Enumerators and their numbering are taken from the runtime public.h\n'
        '// (Source/BrakeVariant1/public.h); the legacy C++ names are kept in the comments.\n\n'
        + '// Turbine::BrakeVariant1::EBrakeState. NOTE: docs/signals.md also lists "Undefined"; the runtime enum has only these three values (code wins).\n'
        'enum "BrakeState" since="1.0.0" {\n    value "InTransition" 0\n    value "Applied" 1\n    value "Released" 2\n}\n'
        + '\n' + '// Turbine::BrakeVariant1::EBrakeApplyNotAllowedReason\nenum "BrakeApplyNotAllowedReason" since="1.0.0" {\n'
        + ''.join(f'    value {q(n)} {i}\n' for i, n in enumerate(['None', 'SafetyRotorSpeedTooHigh', 'ModeSelectorPositionWrong', 'PitchAngleTooLow', 'SignalFaultAwaitingShutdown', 'AwaitingIdlePitchAngle', 'BlockedBySafety', 'TemperatureTooHigh', 'RotorSpeedTooHigh']))
        + '}\n\n// Turbine::BrakeVariant1::EBrakeReleaseNotAllowedReason\nenum "BrakeReleaseNotAllowedReason" since="1.0.0" {\n'
        + ''.join(f'    value {q(n)} {i}\n' for i, n in enumerate(['None', 'RotorLockInTransit', 'BlockedBySafety']))
        + '}\n\n// Turbine::BrakeVariant1::EBrakeRequest\nenum "BrakeRequest" since="1.0.0" {\n'
        + ''.join(f'    value {q(n)} {i}\n' for i, n in enumerate(['Release', 'Apply', 'Drain', 'ManualRelease', 'ManualApply', 'ManualValveCtrl']))
        + '}\n\n// Foreign types used by the new ports (opaque: the owning subsystems define the numbering).\n'
        'datatype "AcousticSignallingRequest" cpp="EAcousticSignallingRequest" kind="opaque-enum"  // enumerators seen: eDeactivateSignalReq, eCautionSignalReq; docs: Deactivate, Caution, Startup\n'
        'datatype "OprState"                  cpp="SubOprCtrl::COprState"       kind="opaque-enum"  // Operation Manager return state; Initialised/Manual/Auto/Stopped seen\n')
    rootdt = T / 'Datatypes.kdl'
    s = rootdt.read_text()
    s = s.replace('datatype "VolumeFlowRate"  cpp="halo::si::volume_flow_rate" kind="quantity" base="Real" unit="m3/s"',
                  'datatype "VolumeFlowRate"  cpp="halo::si::volume_flow_rate" kind="quantity" base="Real" unit="L/min"  // runtime: PMX SIUnit "liter per minute (L/min)"')
    if 'datatype "OprCmd"' not in s:  # external input types are resolved from the root scope
        s = s.rstrip('\n') + '\ndatatype "OprCmd" cpp="SubOprCtrl::COprCmd" kind="opaque-enum"  // Operation Manager command; InitCmd/AutoCmd/ManCmd/StopCmd seen\n'
    if 'value "L/min"' not in s:
        s = s.replace('    value "m3/s" 8\n', '    value "m3/s" 8\n    value "L/min" 9\n')
    if (MAIN / 'Behavior.kdl').exists():
        # EXPERIMENT (behaviour): guards need enumerators of the foreign types. Names from phBrakeVariant1/docs/signals.md and the
        # constants used in BrakeVariant1.cpp; the NUMBERING IS AN ASSUMPTION (order of the docs), the owning subsystems must confirm it.
        s = s.replace('datatype "MainStateType"     cpp="OperationManager::EMainStateType"   kind="opaque-enum"\n',
                      '// ASSUMED numbering (docs/signals.md order); owner: OperationManager\nenum "MainStateType" since="1.0.0" {\n'
                      + ''.join(f'    value "{n}" {i}\n' for i, n in enumerate(['PendingInit', 'Emergency', 'PendingStop', 'Stopped', 'PendingIdle', 'Idle', 'PendingProduction', 'Production']))
                      + '}\n')
        s = s.replace('datatype "OprCmd" cpp="SubOprCtrl::COprCmd" kind="opaque-enum"  // Operation Manager command; InitCmd/AutoCmd/ManCmd/StopCmd seen\n',
                      '// SubOprCtrl::COprCmd is a CLASS (IsServiceMode(), IsManInTurbine() ...); only its command constants are modelled. ASSUMED numbering.\n'
                      'enum "OprCmd" since="1.0.0" {\n    value "InitCmd" 0\n    value "AutoCmd" 1\n    value "ManCmd" 2\n    value "StopCmd" 3\n}\n')
    rootdt.write_text(s)

    # ---- signals + groups ---------------------------------------------------------------
    for comp, d, pfx in (('CBrakeVariant1', MAIN, 'BRV1'), ('CBrakeApplyAllowedRotorSpeed', SUB, 'BRS')):
        f = d / 'Signals.kdl'
        pre, bl = blocks(f.read_text())
        bl = [patch_signal(b, comp) for b in bl]
        if comp == 'CBrakeVariant1':
            n = len(bl) + 1
            for name, typ, unit, gate, desc in GATES:
                p = gate_port(name)
                tagval = p['tag'] or f'Turbine/BrakeVariant1/{name}'
                note = ('runtime: gate::COutput attached with AttachGate (not visible in attach.jsonl); tag literal ' +
                        ('from public.h' if p['tag'] else 'follows the data-model naming Turbine/BrakeVariant1/<Name> (generated mpublic.h not in repo)'))
                bl.append(new_signal(n, name, typ, unit, desc, p['tag_symbol'], tagval, gate, short_loc(p), SIG_FEATURE.get(name), note))
                n += 1
            for name, typ, desc in OPR:
                p = next(x for x in EV['ports'] if x['kind'] == 'oprstate' and x['member'] == f'm_{name}')
                bl.append(new_signal(n, name, typ, 'none', desc, p['tag_symbol'], p['tag'] or name, None, short_loc(p), None,
                                     'runtime: SubOprCtrl::COprState attached for the Operation Manager (not visible as a signal in attach.jsonl)'))
                n += 1
        pre = pre.replace('// `// TODO` marks values without a source.', '// `// TODO` marks values without a source. Extended with runtime evidence by analysis/extend_icd.py.')
        f.write_text(join(pre, bl))

    # ---- parameters ---------------------------------------------------------------------
    for comp, d in (('CBrakeVariant1', MAIN), ('CBrakeApplyAllowedRotorSpeed', SUB)):
        f = d / 'Parameters.kdl'
        pre, bl = blocks(f.read_text())
        pre = ('// Parameters of this component (dao::parameter attach calls). Defaults, units and update conditions come from the runtime PMX\n'
               '// (Models/SubSys/BrakeVariant1/BrakeVariant1.pmx); where the PMX derives the value from a relation the default is a flagged placeholder.\n\n')
        f.write_text(join(pre, [patch_parameter(b, comp) for b in bl]))

    # ---- alarms -------------------------------------------------------------------------
    f = MAIN / 'Alarms.kdl'
    pre, bl = blocks(f.read_text())
    pre = ('// Alarms = supervisions. Source: combined_datamodel.json $.Supervisions completed/corrected by the runtime data-model\n'
           '// definitions BrakeVariant1/*Sx.yml (final source of truth). `when` conditions are not modelled (no Behavior.kdl).\n\n')
    f.write_text(join(pre, [patch_alarm(b) for b in bl]))

    # ---- interfaces -----------------------------------------------------------------------
    t = ifile.read_text()
    new_provided = [f'        signal {q(n)}' for n, *_ in GATES] + [f'        signal {q(n)}' for n, *_ in OPR]
    t = t.replace('        parameter "BrakeReleasePressureMinLimit"', '\n'.join(new_provided) + '\n        parameter "BrakeReleasePressureMinLimit"', 1)
    t = re.sub(r'(\n    required \{\n)(.*?)(\n    \}\n\})', lambda m: m.group(1) + rebuild_required(m.group(2)).rstrip('\n')
               + '\n        signal "Turbine::OperationManager::BrakeVariant1OperationCommand" external=#true type="OprCmd"  // runtime: SubOprCtrl::COprCmd m_OprCmd.Attach(component, SubSystemName); Init/Auto/Man/Stop commands. Tag scoped by SubSystemName - type and literal tag not in the repo (inferred)'
               + m.group(3), t, flags=re.S)
    t = t.replace('requires interface="IBrakeApplyAllowedRotorSpeed" version="1.0"  // composition: CBrakeVariant1 attaches app::component<IBrakeApplyAllowedRotorSpeed> (attach.jsonl)',
                  'requires interface="IBrakeApplyAllowedRotorSpeed" version="1.0"  // composition (runtime): attach<CBrakeApplyAllowedRotorSpeed> only if Px_BrakeApplyRotorSpeedLimitationEnabled; consumed through the C++ call RotorSpeedTooHigh(), not through a signal')
    t = f'{MARK}\n' + t
    ifile.write_text(t)
    sf = SUB / 'Interface.kdl'
    st = rebuild_required(sf.read_text())
    sf.write_text(f'{MARK}\n' + st)

    write_commands()

    # ---- architecture / variants ---------------------------------------------------------------
    a = NODE / 'Architecture.kdl'
    s = a.read_text()
    s = s.replace('cycleMs 100  // TODO: cycle time is not recorded in attach.jsonl (placeholder)',
                  'cycleMs 100  // runtime: Brake_Seq / DataModel [Rate]=100 ms; unit-test harness runs the deployment at 100 ms (DFIG: Brake_50_seq 50 ms)', 1)
    s = s.replace('cycleMs 100  // TODO: cycle time is not recorded in attach.jsonl (placeholder)',
                  'cycleMs 100  // runtime: app::Subcomponent, scanned by CBrakeVariant1 (rate = GetComponentBase()->getrate())', 1)
    beh = MAIN / 'Behavior.kdl'  # hand-written (experiment): the generator must not drop it when it rewrites Architecture.kdl
    if beh.exists():
        s = s.replace('        implements "IBrakeVariant1"\n', '        implements "IBrakeVariant1"\n        behavior "BrakeActualState"  // the one machine the language allows per component; see Behavior.kdl\n', 1)
        s = s.replace('    include "CBrakeVariant1/Alarms.kdl"\n', '    include "CBrakeVariant1/Alarms.kdl"\n    include "CBrakeVariant1/Behavior.kdl"\n', 1)
    a.write_text(s)
    (T / 'Variants.kdl').write_text(
        '// Variant point of the brake. Source: runtime PMX HelperParameters.BrakeType (relation BrakeVariant1Installed: only "Variant 1" installs\n'
        '// BrakeVariant1; Variant 0/2/3 map to NotInstalled) and the conditional attach logic of CBrakeVariant1 (AttachOptional).\n'
        '// Features are runtime configuration switches (Px_ flags set by PMX relations from SafetyHardware / SafetyApplicationVariant / installed options).\n'
        'variant-point "Brake" {\n'
        + ''.join(f'    feature {q(k)}  // {v}\n' for k, v in FEATURES.items())
        + '    variant "Variant1" status="active" node="BrakeVariant1" {\n        has ' + ' '.join(q(k) for k in FEATURES) + '\n    }\n}\n')
    r = T / 'Architecture.kdl'
    s = r.read_text()
    if 'Variants.kdl' not in s:
        r.write_text(s.replace('    include "Datatypes.kdl"\n', '    include "Datatypes.kdl"\n    include "Variants.kdl"\n', 1))

    # ---- versioning note ------------------------------------------------------------------------------
    v = NODE / 'Versioning.kdl'
    s = v.read_text()
    s = s.replace('note "Initial draft baseline reconstructed from attach.jsonl; contract fields marked TODO are unverified"',
                  'note "Draft baseline reconstructed from attach.jsonl and re-baselined after validation against the runtime implementation (see Brake-ICD-Delta.md); still unreleased, no consumer pins it. The attach.jsonl-only contract is archived in releases/archive/"')
    v.write_text(s)
    print('extended')


if __name__ == '__main__':
    main()
