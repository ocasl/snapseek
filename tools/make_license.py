"""Generate an offline license code for SnapSeek.

Usage:
    python tools/make_license.py --name "Your Name" --expires 2099-12-31 --device "*"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from snapseek.license_manager import create_license_code  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a SnapSeek license code")
    parser.add_argument("--name", default="SnapSeek User", help="licensed_to")
    parser.add_argument("--expires", default="2099-12-31", help="YYYY-MM-DD")
    parser.add_argument("--device", default="*", help="device id or * for any machine")
    parser.add_argument("--plan", default="会员版")
    args = parser.parse_args()
    print(create_license_code(args.name, args.expires, args.device, args.plan))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
