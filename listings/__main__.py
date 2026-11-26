"""python -m listings [source_id ...]  — run all sources, or only the ones named."""

import argparse
import sys

from . import config, pipeline


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m listings", description=__doc__)
    parser.add_argument("sources", nargs="*", help="source ids to run (default: all)")
    parser.add_argument("-v", "--verbose", action="store_true", help="print full tracebacks")
    args = parser.parse_args()
    cfg = config.load()
    unknown = set(args.sources) - {s.id for s in cfg.sources}
    if unknown:
        parser.error(f"unknown source id(s): {', '.join(sorted(unknown))}")
    return pipeline.run(cfg, only=args.sources or None, verbose=args.verbose)


if __name__ == "__main__":
    sys.exit(main())
