"""icd - command line for the modular ICD model."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import codegen, compat, export
from .model import Model
from .validate import validate

ROOT = Path(__file__).resolve().parents[2]


def load(args) -> Model:
    model = Model.load(Path(args.root))
    if getattr(args, 'requirements', None):
        model.requirement_catalogue = read_catalogue(Path(args.requirements))
    return model


def read_catalogue(path: Path) -> set:
    """Requirement ids of the requirement source: a JSON list, or one id per line (a CSV/text export; the first column is the id)."""
    text = path.read_text(encoding='utf-8')
    if path.suffix == '.json':
        return {str(x) for x in json.loads(text)}
    return {line.split(',')[0].strip() for line in text.splitlines() if line.strip() and not line.startswith('#')}


def print_issues(model: Model) -> int:
    errs = [i for i in model.issues if i.severity == 'error']
    for i in model.issues:
        print(i)
    print(f'{len(errs)} error(s), {len(model.issues) - len(errs)} warning(s)')
    return 1 if errs else 0


def cmd_validate(args) -> int:
    model = load(args)
    validate(model)
    return print_issues(model)


def _checked(args) -> Model | None:
    model = load(args)
    validate(model)
    if any(i.severity == 'error' for i in model.issues):
        print_issues(model)
        return None
    return model


def cmd_gen(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    stale = 0
    for path, text in sorted(codegen.generate(model).items()):
        rel = path.relative_to(model.root)
        old = path.read_text() if path.exists() else None
        if args.check:
            if old != text:
                print(f'STALE   {rel}')
                stale += 1
            continue
        if old != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            print(f'wrote   {rel}')
        else:
            print(f'same    {rel}')
    if not args.check:
        for rel, text in export.readmes(model).items():
            p = model.root / rel
            if not p.exists() or p.read_text() != text:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
                print(f'wrote   {rel}')
    elif stale:
        print(f'{stale} generated file(s) out of date; run `icd gen`')
    return 1 if stale else 0


def cmd_tree(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    print(export.tree(model, args.node, args.elements))
    return 0


def cmd_rollup(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    print(export.rollup(model, args.node))
    return 0


def cmd_snapshot(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    for node in model.all_nodes():
        for iface in node.interfaces.values():
            if args.interface and iface.name != args.interface and iface.fqn != args.interface:
                continue
            snap = compat.snapshot(model, iface)
            path = Path(args.out) if args.out else node.releases_dir
            path = path / compat.snapshot_name(iface.fqn, iface.version)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and not args.force:
                if compat.load_snapshot(path)['hash'] != snap['hash']:
                    print(f'REFUSED {path.name}: release exists with a different contract (use --force only for unreleased drafts)')
                    return 1
                print(f'same    {path.name}')
                continue
            path.write_text(compat.snapshot_text(snap))
            print(f'wrote   {path}')
    return 0


def cmd_diff(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    old = compat.load_snapshot(Path(args.old))
    if args.new:
        new = compat.load_snapshot(Path(args.new))
    else:
        iface = next((i for n in model.all_nodes() for i in n.interfaces.values() if i.fqn == old['interface']), None)
        if iface is None:
            print(f'interface {old["interface"]} not found in the current model')
            return 1
        new = compat.snapshot(model, iface)
    changes = compat.diff(model, old, new)
    print(f'{new["interface"]}: {old["version"]} -> {new["version"]}')
    for c in changes:
        print('  ' + str(c))
    level = compat.required_level(changes)
    print(f'required step: {level.upper()} (minimum next version {compat.next_version(old["version"], level)}), '
          f'declared {new["version"]}: {"OK" if compat.bump_ok(old["version"], new["version"], level) else "INSUFFICIENT"}')
    return 0 if compat.bump_ok(old['version'], new['version'], level) else 2


def cmd_check(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    failed = False
    for node in model.all_nodes():
        for iface in node.interfaces.values():
            changes, errors, notes = compat.check_interface(model, iface)
            for n in notes:
                print(f'  ok    {n}')
            for c in changes:
                print(f'        {c}')
            for e in errors:
                print(f'  FAIL  {e}')
                failed = True
    print('compatibility check ' + ('FAILED' if failed else 'passed'))
    return 2 if failed else 0


def cmd_trace(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    print(export.trace_table(model, args.format))
    return 0


def cmd_export(args) -> int:
    model = _checked(args)
    if model is None:
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in export.exports(model).items():
        (out / name).write_text(text)
        print(f'wrote   {out / name}')
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog='icd', description=__doc__)
    p.add_argument('--root', default=str(ROOT), help='model root (the folder that contains Turbine/)')
    p.add_argument('--requirements', help='requirement catalogue (JSON list or one id per line): unknown requirement ids become errors')
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('validate', help='check templates, references, uniqueness, versions, behaviour').set_defaults(fn=cmd_validate)
    g = sub.add_parser('gen', help='generate component .h/.cpp, Datatypes.h and README.md files')
    g.add_argument('--check', action='store_true', help='fail if generated files are stale (CI)')
    g.set_defaults(fn=cmd_gen)
    t = sub.add_parser('tree', help='architecture tree')
    t.add_argument('node', nargs='?', default='Turbine')
    t.add_argument('--elements', action='store_true')
    t.set_defaults(fn=cmd_tree)
    r = sub.add_parser('rollup', help='aggregate everything below a node')
    r.add_argument('node', nargs='?', default='Turbine')
    r.set_defaults(fn=cmd_rollup)
    s = sub.add_parser('snapshot', help='freeze the contract of the current interface versions')
    s.add_argument('interface', nargs='?')
    s.add_argument('--out')
    s.add_argument('--force', action='store_true')
    s.set_defaults(fn=cmd_snapshot)
    d = sub.add_parser('diff', help='classify the changes between a snapshot and another snapshot / the current model')
    d.add_argument('old')
    d.add_argument('new', nargs='?')
    d.set_defaults(fn=cmd_diff)
    sub.add_parser('check', help='compare every interface with its baseline release').set_defaults(fn=cmd_check)
    tr = sub.add_parser('trace', help='traceability table')
    tr.add_argument('--format', choices=['md', 'csv'], default='md')
    tr.set_defaults(fn=cmd_trace)
    e = sub.add_parser('export', help='attach.jsonl (SWIM / visualizer), model.json, architecture.mmd')
    e.add_argument('--out', default=str(ROOT / 'exports'))
    e.set_defaults(fn=cmd_export)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == '__main__':
    sys.exit(main())
