#!/usr/bin/env python3
"""Generate the draft Brake ICD model (KDL) from the extracted attach.jsonl slice.

Inputs : analysis/data/brake_scope.json, analysis/data/peers.json  (from extract_attach.py)
         combined_datamodel.json (optional enrichment: descriptions, units, alarm metadata)
Outputs: Turbine/Architecture.kdl and Turbine/Brake/** (KDL files), analysis/data/model_stats.json

Every value that cannot be derived from the inputs is emitted as a clearly marked placeholder
(`// TODO ...`).  Nothing is invented silently.

Usage: python3 build_icd.py [--datamodel PATH]
"""
import os
import sys

if os.environ.get('ICD_REBUILD_DRAFT') != '1':
    sys.exit(f'{__file__}: bootstrap script of the first Brake draft. It writes the pre-BrakeSystem layout (Turbine/BrakeVariant1, '
             'Groups.kdl) and would overwrite the maintained model. Set ICD_REBUILD_DRAFT=1 to run it anyway.')

import argparse
import json
import re
from collections import OrderedDict, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent / 'data'
TODAY = '2026-11-16'

# ------------------------------------------------------------------ type mapping
ICD_TYPE = {
    'bool': 'Boolean', 'int': 'Integer', 'unsigned int': 'Natural', 'halo::string': 'String', 'float': 'Real',
    'halo::si::time': 'Duration', 'halo::si::pressure': 'Pressure', 'halo::si::speed': 'Speed',
    'halo::si::angular_velocity': 'AngularVelocity', 'halo::si::plane_angle': 'PlaneAngle',
    'halo::si::volume_flow_rate': 'VolumeFlowRate',
    'Turbine::Brake::EBrakeCtrlStates': 'BrakeCtrlStates',
    'Turbine::Brake::EWGEmcBrakeCtrlStates': 'WGEmcBrakeCtrlStates',
    'Turbine::Brake::EBrakeMonStates': 'BrakeMonStates',
    'Turbine::Brake::EBrakeActivationTestStates': 'BrakeActivationTestStates',
    'Turbine::BrakeVariant1::EBrakeState': 'BrakeState',
    'Turbine::BrakeVariant1::EBrakeApplyNotAllowedReason': 'BrakeApplyNotAllowedReason',
    'Turbine::BrakeVariant1::EBrakeReleaseNotAllowedReason': 'BrakeReleaseNotAllowedReason',
    'Turbine::BrakeVariant1::EBrakeRequest': 'BrakeRequest',
    'Turbine::EProdCtrlMainState': 'ProdCtrlMainState',
    'OperationManager::EMainCommandType': 'MainCommandType',
    'OperationManager::EMainStateType': 'MainStateType',
}
UNIT = {'Duration': 's', 'Pressure': 'bar', 'Speed': 'm/s', 'AngularVelocity': 'rpm', 'PlaneAngle': 'rad',
        'VolumeFlowRate': 'm3/s'}
PLACEHOLDER_DEFAULT = {'Boolean': '#false', 'Integer': '0', 'Natural': '0', 'String': '""', 'Real': '0.0',
                       'Duration': '0.0', 'Pressure': '0.0', 'Speed': '0.0', 'AngularVelocity': '0.0',
                       'PlaneAngle': '0.0', 'VolumeFlowRate': '0.0'}
SHUTDOWN = {'PauseSlow': 'pause-slow', 'StopSlow': 'stop-slow', 'Run': 'none', 'Emergency': 'emergency-stop'}
ACK = {'Auto': 'auto', 'Remote': 'remote', 'Manual': 'manual'}


def kstr(s) -> str:
    s = re.sub(r'\s+', ' ', str(s)).strip()
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def kbool(b) -> str:
    return '#true' if b else '#false'


def period(seconds) -> str:
    s = int(seconds)
    if s and s % 3600 == 0:
        n, u = s // 3600, 'hour'
    elif s and s % 60 == 0:
        n, u = s // 60, 'minute'
    else:
        n, u = s, 'second'
    return f'{n} {u}{"" if n == 1 else "s"}'


# ------------------------------------------------------------------ inputs
ap = argparse.ArgumentParser()
ap.add_argument('--datamodel', default='/mnt/c/Users/mrbel/Downloads/combined_datamodel.json')
args = ap.parse_args()

scope = json.loads((DATA / 'brake_scope.json').read_text())
peers = json.loads((DATA / 'peers.json').read_text())
peer_of = {(p['comp'], p['dir'], p['tag']): p for p in peers}

dm_sig, dm_sv, dm_cmd = {}, [], []
if Path(args.datamodel).exists():
    dm = json.loads(Path(args.datamodel).read_text())
    for s in dm['Signals']:
        for n in s.get('InternalNames', []):
            dm_sig.setdefault(n.strip('/'), s)
    dm_cmd = [c for c in dm['Commands'] if 'rake' in c.get('InternalCommandInterface', '')]
    dm_sv = [s for s in dm['Supervisions']
             if any(n.startswith(('/Turbine/Brake/', '/Turbine/BrakeVariant1/')) for n in s.get('InternalNames', []))]


def rows(comp_key, kind):
    return [r for r in scope[comp_key] if r['kind'] == kind and r['tag']]


def uniq(rs):
    seen, out = set(), []
    for r in rs:
        t = r['tag'].strip('/')
        if t not in seen:
            seen.add(t)
            out.append(r)
    return out


def short(tag):
    return tag.strip('/').split('/')[-1]


def icd_type(t):
    if t not in ICD_TYPE:
        raise SystemExit(f'unmapped C++ type: {t}')
    return ICD_TYPE[t]


# ------------------------------------------------------------------ node specs
# One ICD node = the EXISTING attach.jsonl namespace Turbine::BrakeVariant1. It holds two components (several components
# per node are allowed by the adapted tooling); each component implements its own interface and owns its own element ids.
NODE = dict(name='BrakeVariant1', dir='Turbine/BrakeVariant1', kind='variant',
            desc='Brake variant 1 (existing namespace Turbine::BrakeVariant1)')
C_MAIN, C_SUB = 'CBrakeVariant1', 'CBrakeApplyAllowedRotorSpeed'
COMPS = OrderedDict([
    (C_MAIN, dict(dir='Turbine/BrakeVariant1', comp=C_MAIN, pfx='BRV1', iface='IBrakeVariant1', iid='IF-BRV1',
                  legacy='Turbine::BrakeVariant1::CBrakeVariant1',
                  desc='Hydraulic brake variant 1: apply/drain valves, accumulator, leakage and valve supervision')),
    (C_SUB, dict(dir='Turbine/BrakeVariant1', comp=C_SUB, pfx='BRS', iface='IBrakeApplyAllowedRotorSpeed', iid='IF-BRS',
                 legacy='Turbine::BrakeVariant1::CBrakeApplyAllowedRotorSpeed',
                 desc='Rotor-speed limitation that gates "brake apply allowed" (sub-component attached by CBrakeVariant1)')),
])


NODE_REL = NODE['dir'][len('Turbine/'):]


def rp(comp):
    """Folder (relative to Turbine/) holding the files of a component: a subfolder of the node, not a namespace."""
    return f'{NODE_REL}/{comp}'


# Scope (user decision): CBrake is out of scope; only CBrakeVariant1 + CBrakeApplyAllowedRotorSpeed are modelled.
stats = defaultdict(list)
counters = defaultdict(int)


def eid(kind, pfx):
    counters[(kind, pfx)] += 1
    return f'{kind}-{pfx}-{counters[(kind, pfx)]:04d}'


def trace(r):
    org = f' component={kstr(r["origin"])}' if r.get('origin') else ''
    return f'trace requirement="REQ-BRK-TBD" attach={kstr(r["loc"])}{org}'


def dm_for(tag):
    return dm_sig.get(tag.strip('/'))


# ------------------------------------------------------------------ element builders
def signal_block(node, r, owner_label):
    tag = r['tag'].strip('/')
    t = icd_type(r['type'])
    s = dm_for(tag) or {}
    name = short(tag)
    out = [f'signal {kstr(name)} id="{eid("SIG", COMPS[node]["pfx"])}" since="1.0.0" {{']
    desc = s.get('Description') or s.get('ShortDescription')
    out.append(f'    description {kstr(desc)}' if desc else f'    description {kstr("TODO: description (no source)")}')
    out.append(f'    internalName {kstr(tag)}')
    aps = s.get('AP', [])
    if len(aps) == 1 and aps[0].get('Path'):
        out.append(f'    internalPath {kstr(aps[0]["Path"])}')
    if s.get('IECName'):
        out.append(f'    iecPath {kstr(s["IECName"])}')
    out.append(f'    type {kstr(t)}')
    out.append(f'    unit {kstr(UNIT.get(t, "none"))}')
    if len(aps) == 1 and 'HighEU' in aps[0] and 'LowEU' in aps[0]:
        out.append(f'    range min={float(aps[0]["LowEU"])} max={float(aps[0]["HighEU"])}')
    out.append('    timestamp #false')
    out.append('    quality "good" "invalid"  // TODO: confirm (status signal exists)' if s.get('StatusUUID')
               else '    quality "good" "invalid"  // TODO: no quality source')
    hz = s.get('SampleFrequency')
    out.append(f'    sampleRateHz {int(hz)}' if hz else '    sampleRateHz 0  // TODO: no sample rate source')
    out.append('    timeoutMs 0  // TODO: no timeout source')
    if 'IprProtected' in s:
        out.append(f'    ipProtected {kbool(s["IprProtected"])}')
    if 'RecordLocally' in s:
        out.append(f'    recordedLocally {kbool(s["RecordLocally"])}')
    out.append(f'    {trace(r)}')
    out.append('}')
    stats['signals'].append(dict(node=node, name=name, tag=tag, type=t, dm=bool(s), gate=r.get('gate', False)))
    return '\n'.join(out), name


def parameter_block(node, r):
    tag = r['tag'].strip('/')
    t = icd_type(r['type'])
    name = re.sub(r'Px$', '', short(tag))
    s = dm_for(tag) or {}
    out = [f'parameter {kstr(name)} id="{eid("PAR", COMPS[node]["pfx"])}" since="1.0.0" {{']
    out.append(f'    description {kstr(s.get("Description") or "TODO: description (no source)")}')
    # leaf name only: codegen prefixes '/<node path>/' (FireProtection convention); the full tag would be doubled
    out.append(f'    internalName {kstr(short(tag))}')
    out.append(f'    type {kstr(t)}')
    out.append(f'    unit {kstr(UNIT.get(t, "none"))}')
    out.append(f'    default {PLACEHOLDER_DEFAULT[t]}  // TODO: real default unknown (placeholder)')
    out.append('    access "RestrictedWrite"  // TODO: unknown')
    out.append('    persistent #true  // TODO: unknown')
    out.append(f'    {trace(r)}')
    out.append('}')
    stats['parameters'].append(dict(node=node, name=name, tag=tag, type=t, dm=bool(s)))
    return '\n'.join(out), name


def alarm_block(owner, s, attach_evidence):
    names = s['InternalNames']
    base = short(names[0])
    name = re.sub(r'Sx$', '', base)
    pfx = COMPS[owner]['pfx']
    ds = s.get('ShortDescription') or s.get('LongDescription') or ''
    sd = s.get('ShutdownType')
    out = [f'alarm {kstr(name)} id="{eid("ALM", pfx)}" since="1.0.0" {{']
    out.append(f'    vmp-global-id {s["Id"]}')
    if s.get('ClassicId') is not None:
        out.append(f'    vmp-classic-id {s["ClassicId"]}')
    out.append(f'    uuid {kstr(s["UUID"])}')
    out.append(f'    description {kstr(ds or "TODO: description")}')
    out.append(f'    initial-type {kstr(s["InitialType"].lower())}')
    out.append(f'    ack-type-required {kstr(ACK[s["AcknowledgementType"]])}')
    wt = s.get('WarningTimeoutSeconds')
    if wt is not None and wt > 0:
        out.append(f'    warning-timeout {kstr(period(wt))}')
    elif wt is not None:
        out.append(f'    // warning-timeout omitted: datamodel WarningTimeoutSeconds={wt} (disabled); Period cannot express it')
    if s.get('MaxAutoCount') is not None:
        out.append(f'    max-auto-count {s["MaxAutoCount"]}')
        out.append(f'    max-auto-period {kstr(period(s.get("MaxAutoPeriodSeconds", 3600)))}')
    if s.get('StabilizePeriodSeconds') is not None:
        out.append(f'    stabilize-period {kstr(period(s["StabilizePeriodSeconds"]))}')
    out.append(f'    iec-category {kstr(s["IECCategory"])}')
    if s.get('IECOptionalCategory'):
        out.append(f'    iec-optional-category {kstr(s["IECOptionalCategory"])}')
    if 'TriggerDataTrack' in s:
        out.append(f'    trigger-time-trace {kbool(s["TriggerDataTrack"])}')
    out.append(f'    paneltext {kstr(s.get("GlobalText") or ds[:60] or "TODO")}')
    out.append(f'    logtext {kstr(s.get("ClassicText") or s.get("GlobalText") or "TODO")}')
    out.append(f'    shutdown-type {kstr(SHUTDOWN[sd])}' if sd else
               '    shutdown-type "none"  // TODO: datamodel has no ShutdownType')
    out.append(f'    engineering-system {kstr(s.get("EngineeringSystem") or "TODO")}')
    ev = 'attach.jsonl Supervision attach' if attach_evidence else 'combined_datamodel.json only'
    out.append(f'    trace requirement="REQ-BRK-TBD" datamodel={kstr(",".join(names))} evidence={kstr(ev)}')
    out.append('}')
    stats['alarms'].append(dict(node=owner, name=name, names=names, uuid=s['UUID'], evidence=ev, shared=len(names) > 1,
                                shutdown=sd))
    return '\n'.join(out), name


# ------------------------------------------------------------------ gather per node
ctrl_out = uniq(rows('Turbine::Brake|CBrake', 'Output'))
cin = {c: uniq(rows(f'Turbine::BrakeVariant1|{c}', 'Input')) for c in COMPS}
cout = {c: uniq(rows(f'Turbine::BrakeVariant1|{c}', 'Output')) for c in COMPS}
owned = dict(cout)
params = {c: uniq(rows(f'Turbine::BrakeVariant1|{c}', 'Parameter')) for c in COMPS}
# tags also attached by the out-of-scope CBrake (information only)
stats['tags_also_attached_by_cbrake'] = sorted(
    {short(r['tag']) for r in cout[C_MAIN]} & {short(r['tag']) for r in ctrl_out})

attach_alarm_names = {r['tag'] for k in scope for r in scope[k] if r['kind'] == 'Supervision' and r['tag']}
alarms = {n: [] for n in COMPS}
stats['alarms_excluded_not_brakevariant1'] = []
for s in dm_sv:
    names = s['InternalNames']
    if any(n.startswith('/Turbine/BrakeVariant1/') for n in names):
        alarms[C_MAIN].append(s)  # all supervisions are attached by CBrakeVariant1
    else:  # only /Turbine/Brake/... (+ BrakeVariant2): no BrakeVariant1 evidence
        stats['alarms_excluded_not_brakevariant1'].append(names)
attach_only = sorted(attach_alarm_names - {n for s in dm_sv for n in s['InternalNames']})
stats['attach_alarms_without_datamodel'] = attach_only

# ------------------------------------------------------------------ external classification
def external_for(comp, r):
    """(external fqn, comment) for an input that no modelled node provides."""
    tag = r['tag'].strip('/')
    p = peer_of.get((comp, 'Input', tag)) \
        or {'opposite': {'prod': [], 'sim': [], 'stub': [], 'test': []}}
    prod = p['opposite']['prod']
    dms = dm_for(tag) or {}
    io = any(x.startswith('IO') for x in dms.get('Sources', []))
    if prod:
        subs = sorted({'::'.join(c.split('::')[:2]) if c.startswith('Turbine::') and len(c.split('::')) > 2
                       else c.split('::')[0] for c in prod})
        cm = f'// provider(s) in attach.jsonl: {", ".join(subs)}'
        res = 'production provider in attach.jsonl'
        fq = f'{subs[0]}::{short(tag)}'
    elif io:
        fq, cm, res = f'Turbine::IoLayer::{short(tag)}', '// IO-layer signal (datamodel Sources); no producer in attach.jsonl', 'IO layer (datamodel)'
    else:
        fq, cm, res = f'Turbine::Unresolved::{short(tag)}', '// UNRESOLVED: no provider in attach.jsonl or datamodel', 'unresolved'
    sim = [c for c in p['opposite']['sim'] + p['opposite']['stub'] + p['opposite']['test']]
    stats['externals'].append(dict(consumer=comp, tag=tag, resolution=res, fqn=fq, prod=prod, sim=sim,
                                   type=icd_type(r['type'])))
    return fq, cm


def required_block(comp_key, comp, inputs, internal):
    lines = []
    for r in inputs:
        tag = r['tag'].strip('/')
        t = icd_type(r['type'])
        if short(tag) in internal:
            lines.append(f'        signal "{internal[short(tag)]}"  // provided by a modelled interface')
            stats['internal_links'].append(dict(consumer=comp, tag=tag, provider=internal[short(tag)]))
            continue
        fq, cm = external_for(comp, r)
        lines.append(f'        signal {kstr(fq)} external=#true type={kstr(t)}  {cm}')
    return '\n'.join(lines)


# ------------------------------------------------------------------ write files
def w(rel, text):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.rstrip() + '\n')


def sig_blocks(comp):
    blocks, names = [], []
    for r in owned[comp]:
        b, n = signal_block(comp, r, comp)
        blocks.append(b)
        names.append(n)
    return blocks, names


def par_blocks(comp):
    blocks, names = [], []
    for r in params[comp]:
        b, n = parameter_block(comp, r)
        blocks.append(b)
        names.append(n)
    assert len(names) == len(set(names)), f'duplicate parameter names in {comp}'
    return blocks, names


def alarm_blocks(comp):
    blocks, names = [], []
    for s in alarms[comp]:
        ev = any(n in attach_alarm_names for n in s['InternalNames'])
        b, n = alarm_block(comp, s, ev)
        blocks.append(b)
        names.append(n)
    return blocks, names


# PROPOSAL (not in attach.jsonl): outputs grouped by function, from the signal names. Each group is provided as ONE item; the
# member signals keep their own contract attributes but are no longer provided individually (strict grouping).
GROUPS = {
    C_MAIN: [
        ('BrakeStatus', 'brake state, expected state, feedback and operation request',
         ['BrakeState', 'BrakeExpectedState', 'BrakeFeedbackApplied', 'BrakeFeedbackReleased', 'BrakeOperationRequest']),
        ('BrakePermissions', 'permission to apply / release the brake and the reasons when not allowed',
         ['BrakeApplyAllowed', 'BrakeReleaseAllowed', 'BrakeApplyNotAllowedReason', 'BrakeReleaseNotAllowedReason']),
        ('BrakeValves', 'state of the apply, drain and supply valves',
         ['BrakeApplyValve1Open', 'BrakeApplyValve2Open', 'BrakeDrainValveOpen', 'BrakeSupplyValveOpen']),
        ('SafetySystemRequests', 'requests sent to the safety system (manual control, apply, manual valve opening)',
         ['SafetySystemBrakeManualControlRequest', 'SafetySystemBrakeApplyRequest', 'SafetySystemBrakeApplyValve1ManualOpenRequest',
          'SafetySystemBrakeApplyValve2ManualOpenRequest', 'SafetySystemBrakeDrainValveManualOpenRequest']),
        ('BrakeDiagnostics', 'activation counters and diagnostic flags',
         ['ActivationCounter', 'BrakeAccDrainingCounter', 'RunningNumberOfSupplyValveActivations',
          'RunningNumberOfBrakeAccDrainingActivations', 'AccDrainingActive', 'TurbineControlBrakeApplied',
          'BrakeAccumulatorPressTooHigh']),
    ],
    C_SUB: [
        ('RotorSpeedLimit', 'rotor-speed limitation result for the brake apply permission',
         ['RotorSpeedTooHigh', 'FilteredRotorSpeed', 'BrakeApplyRotorSpeedMax']),
    ],
}
HDR = {'Signals': ('// Signals provided by this component (owned by node Turbine::BrakeVariant1). Source: attach.jsonl\n'
                   '// (tag, C++ type, call site) enriched from combined_datamodel.json where the tag matches exactly.\n'
                   '// `// TODO` marks values without a source.\n\n'),
       'Parameters': ('// Parameters of this component (dao::parameter attach calls). attach.jsonl provides tag and type only;\n'
                      '// defaults, ranges, access and persistence are placeholders until the parameter owner supplies them.\n\n'),
       'Alarms': ('// Alarms = supervisions. Source: combined_datamodel.json $.Supervisions (InternalNames under /Turbine/BrakeVariant1);\n'
                  '// attach.jsonl only proves the supervision object exists (see trace evidence=). `when` conditions are\n'
                  '// not recoverable from attach.jsonl, so no Behavior.kdl supervision is generated.\n\n')}
files = {}
node_signals, node_params, node_alarms = {}, {}, {}
for kind, fn, store in (('Signals', sig_blocks, node_signals), ('Parameters', par_blocks, node_params),
                        ('Alarms', alarm_blocks, node_alarms)):
    for comp in COMPS:
        blocks, names = fn(comp)
        store[comp] = names
        if blocks:
            files[rp(comp) + f'/{kind}.kdl'] = HDR[kind] + '\n\n'.join(blocks)

node_groups = {}
for comp in COMPS:
    blocks, names, grouped = [], [], set()
    for gname, why, members in GROUPS.get(comp, []):
        assert set(members) <= set(node_signals[comp]), (gname, set(members) - set(node_signals[comp]))
        assert not (set(members) & grouped), gname
        grouped |= set(members)
        i = eid('GRP', COMPS[comp]['pfx'])
        blocks.append(
            f'signal-group {kstr(gname)} id="{i}" since="1.0.0" {{\n'
            f'    description {kstr("PROPOSAL (grouping inferred from signal names, not in attach.jsonl): " + why)}\n'
            f'    internalName {kstr("Turbine/BrakeVariant1/" + gname)}\n'
            f'    signals {" ".join(kstr(m) for m in members)}\n'
            f'    trace requirement="REQ-BRK-TBD" origin="proposal"\n}}')
        names.append(gname)
        stats['groups'].append(dict(comp=comp, id=i, name=gname, members=members))
    node_groups[comp] = names
    node_signals[comp] = [n for n in node_signals[comp] if n not in grouped]  # grouped signals are provided through the group
    if blocks:
        files[rp(comp) + '/Groups.kdl'] = (
            '// Signal groups: provided as ONE item (a C++ structure); the receiver fetches all members together.\n'
            '// The member signals are defined in Signals.kdl and keep their own contract attributes.\n\n' + '\n\n'.join(blocks))

# ---- interfaces


def provided_block(sigs, pars, alms, groups=()):
    lines = ['    provided {']
    lines += [f'        signal-group {kstr(n)}' for n in groups]
    lines += [f'        signal {kstr(n)}' for n in sigs]
    lines += [f'        parameter {kstr(n)}' for n in pars]
    lines += [f'        alarm {kstr(n)}' for n in alms]
    lines.append('    }')
    return '\n'.join(lines)


def iface_file(comp, notes, requires, required_body):
    n = COMPS[comp]
    L = [f'// {n["desc"]}', f'// Legacy C++ component: {n["legacy"]} (attach.jsonl)'] + [f'// {x}' for x in notes]
    L.append(f'interface {kstr(n["iface"])} id="{n["iid"]}" since="1.0.0" version="1.0.0" {{')
    L.append(f'    description {kstr(n["desc"])}')
    L += [f'    requires interface={kstr(i)} version="{v}"{c}' for i, v, c in requires]
    L.append('')
    L.append(provided_block(node_signals[comp], node_params[comp], node_alarms[comp], node_groups[comp]))
    if required_body.strip():
        L.append('    required {')
        L.append(required_body)
        L.append('    }')
    L.append('}')
    return '\n'.join(L)


files[rp(C_MAIN) + '/Interface.kdl'] = iface_file(
    C_MAIN,
    ['CBrake (Turbine::Brake) is out of scope; tags it also attaches are listed in analysis/data/model_stats.json.'],
    [(COMPS[C_SUB]['iface'], '1.0',
      f'  // composition: CBrakeVariant1 attaches app::component<{COMPS[C_SUB]["iface"]}> (attach.jsonl)')],
    required_block(f'Turbine::BrakeVariant1::{C_MAIN}', f'Turbine::BrakeVariant1::{C_MAIN}', cin[C_MAIN], {}))
files[rp(C_SUB) + '/Interface.kdl'] = iface_file(
    C_SUB, [], [],
    required_block(f'Turbine::BrakeVariant1::{C_SUB}', f'Turbine::BrakeVariant1::{C_SUB}', cin[C_SUB], {}))


# ---- command candidates (comment-only: no preconditions/response/roles exist in any source)
def cmd_file(node, cands, why):
    L = ['// COMMAND CANDIDATES - intentionally commented out.',
         '// attach.jsonl contains no production command attach calls for this component (only Sim sensor commands);',
         '// combined_datamodel.json $.Commands lists the command interfaces below. A valid `command` needs',
         '// preconditions, response, args and a Security.kdl `authorize` entry (SEC001), none of which have a source.',
         f'// {why}', '']
    for c in sorted(cands, key=lambda c: (c['InternalCommandInterface'], c['InternalCommandName'])):
        i = eid('CMD', COMPS[node]['pfx'])
        n = c['InternalCommandName']
        L += [f'// command {kstr(n)} id="{i}" since="1.0.0" {{',
              '//     description "TODO"',
              f'//     internalName {kstr(n)}',
              f'//     internalSource {kstr(c["InternalCommandInterface"])}',
              '//     preconditions "TODO"', '//     response "TODO"',
              f'//     trace requirement="REQ-BRK-TBD" datamodel="$.Commands[Id={c["Id"]}]"', '// }', '']
        stats['command_candidates'].append(dict(node=node, id=i, name=n, interface=c['InternalCommandInterface'],
                                                dm_id=c['Id']))
    return '\n'.join(L)


v1_cmds = [c for c in dm_cmd if 'BrakeVariant2' not in c['InternalCommandInterface']]
stats['command_excluded'] = [c['InternalCommandInterface'] for c in dm_cmd if 'BrakeVariant2' in c['InternalCommandInterface']]
if v1_cmds:
    files[rp(C_MAIN) + '/Commands.kdl'] = cmd_file(
        C_MAIN, v1_cmds,
        'Owner assumed Turbine::BrakeVariant1 (valve / accumulator-supply concepts) - UNCONFIRMED: only 2 of 24 interface paths '
        'contain "BrakeVariant1"; the others use the prefix "Brake/".')

# ---- architecture manifests
def arch():
    L = [f'node {kstr(NODE["name"])} kind="{NODE["kind"]}" version="1.0.0" {{', f'    description {kstr(NODE["desc"])}']
    for c, n in COMPS.items():
        L += [f'    component {kstr(n["comp"])} {{', f'        implements {kstr(n["iface"])}',
              f'        folder {kstr(c)}  // files of this component; the namespace stays {kstr("Turbine::BrakeVariant1::" + c)[1:-1]}',
              '        cycleMs 100  // TODO: cycle time is not recorded in attach.jsonl (placeholder)', '    }']
    L.append('    include "Datatypes.kdl"')
    for c in COMPS:
        for f in ('Interface', 'Signals', 'Groups', 'Parameters', 'Commands', 'Alarms'):
            if rp(c) + f'/{f}.kdl' in files:
                L.append(f'    include "{c}/{f}.kdl"')
    L.append('    include "Versioning.kdl"')
    L.append('}')
    return '\n'.join(L)


files[NODE_REL + '/Architecture.kdl'] = arch()
files[NODE_REL + '/Versioning.kdl'] = (
    '// Release history of the interfaces owned by this node.\n'
    'versioning scheme="MAJOR.MINOR" {\n' + ''.join(
        f'    interface {kstr(n["iface"])} {{\n'
        f'        release "1.0.0" date="{TODAY}" baseline=#true {{\n'
        '            note "Initial draft baseline reconstructed from attach.jsonl; contract fields marked TODO are unverified"\n'
        '        }\n    }\n' for n in COMPS.values()) + '}')

files['BrakeVariant1/Datatypes.kdl'] = '''// Datatypes owned by Turbine::BrakeVariant1 (opaque: enumerators are not recoverable from attach.jsonl; TODO).
datatype "BrakeState"                   cpp="Turbine::BrakeVariant1::EBrakeState"                   kind="opaque-enum"
datatype "BrakeApplyNotAllowedReason"   cpp="Turbine::BrakeVariant1::EBrakeApplyNotAllowedReason"   kind="opaque-enum"
datatype "BrakeReleaseNotAllowedReason" cpp="Turbine::BrakeVariant1::EBrakeReleaseNotAllowedReason" kind="opaque-enum"
datatype "BrakeRequest"                 cpp="Turbine::BrakeVariant1::EBrakeRequest"                 kind="opaque-enum"
'''

for rel, text in files.items():
    w('Turbine/' + rel, text)

# root manifest + datatypes extension (Integer + units + stop-slow)
w('Turbine/Architecture.kdl', '''// Root of the architecture hierarchy (Brake slice). The folder path below the model root is the namespace path.
node "Turbine" kind="system" version="1.0.0" {
    description "Wind turbine software architecture (ICD draft: Turbine::BrakeVariant1 slice reconstructed from attach.jsonl)"
    include "Datatypes.kdl"
    include "BrakeVariant1/Architecture.kdl"
}''')
dt = (ROOT / 'Turbine/Datatypes.kdl').read_text()
ROOT_BLOCK = """
// ---- Brake slice additions (turbine-wide: external input types are resolved from the root scope by codegen) ----
// Units for Speed/VolumeFlowRate are NOT in attach.jsonl or the datamodel; they follow the SI-coherent
// unit implied by the halo::si type (inferred). Pressure(bar) and AngularVelocity(rpm) match the datamodel.
datatype "Speed"           cpp="halo::si::speed"            kind="quantity" base="Real" unit="m/s"
datatype "AngularVelocity" cpp="halo::si::angular_velocity" kind="quantity" base="Real" unit="rpm"
datatype "VolumeFlowRate"  cpp="halo::si::volume_flow_rate" kind="quantity" base="Real" unit="m3/s"
// Types owned by other subsystems, referenced by Brake inputs. Enumerators are not recoverable from attach.jsonl
// (opaque); the owning subsystems should publish them.
datatype "ProdCtrlMainState" cpp="Turbine::EProdCtrlMainState"        kind="opaque-enum"
datatype "MainCommandType"   cpp="OperationManager::EMainCommandType" kind="opaque-enum"
datatype "MainStateType"     cpp="OperationManager::EMainStateType"   kind="opaque-enum"
"""
if 'Brake slice additions' not in dt:
    dt = dt.rstrip('\n') + '\n' + ROOT_BLOCK
if 'datatype "Integer"' not in dt:
    dt = dt.replace('datatype "Natural"', 'datatype "Integer" cpp="std::int32_t" kind="primitive"\ndatatype "Natural"', 1)
if 'value "rpm"' not in dt:
    dt = dt.replace('    value "percent" 5\n', '    value "percent" 5\n    value "rpm" 6\n    value "m/s" 7\n    value "m3/s" 8\n', 1)
if 'value "stop-slow"' not in dt:
    dt = dt.replace('    value "emergency-stop" 3\n', '    value "emergency-stop" 3\n    value "stop-slow" 4  // datamodel vocabulary StopSlow (not in the FireProtection ICD enum)\n', 1)
(ROOT / 'Turbine/Datatypes.kdl').write_text(dt)

stats_out = {k: v for k, v in stats.items()}
stats_out['counts'] = {n: dict(signals=len(node_signals[n]), parameters=len(node_params[n]), alarms=len(node_alarms[n]))
                       for n in COMPS}
(DATA / 'model_stats.json').write_text(json.dumps(stats_out, indent=1))
print(json.dumps(stats_out['counts']), 'externals:', len(stats['externals']), 'internal links:', len(stats['internal_links']))
print('attach alarms without datamodel entry:', attach_only)
