"""C++ code generation: component.h / component.cpp per component and Datatypes.h per node."""
from __future__ import annotations

import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from . import compat
from .expr import Scope, cpp_ident, literal
from .model import Component, Model, Node

TOOL_VERSION = '0.1'
HERE = Path(__file__).resolve().parent


def _one_line(text: str) -> str:
    return re.sub(r'\s+', ' ', text or '').strip()


def _cstr(text) -> str:
    return '"' + str(text if text is not None else '').replace('\\', '\\\\').replace('"', '\\"') + '"'


def _num(v) -> str:
    return repr(float(v)) if isinstance(v, float) else str(v)


def _env(model: Model) -> Environment:
    env = Environment(loader=FileSystemLoader(str(model.root / 'templates' / 'codegen')), trim_blocks=True,
                      lstrip_blocks=True, keep_trailing_newline=True, undefined=StrictUndefined)
    env.filters['cstr'] = _cstr
    env.filters['cppid'] = cpp_ident
    return env


def header_path(comp: Component) -> Path:
    return comp.node.dir / f'{comp.name}.h'


def source_path(comp: Component) -> Path:
    return comp.node.dir / f'{comp.name}.cpp'


def include_of(model: Model, path: Path) -> str:
    return str(path.relative_to(model.root))


def _port(model: Model, it) -> dict:
    el, a = it.element, it.element.attrs if it.element else {}
    if it.external:
        t = it.external['type']
        return {'name': it.name, 'cpp_type': model.type_cpp(model.top, t), 'tag': it.name, 'doc': 'external input',
                'deprecated': None, 'optional': it.optional, 'meta': None, 'element': None, 'type': t}
    t = a['type']
    tag = a['internalName']
    if it.kind == 'parameter':
        tag = '/' + '/'.join(el.node.path) + '/' + tag
    return {'name': it.name, 'cpp_type': model.type_cpp(el.node, t), 'tag': tag, 'type': t,
            'doc': _one_line(a.get('description')), 'optional': it.optional, 'element': el,
            'deprecated': (el.props['deprecated'], el.props.get('removal')) if el.deprecated else None,
            'inherited': it.inherited_from}


def _grouped_roles(comp: Component):
    sec = comp.node.security or {'authorize': []}
    return {a['command']: a for a in sec['authorize'] if 'command' in a}


def build_context(model: Model, comp: Component) -> dict:
    iface = model.interface_of(comp)
    items = model.effective_items(iface)
    scope = Scope.for_component(model, comp)
    node = comp.node
    ctx: dict = {'name': comp.name, 'path': list(comp.path), 'ns': comp.ns, 'iface': iface,
                 'cycle': comp.spec['cycleMs'], 'tool_version': TOOL_VERSION,
                 'contract_hash': compat.snapshot(model, iface)['hash'], 'cstr': _cstr}
    inputs = [_port(model, i) for i in items if i.direction == 'required' and i.kind == 'signal']
    outputs = [_port(model, i) for i in items if i.direction == 'provided' and i.kind == 'signal']
    params = [_port(model, i) for i in items if i.kind == 'parameter']
    for p in params:
        p['default'] = literal(model, p['element'].node, p['type'], p['element'].attrs['default'])
        p['range'] = p['element'].attrs.get('range')
    alarms = [i.element for i in items if i.kind == 'alarm' and i.direction == 'provided']
    roles = _grouped_roles(comp)
    commands = []
    for i in items:
        if i.kind == 'command' and i.direction == 'provided':
            el = i.element
            commands.append({'name': i.name, 'el': el, 'roles': roles[i.name]['roles'], 'audit': roles[i.name].get('audit', False),
                             'args': [{'name': a['name'], 'cpp_type': model.type_cpp(el.node, a['type'])} for a in el.args],
                             'doc': _one_line(el.attrs.get('description'))})
    ctx.update(inputs=inputs, outputs=outputs, params=params, alarms=alarms, commands=commands)
    ctx['sources_dir'] = include_of(model, node.dir)
    ctx['sources'] = sorted({'Architecture.kdl'} | {p.name for _, p, k in node.includes if k == 'defs'})
    # Datatype headers: every ancestor that defines enums
    ctx['datatype_includes'] = [f'{"/".join(n.path)}/Datatypes.h' for n in reversed(list(node.chain())) if n.enums]

    sm = node.statemachines.get(comp.spec.get('behavior')) if comp.spec.get('behavior') else None
    ctx['sm'] = sm
    ctx['sm_name'] = comp.spec.get('behavior')
    ctx['sm_states'] = list(sm['states']) if sm else []
    ctx['supervisions'] = []
    for aname, sup in node.supervisions.items():
        hold = sup.get('hold')
        hold_expr = None
        if isinstance(hold, str):
            hold_expr = f'm_{hold}.get()'
        elif hold is not None:
            hold_expr = _num(float(hold))
        ctx['supervisions'].append({'alarm': aname, 'when': scope.translate(sup['when']), 'hold': hold_expr,
                                    'raw': sup['when']})
    ctx['behavior_body'] = _behavior_body(model, comp, sm, scope, outputs) if sm else None
    ctx['outputs_body'] = _outputs_body(model, comp, sm, scope, outputs) if sm else None
    ctx['trigger_cmds'] = sorted({t['on'] for t in sm['transitions'] if t.get('on', 'step') != 'step'}) if sm else []
    return ctx


def _behavior_body(model, comp, sm, scope: Scope, outputs) -> list[str]:
    lines = []
    for state in sm['states']:
        lines.append(f'    case State::{cpp_ident(state)}:')
        first = True
        for t in sm['transitions']:
            if state not in [s.strip() for s in t['from'].split(',')]:
                continue
            conds = []
            on = t.get('on', 'step')
            if on != 'step':
                conds.append(f'm_cmdPending_{on}')
            if t.get('guard'):
                conds.append(f'({scope.translate(t["guard"])})')
            cond = ' && '.join(conds) if conds else 'true'
            lines.append(f'        {"if" if first else "else if"} ({cond}) {{ next = State::{cpp_ident(t["to"])}; }}')
            first = False
        lines.append('        break;')
    return lines


def _outputs_body(model, comp, sm, scope: Scope, outputs) -> dict:
    by_name = {o['name']: o for o in outputs}
    node = comp.node
    defaults = []
    for out, v in sm['defaults'].items():
        o = by_name[out]
        defaults.append(f'm_{out}.set({literal(model, o["element"].node, o["type"], v)});')
    per_state = {}
    for state, outs in sm['states'].items():
        lines = []
        for out, spec in outs.items():
            o = by_name[out]
            val = scope.translate(spec['expr']) if 'expr' in spec else literal(model, o['element'].node, o['type'], spec['value'])
            lines.append(f'm_{out}.set({val});')
        per_state[state] = lines
    return {'defaults': defaults, 'per_state': per_state}


def _meta(ctx: dict) -> dict:
    sig = []
    for p, direction in [(x, 'Input') for x in ctx['inputs']] + [(x, 'Output') for x in ctx['outputs']]:
        el = p['element']
        a = el.attrs if el else {}
        sig.append({'name': p['name'], 'tag': p['tag'], 'direction': direction, 'iec': a.get('iecPath', ''),
                    'unit': a.get('unit', ''), 'rate': a.get('sampleRateHz', 0), 'timeout': a.get('timeoutMs', 0),
                    'ip': 'true' if a.get('ipProtected') else 'false',
                    'rec': 'true' if a.get('recordedLocally') else 'false', 'since': el.props['since'] if el else '',
                    'deprecated': el.props.get('deprecated', '') if el else ''})
    ctx['signal_meta'] = sig
    return ctx


def render_component(model: Model, comp: Component) -> tuple[str, str]:
    env = _env(model)
    ctx = _meta(build_context(model, comp))
    ctx['header_include'] = include_of(model, header_path(comp))
    ctx['helpers'] = {'num': _num}
    return env.get_template('component.h.j2').render(**ctx), env.get_template('component.cpp.j2').render(**ctx)


def render_datatypes(model: Model, node: Node) -> str:
    env = _env(model)
    return env.get_template('datatypes.h.j2').render(node=node, path=list(node.path), tool_version=TOOL_VERSION,
                                                     enums=node.enums, source=include_of(model, node.dir / 'Datatypes.kdl'))


def generate(model: Model) -> dict[Path, str]:
    """Every generated file as {path: text}."""
    out: dict[Path, str] = {}
    for node in model.all_nodes():
        if node.enums:
            out[node.dir / 'Datatypes.h'] = render_datatypes(model, node)
    for comp in model.components():
        h, c = render_component(model, comp)
        out[header_path(comp)] = h
        out[source_path(comp)] = c
    return out
