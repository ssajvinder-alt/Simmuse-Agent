"""simmuse: check simmuse.yaml and hand its names to the desktop build.

python -m scripts.simmuse validate [path]   check the file
python -m scripts.simmuse names [path]      show what the installers will be called
python -m scripts.simmuse env [path]        print KEY=VALUE lines for the build
                                            (in GitHub Actions: >> "$GITHUB_ENV")
"""

from __future__ import annotations

import argparse
import sys

from scripts.simmuse.config import DEFAULT_PATH, ConfigError, load


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="simmuse",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", choices=("validate", "names", "env"))
    parser.add_argument("path", nargs="?", default=str(DEFAULT_PATH))
    args = parser.parse_args(argv)
    try:
        brand = load(args.path)
    except ConfigError as error:
        print(f"simmuse.yaml: {error}", file=sys.stderr)
        return 1
    if args.command == "validate":
        print(f"simmuse.yaml is fine: {brand.name} ({brand.app_id})")
    elif args.command == "names":
        for label, value in brand.names().items():
            print(f"{label}: {value}")
        print(
            "Permissions: "
            + ", ".join(f"{k} {v}" for k, v in brand.permissions.items())
        )
    else:
        for key, value in brand.build_env().items():
            print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
