# Copyright (c) 2026 Ocean Bennett
# SPDX-License-Identifier: AGPL-3.0-only
# Additional terms: see NOTICE.md for visible attribution requirements.

"""What this engine's entry points write to a console, and in what encoding."""

from __future__ import annotations

import sys


def use_utf8_output() -> None:
    """Write answers as UTF-8 whatever the console's own encoding is.

    Every file this tool writes is UTF-8 already; standard output was not.
    On a Windows console that meant an em dash left as the single cp1252 byte
    `\\x97`, so a caller decoding the output as UTF-8 -- which is what a caller
    does -- got a decode error or a replacement character, and a quoted
    message stopped being the string it quoted.

    That matters more here than it looks. The point of these commands is to
    hand an exact message to something that will search for it, and a message
    that arrives mangled is worse than one that never arrived: it looks
    usable. JSON output was always correct, because JSON escapes non-ASCII;
    the text form is what needed fixing.

    This lived in the command line for months while `scripts/turn_gate.py`,
    the one entry point whose output is written to be pasted into an agent's
    next turn, went on writing cp1252 -- the fix had landed in one place and
    not crossed to the others. So it lives here, every script in `scripts/`
    calls it, and `tests/test_console.py` fails for any that does not.
    `benchmarks/` is left out on purpose: those are run against older
    checkouts by putting that checkout's `src` on the path, where this module
    does not exist, and they offer `--json` for anything that reads them.

    A redirected stream in a test has no `reconfigure`, and a closed or
    detached one raises. Both are left alone.
    """

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            continue
