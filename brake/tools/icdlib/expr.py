"""Guard / condition expressions used in Behavior.kdl: validation and translation to C++."""
from __future__ import annotations

import re

from .model import Component, Model, Node

TOKEN = re.compile(r'[A-Za-z_]\w*(?:::[A-Za-z_]\w*)*')
KEYWORDS = {'true', 'false'}
BUILTINS = {'stateTimeMs': 'm_stateTimeMs'}


CPP_KEYWORDS = {
    'alignas', 'and', 'auto', 'bool', 'break', 'case', 'catch', 'char', 'class', 'const', 'continue', 'default',
    'delete', 'do', 'double', 'else', 'enum', 'explicit', 'export', 'extern', 'false', 'float', 'for', 'friend',
    'goto', 'if', 'inline', 'int', 'long', 'mutable', 'namespace', 'new', 'not', 'nullptr', 'operator', 'or',
    'private', 'protected', 'public', 'register', 'return', 'short', 'signed', 'static', 'struct', 'switch',
    'template', 'this', 'throw', 'true', 'try', 'typedef', 'typename', 'union', 'unsigned', 'using', 'virtual',
    'void', 'volatile', 'while', 'xor'}


def cpp_ident(value: str) -> str:
    """Enumerator spelling: the model value if it is a plain C++ identifier, otherwise PascalCase
    (`forced-outage` -> `ForcedOutage`, `auto` -> `Auto`)."""
    if re.fullmatch(r'[A-Za-z_]\w*', value) and value not in CPP_KEYWORDS:
        return value
    return ''.join(p[:1].upper() + p[1:] for p in re.split(r'[^A-Za-z0-9]+', value) if p)


class ExprError(Exception):
    pass


class Scope:
    """Which names an expression may use, and how each is spelled in C++."""

    def __init__(self, model: Model, node: Node, symbols: dict | None, group_of: dict | None = None):
        self.model = model
        self.node = node
        self.symbols = symbols  # None = resolve against the model (abstract, non-generated behaviour)
        self.group_of = group_of or {}  # signal name -> signal-group port that carries it

    @classmethod
    def for_component(cls, model: Model, comp: Component) -> 'Scope':
        symbols, group_of = {}, {}
        iface = model.interface_of(comp)
        if iface:
            for it in model.effective_items(iface):
                if it.kind in ('signal', 'parameter', 'alarm'):
                    symbols[it.name] = it.kind
                elif it.kind == 'signal-group' and it.element:
                    for sig in model.group_members(it.element):  # members are readable/writable by name, through the group port
                        symbols[sig.name] = 'signal'
                        group_of[sig.name] = it.name
        return cls(model, comp.node, symbols, group_of)

    @classmethod
    def for_node(cls, model: Model, node: Node) -> 'Scope':
        sc = cls(model, node, None)
        # required EXTERNAL inputs of the node's interfaces are not elements: without this an abstract machine cannot read them
        sc.externals = {it.name: 'signal' for i in node.interfaces.values() for it in model.effective_items(i)
                        if it.external and it.direction == 'required'}
        return sc

    externals: dict = {}

    def kind_of(self, name: str) -> str | None:
        if self.symbols is not None:
            return self.symbols.get(name)
        hit = self.model.find_symbol(self.node, name)
        return hit.kind if hit else self.externals.get(name)

    def read(self, name: str) -> str:
        """C++ expression that reads a signal or parameter; a group member is read from the group the DAO carries."""
        return f'm_{self.group_of[name]}.get().{name}' if name in self.group_of else f'm_{name}.get()'

    def translate(self, expr: str) -> str:
        used: list[str] = []

        def sub(m: re.Match) -> str:
            tok = m.group(0)
            if tok in KEYWORDS:
                return tok
            if tok in BUILTINS:
                return BUILTINS[tok]
            if '::' in tok:
                parts = tok.split('::')
                found = self.model.find_enum(self.node, parts[0]) if len(parts) == 2 else None
                if not found or parts[1] not in found[1]['values']:
                    raise ExprError(f'unknown enum literal `{tok}`')
                return f'{found[0].ns}::{parts[0]}::{cpp_ident(parts[1])}'
            kind = self.kind_of(tok)
            if kind is None:
                raise ExprError(f'unknown name `{tok}` (not a signal, parameter or alarm in scope)')
            used.append(tok)
            return f'm_alarm_{tok}.active()' if kind == 'alarm' else self.read(tok)

        return TOKEN.sub(sub, expr)


def literal(model: Model, node: Node, type_name: str, v) -> str:
    """C++ literal for a model value of a datatype."""
    en = model.find_enum(node, type_name)
    if en:
        if v not in en[1]['values']:
            raise ExprError(f'`{v}` is not a value of enum {type_name}')
        return f'{en[0].ns}::{type_name}::{cpp_ident(v)}'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, int):
        return f'{v}u' if base_type(model, node, type_name) == 'Natural' else str(v)
    return '"' + str(v) + '"'


def base_type(model: Model, node: Node, type_name: str) -> str:
    dt = model.find_datatype(node, type_name)
    if dt:
        return dt[1].get('base', type_name)
    return type_name
