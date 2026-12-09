"""Command-line interface: ``python -m worldsim <command> ...``"""

import argparse
import json
import sys

from .catalog import CATALOG_NAMES, catalog_summary, load_catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="worldsim", description="world-sim: a hierarchical true-to-physics world simulator")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list catalog entries")
    p_list.add_argument("catalog")

    p_info = sub.add_parser("info", help="show one catalog entry as JSON")
    p_info.add_argument("catalog")
    p_info.add_argument("entry_id")

    sub.add_parser("counts", help="entry counts per catalog")

    sub.add_parser("demo", help="run the cross-scale demo")

    p_describe = sub.add_parser("describe", help="inspect one catalogued thing (values + derived quantities)")
    p_describe.add_argument("catalog")
    p_describe.add_argument("entry_id")

    p_scene = sub.add_parser("scene", help="run a placed-entity scene: elephant (walk/fall) or electron (E-field)")
    p_scene.add_argument("scene", choices=["elephant", "electron"])

    args = parser.parse_args(argv)
    if args.command == "list":
        cat = load_catalog(args.catalog)
        for e in cat.entries:
            print(f"{e['id']:<24} {e.get('name', '')}")
        return 0
    if args.command == "info":
        print(json.dumps(load_catalog(args.catalog).get(args.entry_id), indent=2))
        return 0
    if args.command == "counts":
        for name in CATALOG_NAMES:
            meta, count = catalog_summary(name)
            print(f"{name:<12} {count}  ({meta.get('source', 'no source recorded')})")
        return 0
    if args.command == "describe":
        from .scene import describe_entry

        print(json.dumps(describe_entry({args.catalog: load_catalog(args.catalog)}, args.catalog, args.entry_id), indent=2))
        return 0
    if args.command == "scene":
        from .scene import run_electron_field_demo, run_elephant_ledge_demo

        report = run_elephant_ledge_demo() if args.scene == "elephant" else run_electron_field_demo()
        print(json.dumps(report, indent=2))
        return 0
    if args.command == "demo":
        import importlib.util
        from pathlib import Path

        demo_path = Path(__file__).resolve().parent.parent / "examples" / "demo.py"
        spec = importlib.util.spec_from_file_location("worldsim_demo", demo_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.main()
    return 1


if __name__ == "__main__":
    sys.exit(main())
