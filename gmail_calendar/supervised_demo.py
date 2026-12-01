"""Manually operated Assignment 03 demonstration within a single OS account."""

import os
from pathlib import Path

from .live_demo import operator_parser, submit


def main():
    parser = operator_parser(optional_token=True)
    parser.description = "Supervised Google demonstration without independent OS isolation."
    account = parser.add_mutually_exclusive_group(required=True)
    account.add_argument(
        "--reuse-lesson06-oauth", action="store_true",
        help="Attest that the existing Lesson 06 grant belongs to the displayed account.",
    )
    account.add_argument(
        "--confirm-dedicated-test-account", action="store_true",
        help="Attest that the token belongs to the verified, dedicated Google test account.",
    )
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("Run the demonstration as an unprivileged user.")
    if args.reuse_lesson06_oauth:
        if args.token_file is not None:
            parser.error("Lesson 06 OAuth uses its existing private grant path.")
        args.token_file = Path.home() / ".config" / "biu-lesson06" / "token.json"
    elif args.token_file is None:
        parser.error("The dedicated test account mode requires --token-file.")
    submit(parser, args, desktop_oauth=args.reuse_lesson06_oauth)


if __name__ == "__main__":
    main()
