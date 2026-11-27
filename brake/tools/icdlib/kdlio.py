"""Thin helpers on top of ckdl: parse files, read nodes as plain Python values, write dicts as KDL."""
from __future__ import annotations

import re
from pathlib import Path

import ckdl


def parse_file(path: Path) -> list:
    return list(ckdl.parse(path.read_text(encoding='utf-8')))


def value(node):
    """Scalar for one argument, list for several, props-dict for property-only nodes, None otherwise."""
    if node.args and not node.properties:
        return node.args[0] if len(node.args) == 1 else list(node.args)
    if node.properties and not node.args:
        return dict(node.properties)
    return None


def children_dict(node) -> dict:
    """Children as {name: value}; a child with children becomes a nested dict."""
    out = {}
    for child in node.children or []:
        out[child.name] = children_dict(child) if child.children else value(child)
    return out


_IDENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_\-]*$')


def _scalar(v) -> str:
    if v is True:
        return '#true'
    if v is False:
        return '#false'
    if v is None:
        return '#null'
    if isinstance(v, (int, float)):
        return repr(v)
    return '"' + str(v).replace('\\', '\\\\').replace('"', '\\"') + '"'


def _key(k: str) -> str:
    return k if _IDENT.match(k) else _scalar(k)


def dump_dict(d: dict, indent: int = 0) -> str:
    """Write a dict as KDL: scalar -> argument, list -> arguments, scalar-only dict -> properties,
    other dict -> children. Keys are sorted so the output is canonical and diffable."""
    pad = '    ' * indent
    lines = []
    for k in sorted(d):
        v = d[k]
        if isinstance(v, dict):
            if all(not isinstance(x, (dict, list)) for x in v.values()):
                props = ' '.join(f'{_key(pk)}={_scalar(pv)}' for pk, pv in sorted(v.items()))
                lines.append(f'{pad}{_key(k)} {props}'.rstrip())
            else:
                lines.append(f'{pad}{_key(k)} {{')
                lines.append(dump_dict(v, indent + 1))
                lines.append(f'{pad}}}')
        elif isinstance(v, list):
            lines.append(f'{pad}{_key(k)} ' + ' '.join(_scalar(x) for x in v))
        else:
            lines.append(f'{pad}{_key(k)} {_scalar(v)}')
    return '\n'.join(line for line in lines if line)
