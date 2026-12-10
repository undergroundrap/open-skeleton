# Copyright (c) 2026 Ocean Bennett
# SPDX-License-Identifier: AGPL-3.0-only
# Additional terms: see NOTICE.md for visible attribution requirements.

"""Every entry point that writes to a console writes UTF-8.

Two halves, because either alone passes while the defect stands. The helper
has to work against a real non-UTF-8 stream -- a `StringIO` has no encoding,
so a test that captures into one cannot fail -- and every script has to call
it. The second half is the one that was missing: the command line was fixed
for months while `scripts/turn_gate.py`, whose output exists to be pasted into
an agent's next turn, went on writing the cp1252 byte `\\x97` for every em
dash in its headings.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


class Utf8HelperTests(TestCase):
    def test_a_cp1252_console_is_written_as_utf8(self) -> None:
        # `PYTHONIOENCODING` reproduces the Windows default on every operating
        # system, so this fails on the Linux runner too when the helper breaks.
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from open_skeleton.console import use_utf8_output\n"
                    "use_utf8_output()\n"
                    "print('AUDIT \\u2014 heading')\n"
                ),
            ],
            capture_output=True,
            env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONPATH": str(ROOT / "src")},
            check=True,
        )
        self.assertIn("AUDIT — heading".encode(), completed.stdout)

    def test_without_it_the_same_console_writes_the_cp1252_byte(self) -> None:
        # The control: proves the environment above really is a cp1252
        # console, so the first test passing means something.
        completed = subprocess.run(
            [sys.executable, "-c", "print('AUDIT \\u2014 heading')\n"],
            capture_output=True,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            check=True,
        )
        self.assertIn(b"AUDIT \x97 heading", completed.stdout)


class EveryScriptUsesItTests(TestCase):
    def test_every_script_main_calls_the_helper_first(self) -> None:
        scripts = sorted(SCRIPTS.glob("*.py"))
        self.assertTrue(scripts, "no scripts found; this test is checking nothing")
        missing: list[str] = []
        for path in scripts:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            mains = [
                node
                for node in tree.body
                if isinstance(node, ast.FunctionDef) and node.name == "main"
            ]
            if not mains:
                continue
            body = [
                statement
                for statement in mains[0].body
                if not (
                    isinstance(statement, ast.Expr)
                    and isinstance(statement.value, ast.Constant)
                    and isinstance(statement.value.value, str)
                )
            ]
            first = body[0] if body else None
            calls_it = (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Call)
                and isinstance(first.value.func, ast.Name)
                and first.value.func.id == "use_utf8_output"
            )
            if not calls_it:
                missing.append(path.name)
        self.assertEqual(
            missing,
            [],
            "these scripts can write cp1252 to a redirected console; call "
            "open_skeleton.console.use_utf8_output() first in main()",
        )
