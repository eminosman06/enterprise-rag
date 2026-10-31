"""Yönetim komutları:  python -m app.cli create-user ali --groups muhendislik --clearance 2"""
from __future__ import annotations

import argparse

from . import auth
from .config import get_settings
from .store import Store


def main() -> None:
    ap = argparse.ArgumentParser(prog="rag-cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    cu = sub.add_parser("create-user")
    cu.add_argument("username")
    cu.add_argument("--groups", default="")
    cu.add_argument("--clearance", type=int, default=0)
    cu.add_argument("--admin", action="store_true")
    args = ap.parse_args()
    store = Store(get_settings().db_path)
    if args.cmd == "create-user":
        groups = [g.strip() for g in args.groups.split(",") if g.strip()]
        token = auth.create_user(store, args.username, groups, args.clearance, args.admin)
        store.audit("cli", "user_created", {"user": args.username})
        print(f"{args.username} belirteci (bir kez gösterilir): {token}")  # noqa: T201


if __name__ == "__main__":
    main()
