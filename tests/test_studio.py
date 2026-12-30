"""Tests for the project file compiler: states, plan profiles, decisions, the pin."""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/product-studio/scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "evals"))
import studio  # noqa: E402
from terminal import run_in_terminal  # noqa: E402

EMPTY_TESTING = {"fast_cmd": "", "e2e_trigger": [], "areas": [], "fast_budget_s": 60, "ci_budget_min": 10}


def run(*args: str, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    argv = [sys.executable, str(SCRIPTS / "studio.py"), "--dir", str(cwd), *args]
    if args[:2] == ("delegate", "on"):  # the builder types the confirmation
        return run_in_terminal(argv, cwd, env)
    return subprocess.run(argv, capture_output=True, text=True, env=env, start_new_session=True)


class LicenceTests(unittest.TestCase):
    ROWS = "| Asset | Licence class | Licence | Source | What was changed |\n|---|---|---|---|---|\n"

    def project(self, state: str, *rows: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.assertEqual(run("init", "Demo", "--state", state, "--plan", "pro", cwd=root).returncode, 0)
        if rows:
            (root / "docs").mkdir()
            (root / "docs/ATTRIBUTION.md").write_text("# Attribution\n\n## Assets\n\n" + self.ROWS + "".join(rows))
        return root

    @staticmethod
    def write_lock(root: Path, *lines: str) -> None:
        (root / ".product-studio/ideation").mkdir(parents=True, exist_ok=True)
        (root / ".product-studio/ideation/lock.md").write_text("# Lock\n\n## Decision\n\n" + "".join(f"{line}\n" for line in lines))

    def write_table(self, root: Path, *rows: str) -> None:
        (root / "docs").mkdir(exist_ok=True)
        (root / "docs/ATTRIBUTION.md").write_text("# Attribution\n\n## Assets\n\n" + self.ROWS + "".join(rows))

    @staticmethod
    def land(root: Path, branch: str = "dev") -> None:
        """D-017, D-018: a local stand-in for what has landed: refs/remotes/origin/<branch> points at a commit that holds
        lock.md and docs/ATTRIBUTION.md, whichever exist."""
        held = [name for name in (".product-studio/ideation/lock.md", "docs/ATTRIBUTION.md") if (root / name).is_file()]
        for args in (("init", "-q"), ("add", "-f", *held),
                     ("-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "lock"),
                     ("update-ref", f"refs/remotes/origin/{branch}", "HEAD")):
            subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)

    def test_each_state_has_its_own_reaction_to_an_nc_asset(self):
        nc = "| Atlas | NC | CC BY-NC | x | cropped |\n"
        for state, code, where in (("event", 0, ""), ("prototype", 0, "stdout"), ("production", 1, "stderr")):
            done = run("licences", cwd=self.project(state, nc))
            self.assertEqual(done.returncode, code, state)
            self.assertEqual("Atlas" in getattr(done, where, ""), bool(where), state)
            if state == "event":
                self.assertEqual((done.stdout, done.stderr), ("", ""))

    def test_research_only_blocks_and_open_classes_pass(self):
        self.assertEqual(run("licences", cwd=self.project("production", "| Weights | research-only | x | y | none |\n")).returncode, 1)
        self.assertEqual(run("licences", cwd=self.project("production", "| Tiles | attribution | x | y | none |\n", "| Lib | permissive | x | y | none |\n")).returncode, 0)
        self.assertEqual(run("licences", cwd=self.project("production")).returncode, 0)

    def test_copyleft_blocks_a_closed_distributed_app_unless_the_builder_overrules_it(self):
        piper = "| Voice (Piper) | copyleft | MIT | x | unchanged | espeak-ng (GPL-3.0) |\n"

        def licences(state: str, *lock: str) -> subprocess.CompletedProcess[str]:
            root = self.project(state, piper)
            if lock:
                self.write_lock(root, *lock)
                if state == "production":
                    self.land(root)  # in block mode only a landed lock exempts (D-017)
            return run("licences", cwd=root)

        done = licences("production")
        self.assertEqual(done.returncode, 1)
        for words in ("Voice (Piper)", "publishing the app's source", "replace it", "Licence exception"):
            self.assertIn(words, done.stderr)
        self.assertEqual((licences("prototype").returncode, licences("event").stdout), (0, ""))
        self.assertIn("copyleft", licences("prototype").stdout)
        for lock, code in ((("- Distribution: closed source",), 1), (("- Distribution: open source",), 0),
                           (("- Distribution: Not distributed",), 0), (("- Distribution: <closed source | open source | not distributed>",), 1),
                           (("- Overruled gate: piper, the builder ships the source on request",), 1),
                           (("- Overruled gate: Voice: GPL accepted, the app goes open source at launch",), 1),
                           (("- Licence exception: piper: the builder ships the source on request",), 0),
                           (("- Licence exception: Voice: GPL accepted, the app goes open source at launch",), 1),  # D-021: the row names a library
                           (("- License exception: Piper: the builder ships the source on request",), 0),
                           (("- Distribution: Open-source",), 0), (("- Distribution: open-source, MIT",), 0),
                           (("- Licence exception: Atlas: cleared with the owner", "- Licence exception: Piper: the source ships on request"), 0),
                           (("- Licence exception: Piper",), 1), (("- Licence exception: Piper:",), 1),
                           (("- Licence exception: Piper: none",), 1), (("- Licence exception: Piper: <reason>",), 1),
                           (("- Licence exception: Atlas: cleared with the owner",), 1),
                           (("<!-- - Licence exception: Piper: the source ships on request -->",), 1),
                           (("- Overruled gate: N2 track fit, the builder's own pain",), 1)):
            self.assertEqual(licences("production", *lock).returncode, code, lock)

    def test_a_licence_exception_names_the_library_when_the_row_names_one(self):
        # D-021: "Voice (Piper)" is exempted by Piper; a row with no library by its component.
        piper, atlas = "| Voice (Piper) | copyleft | MIT | x | unchanged | none |\n", "| Atlas | copyleft | MIT | x | unchanged | none |\n"
        for row, line, code in ((piper, "- Licence exception: Piper: the source ships on request", 0),
                                (piper, "- Licence exception: Voice (Piper): the source ships on request", 0),
                                (piper, "- Licence exception: Voice: the source ships on request", 1),
                                (atlas, "- Licence exception: Atlas: the source ships on request", 0),
                                (atlas, "- Licence exception: Piper: the source ships on request", 1),
                                ("| Map tiles (offline) (Tilemaker) | copyleft | MIT | x | unchanged | none |\n", "- Licence exception: Tilemaker: ok on request", 0),
                                ("| Map tiles (offline) (Tilemaker) | copyleft | MIT | x | unchanged | none |\n", "- Licence exception: Map tiles: ok on request", 1)):
            root = self.project("production", row)
            self.write_lock(root, line)
            self.land(root)
            done = run("licences", cwd=root)
            self.assertEqual(done.returncode, code, (row, line))
            if row is piper and "Voice:" in line:
                self.assertIn('names only the component Voice, and the row names the library Piper: write "- Licence exception: Piper: <reason>"',
                              done.stderr)
            elif code:
                self.assertNotIn("names only the component", done.stderr)

    def test_a_component_only_line_that_is_not_landed_still_gets_the_library_message(self):
        root = self.project("production", "| Voice (Piper) | copyleft | MIT | x | unchanged | none |\n")
        self.write_lock(root, "- Distribution: closed source")
        self.land(root)
        self.write_lock(root, "- Distribution: closed source", "- Licence exception: Voice: the source ships on request")
        done = run("licences", cwd=root)
        self.assertEqual(done.returncode, 1)
        self.assertIn('write "- Licence exception: Piper: <reason>"', done.stderr)

    def test_a_licence_text_counts_as_copyleft_by_name_unless_the_order_lifts_it(self):
        # D-021. Each text is read in the Licence cell and in the Embeds cell; True means the row blocks.
        table = (("MIT OR GPL-3.0", False), ("MIT (GPL-compatible)", False), ("not GPL", False),
                 ("GPL-2.0 with linking exception", False), ("GPL-3.0 with GCC Runtime Library exception", False),
                 ("GPL-3.0", True), ("GPLv2+", True), ("AGPLv3", True), ("GNU GPL", True),
                 # readings: the order implies these rows
                 ("GPL-2.0 OR GPL-3.0", True), ("MIT AND GPL-3.0", True), ("GPL-3.0 AND (MIT OR BSD)", True),
                 ("GPL-3.0 or later", True), ("GPL-3.0-or-later", True), ("GPL-3.0 with Autoconf exception", True),
                 ("GPL-2.0-only WITH Classpath-exception-2.0", False), ("GPL-3.0 OR GPL-2.0 with linking exception", False),
                 ("MIT or GPL-3.0", False), ("non-GPL", False), ("MIT, GPL-3.0", True),
                 ("espeak-ng (GPL-3.0), tiny (MIT)", True), ("tiny (MIT); espeak-ng (GPL-3.0)", True),
                 ("tiny (MIT OR GPL-3.0), other (MIT)", False), ("tiny (MIT), other (MIT)", False), ("none", False),
                 # only the three exceptions lift, and only as an exception
                 ("GPL-3.0 with linking", True), ("GPL with linking", True), ("GPL-3.0 with linking restrictions", True),
                 ("GPL-3.0-or-later WITH GCC-exception-3.1", False), ("GPL-3.0 WITH GPL-3.0-linking-exception", False),
                 ("GPL-3.0 (with linking exception)", False),
                 # an OR lifts only when an option names a licence
                 ("GPL-2.0 or (at your option) any later version", True), ("GPL v2 or v3", True), ("GPL 2 or 3", True),
                 ("GPL-2.0 or 3.0", True), ("GPL-2.0 or above", True), ("GPL-2.0 or higher", True), ("GPL-3.0 or similar", True),
                 ("TBD OR GPL-3.0", True), ("see repo OR GPL-3.0", True), ("Proprietary OR AGPL-3.0", True),
                 ("GPL-3.0 OR commercial licence", True), ("LGPL-2.1 OR GPL-2.0", False), ("MIT OR Apache-2.0", False),
                 # a bracket never hides the part after it
                 ("phonemizer (MIT OR Apache-2.0) + espeak-ng (GPL-3.0)", True), ("a (MIT OR Apache-2.0) / b (GPL-3.0)", True),
                 ("a (MIT OR Apache-2.0)<br>b (GPL-3.0)", True), ("espeak-ng (MIT OR BSD, GPL-3.0 data)", True),
                 ("GPL-3.0 incompatible", True), ("GPL-3.0 (not compatible)", True), ("GPL-3.0 compatible", False),
                 # (c) by name
                 ("EUPL-1.2", True), ("OSL-3.0", True), ("SSPL-1.0", True), ("European Union Public Licence", True),
                 ("SSPLv1", True), ("EUPLv1.2", True), ("OSLv3", True), ("Server-Side Public License", True), ("Oslo", False),
                 ("Open Software License 3.0", True), ("Server Side Public License", True), ("MIT OR EUPL-1.2", False),
                 ("LGPL-2.1", False), ("GNU Lesser General Public License", False))
        for text, blocked in table:
            for licence, embeds in ((text, "none"), ("MIT", text)):
                row = ["Voice (Piper)", "permissive", licence, "x", "unchanged", embeds]
                self.assertEqual(bool(studio.row_risk(row, "", "why")), blocked, (text, row))
            self.assertEqual(studio.names_copyleft(text), blocked, text)
        # the same through the command: a lifted text passes in production, a named one blocks
        for text, code in (("MIT OR GPL-3.0", 0), ("GPL-3.0 with Autoconf exception", 1), ("SSPL-1.0", 1)):
            done = run("licences", cwd=self.project("production", f"| Voice (Piper) | permissive | {text} | x | unchanged | none |\n"))
            self.assertEqual(done.returncode, code, text)

    def test_gpl_or_agpl_in_the_licence_or_embeds_cell_counts_as_copyleft(self):
        def licences(state: str, licence: str, embeds: str | None, *lock: str) -> subprocess.CompletedProcess[str]:
            row = f"| Voice (Piper) | permissive | {licence} | x | unchanged |" + ("" if embeds is None else f" {embeds} |") + "\n"
            root = self.project(state, row)
            if lock:
                self.write_lock(root, *lock)
                if state == "production":
                    self.land(root)
            return run("licences", cwd=root)

        flagged = ("GPL-3.0", "GPLv3", "AGPL-3.0", "gpl-2.0-only", "GNU General Public License", "GNU Affero General Public License")
        for name in flagged:
            for licence, embeds, cell in (("MIT", f"espeak-ng ({name})", "Embeds"), (name, "none", "Licence"), (name, None, "Licence")):
                done = licences("production", licence, embeds)
                self.assertEqual(done.returncode, 1, (name, cell))
                for words in (f"{cell} cell names", "should be copyleft", "publishing the app's source", "Licence exception"):
                    self.assertIn(words, done.stderr, (name, cell))
        for name in ("LGPL-2.1", "GNU Lesser General Public License", "MIT", "none"):
            self.assertEqual(licences("production", name, f"lib ({name})").returncode, 0, name)
            self.assertEqual(licences("production", name, None).returncode, 0, name)
        embedded = ("MIT", "espeak-ng (GPL-3.0)")
        self.assertEqual(licences("production", *embedded, "- Distribution: open source").returncode, 0)
        self.assertEqual(licences("production", *embedded, "- Licence exception: Piper: the builder publishes the source").returncode, 0)
        self.assertEqual(licences("production", *embedded, "- Overruled gate: Piper, the builder publishes the source").returncode, 1)
        done = licences("prototype", *embedded)
        self.assertEqual(done.returncode, 0)
        self.assertIn("should be copyleft", done.stdout)
        done = licences("event", *embedded)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_lgpl_is_flagged_with_its_obligation_and_never_blocks(self):
        def licences(state: str, *rows: str, lock: str = "") -> subprocess.CompletedProcess[str]:
            root = self.project(state, *rows)
            if lock:
                self.write_lock(root, lock)
                if state == "production":
                    self.land(root)
            return run("licences", cwd=root)

        obligation = "link it dynamically, or ship what lets a user relink the app"
        lgpl = ("LGPL-2.1", "LGPLv3", "lgpl-3.0-or-later", "GNU Lesser General Public License", "GNU Library General Public License")
        for name in lgpl:
            self.assertTrue(studio.LGPL.search(name) and not studio.COPYLEFT.search(name), name)
            for row, cell in ((f"| Audio (FFmpeg) | permissive | {name} | x | unchanged | none |\n", "Licence"),
                              (f"| Audio (FFmpeg) | permissive | MIT | x | unchanged | libav ({name}) |\n", "Embeds"),
                              (f"| Audio (FFmpeg) | permissive | {name} | x | unchanged |\n", "Licence")):
                for state in ("production", "prototype"):
                    done = licences(state, row)
                    self.assertEqual(done.returncode, 0, (name, cell, state))
                    lines = [line for line in done.stdout.splitlines() if "LGPL" in line]
                    self.assertEqual(len(lines), 1, (name, cell, state))
                    for words in ("Audio (FFmpeg)", f"{cell} cell", obligation):
                        self.assertIn(words, lines[0], (name, cell, state))
                self.assertEqual(licences("event", row).stdout + licences("event", row).stderr, "", name)
        for name in ("GPL-3.0", "GPLv3", "AGPL-3.0", "GNU General Public License", "MIT"):
            self.assertFalse(studio.LGPL.search(name), name)
        row = "| Audio (FFmpeg) | permissive | LGPL-2.1 | x | unchanged | none |\n"
        for lock in ("- Distribution: open source", "- Distribution: not distributed", "- Licence exception: FFmpeg: dynamic linking, checked"):
            self.assertEqual(licences("production", row, lock=lock).stdout, "", lock)
        done = licences("production", row, lock="- Licence exception: Audio: dynamic linking, checked")  # D-021: the component alone no longer exempts it
        self.assertIn('names only the component Audio: write "- Licence exception: FFmpeg: <reason>"', done.stdout)
        done = licences("production", row, "| Atlas | NC | CC BY-NC | x | cropped | none |\n")
        self.assertEqual(done.returncode, 1)
        self.assertIn("Atlas (NC)", done.stderr)
        self.assertIn(obligation, done.stdout)
        done = licences("production", "| Voice (Piper) | permissive | GPL-3.0 and LGPL-2.1 | x | unchanged | none |\n")
        self.assertEqual(done.returncode, 1)
        self.assertIn("should be copyleft", done.stderr)
        self.assertIn(obligation, done.stdout)
        done = licences("production", "| Audio (FFmpeg) | copyleft | LGPL-2.1 | x | unchanged | none |\n")
        self.assertEqual(done.returncode, 1, "a copyleft class blocks by its class")
        self.assertNotIn(obligation, done.stdout)

    def test_only_a_landed_exemption_lifts_a_block(self):
        piper = "| Voice (Piper) | copyleft | MIT | x | unchanged | espeak-ng (GPL-3.0) |\n"
        lines = ("- Licence exception: Piper: the builder ships the source on request", "- Distribution: open source",
                 "- Distribution: not distributed")
        for line in lines:
            with self.subTest(line=line):
                # (a) the line is in the checkout only: the lock on origin/dev has none, or there is no lock there
                for landed in (("- Distribution: closed source",), ()):
                    root = self.project("production", piper)
                    self.write_lock(root, *landed)
                    self.land(root)
                    if not landed:
                        subprocess.run(["git", "-C", str(root), "rm", "-q", "--cached", ".product-studio/ideation/lock.md"], check=True)
                        subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "no lock"], check=True)
                        subprocess.run(["git", "-C", str(root), "update-ref", "refs/remotes/origin/dev", "HEAD"], check=True)
                    self.write_lock(root, line)
                    done = run("licences", cwd=root)
                    self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                    for words in ("Voice (Piper)", "lock.md in this checkout exempts it", "not on origin/dev", "pull request for the builder"):
                        self.assertIn(words, done.stderr)
                # a commit on the local branch that never reached origin/dev does not count either
                root = self.project("production", piper)
                self.write_lock(root, "- Distribution: closed source")
                self.land(root)
                self.write_lock(root, line)
                subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-am", "mine"], check=True)
                self.assertEqual(run("licences", cwd=root).returncode, 1)
                # (b) the same line landed on origin/dev lifts the block
                root = self.project("production", piper)
                self.write_lock(root, line)
                self.land(root)
                done = run("licences", cwd=root)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
                # (c) no git repository at all: fail closed
                root = self.project("production", piper)
                self.write_lock(root, line)
                done = run("licences", cwd=root)
                self.assertEqual(done.returncode, 1)
                self.assertIn("not on origin/dev", done.stderr)
                # (d) the prototype blocks nothing and still reads the checkout
                root = self.project("prototype", piper)
                done = run("licences", cwd=root)
                self.assertIn("copyleft", done.stdout)
                self.write_lock(root, line)
                done = run("licences", cwd=root)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        # the integration branch is the one the profile names, and a bad name fails closed
        root = self.project("production", piper)
        self.write_lock(root, lines[0])
        self.land(root, "dev")
        self.assertEqual(run("set", "profile.merge.integration_branch=trunk", cwd=root).returncode, 0)
        done = run("licences", cwd=root)
        self.assertEqual(done.returncode, 1)
        self.assertIn("not on origin/trunk", done.stderr)
        # a lock with a bad name cannot make git read another file
        self.assertEqual(studio.landed_file(root, "origin/nothing", ".product-studio/ideation/lock.md"), "")

    def test_a_dropped_or_retyped_row_blocks_until_the_change_has_landed(self):
        rows = {"Voice (Piper)": ("| Voice (Piper) | copyleft | MIT | x | unchanged | espeak-ng (GPL-3.0) |\n",
                                  "| Voice (Piper) | permissive | MIT | x | unchanged | none |\n"),
                "Atlas": ("| Atlas | NC | CC BY-NC | x | cropped | none |\n", "| Atlas | permissive | MIT | x | cropped | none |\n")}
        for asset, (risky, retyped) in rows.items():
            for how, new in (("drops", ()), ("retypes", (retyped,))):
                with self.subTest(asset=asset, how=how):
                    root = self.project("production", risky)
                    self.land(root)
                    self.write_table(root, *new)
                    done = run("licences", cwd=root)
                    self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                    for words in (asset, "origin/dev", "pull request for the builder", "git fetch"):
                        self.assertIn(words, done.stderr)
                    self.assertEqual(done.stderr.count(asset), 1)
                    self.land(root)  # the edit has landed: it counts
                    done = run("licences", cwd=root)
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
            # an unchanged row, and a changed one that is still risky, are reported once
            root = self.project("production", risky)
            self.land(root)
            self.assertEqual(run("licences", cwd=root).stderr.count(asset), 1)
            self.write_table(root, risky.replace("| x |", "| y |"))
            self.assertEqual(run("licences", cwd=root).stderr.count(asset), 1)
        # a landed exemption still applies to a landed row, and one that is not landed does not
        piper = rows["Voice (Piper)"][0]
        root = self.project("production", piper)
        self.write_lock(root, "- Distribution: open source")
        self.land(root)
        self.write_table(root)
        self.assertEqual(run("licences", cwd=root).returncode, 0)
        # no git repository: the checkout alone is read, as before
        root = self.project("production", "| Lib | permissive | MIT | x | none | none |\n")
        self.assertEqual(run("licences", cwd=root).returncode, 0)
        root = self.project("production", rows["Atlas"][0])
        self.assertEqual(run("licences", cwd=root).returncode, 1)
        # a git repository with no table on origin/dev reads the checkout alone too
        root = self.project("production")
        self.write_lock(root, "- Distribution: closed source")
        self.land(root)
        self.write_table(root, "| Lib | permissive | MIT | x | none | none |\n")
        self.assertEqual(run("licences", cwd=root).returncode, 0)
        # the prototype only flags, from the checkout: a dropped row raises nothing
        root = self.project("prototype", piper)
        self.land(root)
        self.write_table(root)
        done = run("licences", cwd=root)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_only_a_landed_exemption_silences_the_lgpl_flag_in_block_mode(self):
        row = "| Audio (FFmpeg) | permissive | LGPL-2.1 | x | unchanged | none |\n"
        line = "- Licence exception: FFmpeg: dynamic linking, checked"
        obligation = "link it dynamically, or ship what lets a user relink the app"
        root = self.project("production", row)
        self.write_lock(root, "- Distribution: closed source")
        self.land(root)
        self.write_lock(root, line)
        done = run("licences", cwd=root)
        self.assertEqual(done.returncode, 0)
        self.assertIn(obligation, done.stdout)
        root = self.project("production", row)
        self.write_lock(root, line)
        self.land(root)
        self.assertEqual(run("licences", cwd=root).stdout, "")
        root = self.project("prototype", row)
        self.write_lock(root, line)
        self.assertEqual(run("licences", cwd=root).stdout, "")

    def test_the_presets_set_the_licence_reaction(self):
        profile = studio.compile_profile("mvp")
        self.assertEqual(profile["licences"], "flag")
        self.assertEqual(studio.compile_profile("production")["licences"], "block")


class ProfileTests(unittest.TestCase):
    def test_every_state_compiles_and_is_stamped(self):
        for name in ("event", "prototype", "production"):
            profile = studio.compile_profile(name)
            self.assertEqual((profile["version"], profile["state"]), (studio.VERSION, name))
            self.assertIn(profile["merge_policy"], studio.MERGE_POLICIES)
            self.assertEqual(sum(profile["time_allocation"].values()), 100)

    def test_an_event_is_not_asked_for_production_guardrails(self):
        self.assertEqual(studio.compile_profile("event")["guardrails"], "off")
        self.assertEqual(studio.compile_profile("prototype")["guardrails"], "off")
        self.assertEqual(studio.compile_profile("production")["guardrails"], "standard")

    def test_a_project_file_with_the_removed_review_settings_still_loads(self):
        for state, review in (("production", {"verifier": "medium", "doubt": "spine", "leaf_doubt": "verifier_fixer"}),
                              ("prototype", {"verifier": "off", "doubt": "off", "lenses": ["validation-impact", "correctness", "security", "taste"]})):
            with tempfile.TemporaryDirectory() as tmp, self.subTest(state=state):
                root = Path(tmp)
                old = studio.new_project("Old", state, "max")
                old["profile"]["review"].update(review)
                old["overrides"] = {"profile": {"review": dict(review)}}
                (root / ".product-studio").mkdir()
                (root / studio.STATE).write_text(json.dumps(old))
                loaded = studio.load(root)["profile"]["review"]
                self.assertNotIn("verifier", loaded)
                self.assertEqual(loaded["doubt"], review["doubt"], "review.doubt was restored as safety: it is kept")
                self.assertEqual(loaded["leaf_doubt"], "fixer" if state == "production" else "next_slice")
                self.assertNotIn("validation-impact", loaded["lenses"])
        for state, default in (("production", "spine"), ("prototype", "off")):
            with tempfile.TemporaryDirectory() as tmp, self.subTest(state=state, doubt="missing"):
                root = Path(tmp)
                old = studio.new_project("Old", state, "max")
                del old["profile"]["review"]["doubt"]  # a file written while review.doubt was removed
                (root / ".product-studio").mkdir()
                (root / studio.STATE).write_text(json.dumps(old))
                self.assertEqual(studio.load(root)["profile"]["review"]["doubt"], default)

    def test_revert_and_rerun_is_required_in_production_only(self):
        self.assertEqual({state: studio.compile_profile(state)["review"]["mutation"] for state in studio.PRESETS},
                         {"event": "off", "prototype": "off", "production": "required"})
        old = {"merge_policy": "ask", "review": {"lenses": ["correctness"]}}
        self.assertEqual(studio.compile_profile("production", old)["review"]["mutation"], "required", "a version 2 file gets the default")
        with self.assertRaises(ValueError):
            studio.compile_profile("production", {"review": {"mutation": "sometimes"}})

    def test_doubt_and_sources_are_production_only_and_default_in_a_version_2_file(self):
        for field, production, bad in (("doubt", "spine", "always"), ("sources", "required", "maybe")):
            with self.subTest(field=field):
                self.assertEqual({state: studio.compile_profile(state)["review"][field] for state in studio.PRESETS},
                                 {"event": "off", "prototype": "off", "production": production})
                old = {"merge_policy": "ask", "review": {"lenses": ["correctness"]}}
                self.assertEqual(studio.compile_profile("production", old)["review"][field], production)
                with self.assertRaises(ValueError):
                    studio.compile_profile("production", {"review": {field: bad}})
        for plan in ("max", "pro"):
            role = studio.compile_budget(plan)["roles"]["lens-doubt"]
            self.assertEqual((role["tier"], role["effort"]), ("mid", "high"))
        self.assertNotIn("doubt", studio.compile_profile("production")["review"]["lenses"], "it is not a merge lens")

    def test_ui_proof_is_off_for_an_event_hero_for_a_prototype_and_on_for_production(self):
        self.assertEqual({state: studio.compile_profile(state)["review"]["ui_proof"] for state in studio.PRESETS},
                         {"event": "off", "prototype": "hero", "production": "on"})
        old = {"merge_policy": "ask", "review": {"lenses": ["correctness"]}}  # a version 2 file
        self.assertEqual(studio.compile_profile("production", old)["review"]["ui_proof"], "on")
        with self.assertRaises(ValueError):
            studio.compile_profile("production", {"review": {"ui_proof": "sometimes"}})

    def test_the_two_test_loops_default_empty_and_reject_bad_values(self):
        # D-070: empty fast_cmd falls back to gates.test_cmd, an empty trigger to merge.ui_paths, so no state changes.
        for state in studio.PRESETS:
            self.assertEqual(studio.compile_profile(state)["testing"], EMPTY_TESTING)
        old = {"merge_policy": "ask", "review": {"lenses": ["correctness"]}}  # a version 2 file
        self.assertEqual(studio.compile_profile("production", old)["testing"]["fast_cmd"], "")
        area = {"name": "web", "paths": ["web/**"], "cmd": "npm test -w web"}
        ok = {"testing": {"fast_cmd": "scripts/test-fast.sh", "e2e_trigger": ["**/*View.swift"], "areas": [area], "fast_budget_s": 45.5,
                          "ci_budget_min": 90}}
        self.assertEqual(studio.compile_profile("production", ok)["testing"], ok["testing"])
        for bad in ({"fast_cmd": 7}, {"e2e_trigger": "**/*.tsx"}, {"e2e_trigger": [""]}, {"areas": {}}, {"areas": [area, area]},
                    {"fast_budget_s": 0}, {"fast_budget_s": "60"}, {"ci_budget_min": True}, {"ci_budget_min": -1},
                    *({"areas": [{**area, key: value}]} for key, value in (("name", "Web app"), ("paths", []), ("cmd", " "), ("why", "x"), ("shards", 0), ("shards", True), ("name", "full")))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                studio.compile_profile("production", {"testing": bad})
        self.assertTrue(any("planted bug" in item for item in studio.compile_profile("production")["done_bar"]))
        with tempfile.TemporaryDirectory() as tmp:  # a file saved by 3.6.0 gets the fields on load
            root = Path(tmp)
            doc = studio.new_project("Old", "production", "max")
            del doc["profile"]["testing"]
            (root / ".product-studio").mkdir()
            (root / ".product-studio/project.json").write_text(json.dumps(doc))
            self.assertEqual(studio.load(root)["profile"]["testing"], EMPTY_TESTING)

    def test_an_areas_slow_files_need_a_pattern_and_a_command_that_names_the_file(self):
        area = {"name": "web", "paths": ["web/**"], "cmd": "true"}
        studio.check_areas([{**area, "slow": {"files": ["web/e2e/**"], "cmd": "node {file}"}}])
        for slow in ({}, "x", {"files": [], "cmd": "node {file}"}, {"files": ["a"], "cmd": "node"}, {"files": ["a"], "cmd": "{file}", "more": 1}):
            with self.subTest(slow=slow), self.assertRaises(ValueError):
                studio.check_areas([{**area, "slow": slow}])

    def test_the_fixer_rounds_are_a_whole_number_from_zero_to_three(self):
        # D-075: before it, any value was accepted.
        for state in studio.PRESETS:
            self.assertEqual(studio.compile_profile(state)["review"]["fixer_rounds"], 2 if state == "production" else 1)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            studio.save(root, studio.new_project("Demo", "production", "max"))
            for value in ("0", "1", "2", "3"):
                self.assertEqual(run("set", f"profile.review.fixer_rounds={value}", cwd=root).returncode, 0)
                self.assertEqual(studio.load(root)["profile"]["review"]["fixer_rounds"], int(value))
            for value in ("4", "-1", "two", "true", "1.5", "null"):
                with self.subTest(value=value):
                    done = run("set", f"profile.review.fixer_rounds={value}", cwd=root)
                    self.assertEqual(done.returncode, 2)
                    self.assertIn("review.fixer_rounds", done.stderr)
                    self.assertIn("a whole number from 0 to 3", done.stderr)
                    self.assertEqual(studio.load(root)["profile"]["review"]["fixer_rounds"], 3, "nothing was saved")

    def test_a_saved_file_above_the_ceiling_loads_as_three_with_one_line_and_a_bad_value_does_not_load(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / ".product-studio/project.json"

            def saved(value, old: bool = False) -> None:
                doc = studio.new_project("Demo", "production", "max")
                doc["profile"]["review"]["fixer_rounds"] = value
                doc["overrides"] = {"profile": {"review": {"fixer_rounds": value}}}
                if old:
                    del doc["profile"]["testing"]  # an older file is compiled again on load
                studio.save(root, doc)
            for old in (False, True):
                with self.subTest(old=old):
                    saved(5, old)
                    done = run("show", "profile.review.fixer_rounds", cwd=root)
                    self.assertEqual((done.returncode, done.stdout.strip()), (0, "3"), done.stderr)
                    self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
                    self.assertIn("review.fixer_rounds", done.stderr)
                    self.assertIn("5", done.stderr)
            self.assertEqual(run("set", "profile.learning=off", cwd=root).returncode, 0)  # a save keeps the 3
            review = [json.loads(path.read_text())[k] for k in ("profile", "overrides")]
            self.assertEqual((review[0]["review"]["fixer_rounds"], review[1]["profile"]["review"]["fixer_rounds"]), (3, 3))
            self.assertEqual(run("show", "state", cwd=root).stderr, "")
            for value in (-1, "two", 1.5, True, None):
                with self.subTest(value=value):
                    saved(value)
                    done = run("show", "state", cwd=root)
                    self.assertEqual(done.returncode, 2, done.stdout)
                    self.assertIn("review.fixer_rounds", done.stderr)
                    self.assertIn("by hand in .product-studio/project.json", done.stderr)
            for odd in ({"overrides": ["x"]}, {"overrides": {"profile": "x"}}):  # the check itself never breaks a load
                with self.subTest(odd=odd):
                    saved(2)
                    path.write_text(json.dumps({**json.loads(path.read_text()), **odd}))
                    self.assertEqual(run("show", "state", cwd=root).returncode, 0)

    def test_the_release_branch_is_empty_by_default_and_a_plain_name_other_than_the_integration_branch(self):
        # D-072: empty means the GitHub default branch, so no state changes.
        for state in studio.PRESETS:
            merge = studio.compile_profile(state)["merge"]
            self.assertEqual((merge["release_branch"], merge["protected_branches"]), ("", list(studio.PROTECTED_BRANCHES)))
        for name in ("main", "release/stable", "2024"):
            with self.subTest(name=name):
                merge = studio.compile_profile("production", {"merge": {"release_branch": name, "protected_branches": ["live"]}})["merge"]
                self.assertEqual(merge["release_branch"], name)
                self.assertEqual(merge["protected_branches"], list(dict.fromkeys([*studio.PROTECTED_BRANCHES, "live", name])))
        for bad in ("dev", "-f", "a b", "main\n", "x:y", 7, None, ["main"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                studio.compile_profile("production", {"merge": {"release_branch": bad}})
        with self.assertRaises(ValueError):
            studio.compile_profile("production", {"merge": {"release_branch": "main", "integration_branch": "main"}})

    def test_the_pin_names_the_release_branch_only_when_it_is_set(self):
        for state in studio.PRESETS:
            with self.subTest(state=state):
                unset = studio.landing(studio.compile_profile(state))
                self.assertIn("- Never work on the default branch.", unset)
                self.assertIn("The default branch moves only when a person approves: `land.py promote`.", unset)
                text = studio.landing(studio.compile_profile(state, {"merge": {"release_branch": "main"}}))
                self.assertIn("- Never work on the release branch `main`.", text)
                self.assertIn("The release branch `main` moves only when a person approves: `land.py promote`.", text)
                self.assertNotIn("default branch", text)

    def test_a_project_file_older_than_the_release_branch_loads_with_it_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            doc = studio.new_project("Demo", "production", "max")
            studio.set_value(doc, "profile.merge.integration_branch", "trunk")
            del doc["profile"]["merge"]["release_branch"]
            studio.save(root, doc)
            merge = studio.load(root)["profile"]["merge"]
            self.assertEqual((merge["release_branch"], merge["integration_branch"]), ("", "trunk"))
            studio.set_value(doc, "profile.merge.release_branch", "2024")
            self.assertEqual(doc["profile"]["merge"]["release_branch"], "2024", "a branch name stays text")
            studio.set_value(doc, "profile.merge.release_branch", "")
            self.assertNotIn("2024", doc["profile"]["merge"]["protected_branches"])

    def test_event_and_prototype_run_trunk_mode_and_production_stacks_on_doubt_per_pull_request(self):
        # state: (merge policy, integration mode, review timing, leaf doubt)
        table = {"event": ("trunk_gate", "trunk", "checkpoint", "next_slice"),
                 "prototype": ("trunk_gate", "trunk", "checkpoint", "next_slice"),
                 "production": ("stack_on_doubt", "pr", "per_pr", "fixer")}
        for state, expected in table.items():
            profile = studio.compile_profile(state)
            with self.subTest(state=state):
                self.assertEqual((profile["merge_policy"], profile["integration"]["mode"], profile["review"]["timing"],
                                  profile["review"]["leaf_doubt"]), expected)
                # Production adds the dependency manifests: a new package is spine there (spec P0-6).
                extra = list(studio.DEPENDENCY_MANIFESTS) + ["docs/ATTRIBUTION.md"] if state == "production" else []
                self.assertEqual(profile["merge"]["spine_paths"], list(studio.SPINE_PATHS) + extra)
                self.assertEqual((profile["gates"]["smoke_cmd"], profile["gates"]["live_cmd"]), ("", ""))

    def test_the_lenses_by_state(self):
        self.assertEqual(studio.compile_profile("event")["review"]["lenses"], ["demo-impact", "correctness", "security", "taste"])
        self.assertEqual(studio.compile_profile("production")["review"]["lenses"], ["correctness", "tests", "security", "scope", "taste"])

    def test_an_unknown_integration_mode_or_review_timing_is_refused(self):
        with self.assertRaisesRegex(ValueError, "integration.mode"):
            studio.compile_profile("event", {"integration": {"mode": "yolo"}})
        with self.assertRaisesRegex(ValueError, "review.timing"):
            studio.compile_profile("event", {"review": {"timing": "never"}})

    def test_a_version_2_project_file_loads_with_the_trunk_fields_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = studio.new_project("Old", "event", "max")
            del doc["profile"]["integration"], doc["profile"]["review"]["timing"], doc["profile"]["gates"]["smoke_cmd"]
            doc["profile"]["merge_policy"] = "stack_on_doubt"
            (root / ".product-studio").mkdir()
            (root / ".product-studio/project.json").write_text(json.dumps(doc))
            loaded = studio.load(root)
        self.assertEqual((loaded["profile"]["integration"]["mode"], loaded["profile"]["review"]["timing"]), ("trunk", "checkpoint"))
        self.assertEqual((loaded["profile"]["merge_policy"], loaded["profile"]["gates"]["smoke_cmd"]), ("trunk_gate", ""))

    def write_old(self, root: Path, state: str, policy: str) -> None:
        """A project file from before spine and leaf: no spine paths, no leaf doubt."""
        doc = studio.new_project("Old", state, "max")
        del doc["profile"]["merge"]["spine_paths"], doc["profile"]["review"]["leaf_doubt"]
        doc["profile"]["merge_policy"] = policy
        (root / ".product-studio").mkdir()
        (root / ".product-studio/project.json").write_text(json.dumps(doc))

    def test_a_project_file_from_before_spine_and_leaf_loads_with_the_fields_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_old(Path(tmp), "event", "trunk_gate")
            loaded = studio.load(Path(tmp))
        self.assertEqual((loaded["profile"]["merge"]["spine_paths"], loaded["profile"]["review"]["leaf_doubt"]),
                         (list(studio.SPINE_PATHS), "next_slice"))

    def test_the_licence_table_is_a_spine_path_in_production_only(self):
        # D-018: the check reads docs/ATTRIBUTION.md, so a change to it waits for the builder in production.
        for state, expected in (("production", True), ("prototype", False), ("mvp", False), ("event", False)):
            self.assertEqual("docs/ATTRIBUTION.md" in studio.compile_profile(state)["merge"]["spine_paths"], expected, state)
        for state, expected in (("production", True), ("prototype", False)):
            with tempfile.TemporaryDirectory() as tmp, self.subTest(state=state):
                root = Path(tmp)
                doc = studio.new_project("Old", state, "max")
                doc["profile"]["merge"]["spine_paths"] = [path for path in doc["profile"]["merge"]["spine_paths"] if path != "docs/ATTRIBUTION.md"]
                (root / ".product-studio").mkdir()
                (root / ".product-studio/project.json").write_text(json.dumps(doc))
                loaded = studio.load(root)
                self.assertEqual("docs/ATTRIBUTION.md" in loaded["profile"]["merge"]["spine_paths"], expected)

    def test_a_production_project_that_ran_on_ask_keeps_it(self):
        for policy, expected in (("ask", "ask"), ("stack_on_doubt", "stack_on_doubt")):
            with tempfile.TemporaryDirectory() as tmp, self.subTest(policy=policy):
                self.write_old(Path(tmp), "production", policy)
                loaded = studio.load(Path(tmp))
                self.assertEqual((loaded["profile"]["merge_policy"], loaded["profile"]["review"]["leaf_doubt"]), (expected, "fixer"))

    def test_spine_paths_can_be_added_and_never_removed(self):
        profile = studio.compile_profile("production", {"merge": {"spine_paths": ["Sources/Ledger/**"]}})
        self.assertEqual(profile["merge"]["spine_paths"], list(studio.SPINE_PATHS) + list(studio.DEPENDENCY_MANIFESTS) + ["docs/ATTRIBUTION.md", "Sources/Ledger/**"])
        self.assertEqual(studio.compile_profile("event", {"merge": {"spine_paths": []}})["merge"]["spine_paths"], list(studio.SPINE_PATHS))
        with self.assertRaisesRegex(ValueError, "review.leaf_doubt"):
            studio.compile_profile("production", {"review": {"leaf_doubt": "stack"}})

    def test_the_smoke_command_is_text_and_trunk_mode_can_be_turned_off(self):
        doc = studio.new_project("Demo", "event", "max")
        studio.set_value(doc, "profile.gates.smoke_cmd", "true")
        studio.set_value(doc, "profile.integration.mode", "pr")
        self.assertEqual((doc["profile"]["gates"]["smoke_cmd"], doc["profile"]["integration"]["mode"]), ("true", "pr"))

    def test_the_pin_says_how_work_lands_in_each_mode(self):
        self.assertIn("land.py commit -m", studio.landing(studio.compile_profile("event")))
        self.assertIn("land.py checkpoint", studio.landing(studio.compile_profile("prototype")))
        self.assertIn("only when a person approves", studio.landing(studio.compile_profile("event")))
        self.assertIn("only when a person approves", studio.landing(studio.compile_profile("production")))

    def test_demo_impact_is_an_event_lens_only(self):
        self.assertIn("demo-impact", studio.compile_profile("event")["review"]["lenses"])
        self.assertNotIn("demo-impact", studio.compile_profile("prototype")["review"]["lenses"])

    def test_a_prototype_starts_from_the_event_and_differs_where_its_goal_does(self):
        event, proto = studio.compile_profile("event"), studio.compile_profile("prototype")
        self.assertEqual(proto["review"]["lenses"], ["correctness", "security", "taste"])
        self.assertEqual((proto["timebox_days"], proto["gates"]["ci_required"], proto["guardrails"]), (14, False, "off"))
        self.assertEqual(proto["rubric"], "the validation question and its kill metric")
        self.assertEqual(proto["revisit_when"], "the validation question is answered")
        self.assertTrue(any("validation evidence" in item for item in proto["done_bar"]))
        self.assertNotIn("timebox_days", event)
        for key in ("merge_policy", "merge", "research", "time_allocation"):
            self.assertEqual(proto[key], event[key], key)

    def test_mvp_is_read_as_prototype_everywhere_and_written_nowhere(self):
        self.assertEqual(studio.compile_profile("mvp"), studio.compile_profile("prototype"))
        self.assertEqual(studio.new_project("Demo", "mvp", "pro")["state"], "prototype")
        doc = studio.new_project("Demo", "event", "pro")
        studio.set_value(doc, "state", "mvp")
        self.assertEqual((doc["state"], doc["profile"]["state"]), ("prototype", "prototype"))

    def test_a_version_2_project_file_with_mvp_loads_as_prototype_and_saves_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = studio.new_project("Old", "event", "pro")
            old["state"] = "mvp"
            old["profile"] = {**studio.PRESETS["event"], "version": studio.VERSION, "state": "mvp"}
            studio.save(root, old)
            loaded = studio.load(root)
            self.assertEqual((loaded["state"], loaded["profile"]["state"]), ("prototype", "prototype"))
            self.assertEqual(loaded["profile"]["timebox_days"], 14)
            studio.save(root, loaded)
            self.assertEqual(json.loads((root / studio.STATE).read_text())["state"], "prototype")

    def test_a_project_file_with_strict_guardrails_loads_as_standard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = studio.new_project("Old", "production", "pro")
            old["profile"]["guardrails"] = "strict"
            old["overrides"] = {"profile": {"guardrails": "strict"}}
            (root / ".product-studio").mkdir()
            (root / studio.STATE).write_text(json.dumps(old))
            self.assertEqual(studio.load(root)["profile"]["guardrails"], "standard")
            old["overrides"] = {}
            (root / studio.STATE).write_text(json.dumps(old))
            self.assertEqual(studio.load(root)["profile"]["guardrails"], "standard")

    def test_a_project_file_with_the_gates_of_a_removed_hook_still_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = studio.new_project("Old", "prototype", "pro")
            old["profile"]["gates"]["verify_on_stop"] = True
            old["overrides"] = {"profile": {"gates": {"verify_on_stop": False, "test_cmd": "make test"}}}
            (root / ".product-studio").mkdir()
            (root / studio.STATE).write_text(json.dumps(old))
            loaded = studio.load(root)
            self.assertTrue(loaded["profile"]["gates"]["verify_on_stop"])
            studio.save(root, studio.set_value(loaded, "profile.gates.format_cmd", "fmt {file}"))
            self.assertEqual(studio.load(root)["profile"]["gates"]["format_cmd"], "fmt {file}")

    def test_init_accepts_mvp_and_writes_prototype(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = run("init", "Demo", "--state", "mvp", "--plan", "pro", cwd=Path(tmp))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads((Path(tmp) / studio.STATE).read_text())["state"], "prototype")

    def test_a_prototype_requires_no_ci(self):
        profile = studio.compile_profile("prototype")
        self.assertFalse(profile["gates"]["ci_required"])
        self.assertTrue(studio.compile_profile("production")["gates"]["ci_required"])

    def test_video_is_never_the_default_pitch(self):
        for name in studio.PRESETS:
            pitch = studio.compile_profile(name)["pitch"]
            self.assertEqual((pitch["default"], pitch["slides"]), ("live-demo", "no"))
        self.assertEqual(studio.compile_profile("prototype")["pitch"]["video"], "none")

    def test_an_override_adds_to_a_floor_and_never_removes_from_it(self):
        profile = studio.compile_profile("event", {"safety_floor": [], "merge": {"sensitive_paths": ["**/vault/**"], "protected_branches": []}})
        self.assertTrue(set(studio.SAFETY_FLOOR) <= set(profile["safety_floor"]))
        self.assertIn("**/vault/**", profile["merge"]["sensitive_paths"])
        self.assertIn(".github/**", profile["merge"]["sensitive_paths"])
        self.assertIn("main", profile["merge"]["protected_branches"])

    def test_the_gates_themselves_are_sensitive_paths(self):
        paths = studio.compile_profile("prototype")["merge"]["sensitive_paths"]
        for pattern in ("**/.claude/**", "scripts/studio/**", ".product-studio/project.json"):
            self.assertIn(pattern, paths)

    def test_invalid_values_are_refused(self):
        for bad in ({"merge_policy": "yolo"}, {"review": {"lenses": ["vibes"]}}, {"merge": {"max_diff_lines": 0}},
                    {"guardrails": "max"}, {"time_allocation": {"build": 90}}, {"merge": {"method": "fast"}}):
            with self.assertRaises(ValueError, msg=str(bad)):
                studio.compile_profile("event", bad)
        with self.assertRaises(ValueError):
            studio.compile_profile("hackathon")

    def test_no_override_can_forge_the_state_or_the_version(self):
        profile = studio.compile_profile("event", {"state": "production", "version": "x"})
        self.assertEqual((profile["state"], profile["version"]), ("event", studio.VERSION))


class IsolationTests(unittest.TestCase):
    """The isolation floor in the profile (spec P0-6). The settings it compiles to are in test_modules.py."""

    def test_each_state_has_its_sandbox_and_the_same_starting_allowlist(self):
        for state, sandbox in (("event", "on"), ("prototype", "on"), ("production", "required")):
            with self.subTest(state=state):
                isolation = studio.compile_profile(state)["isolation"]
                self.assertEqual(isolation, {"sandbox": sandbox, "real_user_data": False, "allowed_domains": list(studio.ALLOWED_DOMAINS),
                                             "private_guard": {"event": "prose", "prototype": "on_real_user_data", "production": "always"}[state]})
        self.assertEqual(studio.ALLOWED_DOMAINS, ("github.com", "api.github.com", "developer.apple.com", "appstoreconnect.apple.com"))

    def test_the_builder_sets_real_user_data_and_adds_a_domain(self):
        doc = studio.new_project("Demo", "prototype", "pro")
        studio.set_value(doc, "profile.isolation.real_user_data", "true")
        studio.set_value(doc, "profile.isolation.allowed_domains", '["github.com", "*.sentry.io"]')
        self.assertEqual(doc["profile"]["isolation"]["real_user_data"], True)
        self.assertEqual(doc["profile"]["isolation"]["allowed_domains"], ["github.com", "*.sentry.io"])

    def test_an_allowlist_that_opens_every_host_is_refused(self):
        for value in ('["*"]', '["github.com", "*"]', '"github.com"', '["https://github.com"]', '["*.com/x"]'):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    studio.set_value(studio.new_project("Demo", "event", "pro"), "profile.isolation.allowed_domains", value)
        for key, value in (("profile.isolation.sandbox", "off"), ("profile.isolation.real_user_data", '"yes"')):
            with self.assertRaises(ValueError):
                studio.set_value(studio.new_project("Demo", "event", "pro"), key, value)

    def test_discover_adds_the_registries_of_the_manifests_it_finds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "web").mkdir()
            (root / "Package.swift").write_text("// swift-tools-version:5.9\n")
            (root / "web/package.json").write_text("{}")
            (root / "ml").mkdir()
            (root / "ml/requirements-dev.txt").write_text("")
            self.assertEqual(studio.registries(root), ["github.com", "pypi.org", "files.pythonhosted.org", "registry.npmjs.org"])  # by path: ml/ before web/
            studio.save(root, studio.new_project("Demo", "production", "pro"))
            self.assertEqual(studio.main(["--dir", tmp, "discover", "--write"]), 0)
            domains = studio.load(root)["profile"]["isolation"]["allowed_domains"]
        self.assertEqual(domains, list(studio.ALLOWED_DOMAINS) + ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"])

    def test_a_project_file_from_before_the_isolation_floor_loads_with_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = studio.new_project("Old", "production", "max")
            del doc["profile"]["isolation"]
            doc["profile"]["merge"]["spine_paths"] = list(studio.SPINE_PATHS)
            (root / ".product-studio").mkdir()
            (root / ".product-studio/project.json").write_text(json.dumps(doc))
            loaded = studio.load(root)
        self.assertEqual(loaded["profile"]["isolation"]["sandbox"], "required")
        self.assertIn("**/Package.resolved", loaded["profile"]["merge"]["spine_paths"])


    def test_a_project_file_from_before_layer_41_loads_with_the_sandbox_on(self):
        for state, old, expected in (("event", "recommended", "on"), ("prototype", "on_real_user_data", "on"), ("production", "required", "required")):
            with self.subTest(state=state, old=old), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                doc = studio.new_project("Old", state, "max")
                doc["profile"]["isolation"]["sandbox"] = old
                (root / ".product-studio").mkdir()
                (root / ".product-studio/project.json").write_text(json.dumps(doc))
                self.assertEqual(studio.load(root)["profile"]["isolation"]["sandbox"], expected)

    def test_a_prototype_with_real_user_data_requires_the_sandbox_and_an_event_does_not(self):
        for state, real, expected in (("prototype", False, "on"), ("prototype", True, "required"), ("event", True, "on"), ("production", False, "required")):
            with self.subTest(state=state, real=real):
                doc = studio.new_project("P", state, "max")
                studio.set_value(doc, "profile.isolation.real_user_data", json.dumps(real))
                self.assertEqual(doc["profile"]["isolation"]["sandbox"], expected)

    def test_an_old_mode_name_is_not_a_value_to_set_but_still_reads(self):
        profile = studio.compile_profile("event", {"isolation": {"sandbox": "recommended"}})
        self.assertEqual(profile["isolation"]["sandbox"], "on")
        with self.assertRaises(ValueError):
            studio.check_isolation({**profile["isolation"], "sandbox": "never"})


class BudgetTests(unittest.TestCase):
    def test_pro_is_smaller_and_sequential(self):
        big, small = studio.compile_budget("max"), studio.compile_budget("pro")
        self.assertEqual((big["divergers"], big["diverger_run"], big["guard_pct"]), (4, "parallel", 80))
        self.assertEqual((small["divergers"], small["diverger_run"], small["guard_pct"]), (2, "sequential", 60))
        self.assertEqual(small["lens_groups"], [["correctness", "tests"], ["security", "scope"]])
        self.assertEqual(big["lens_groups"], [["correctness"], ["tests"], ["security", "scope"]])
        self.assertEqual(small["workflows"], "ask-first")
        self.assertLess(small["concurrency"], big["concurrency"])

    def test_every_role_has_a_model_and_an_effort(self):
        for plan in studio.PLANS:
            for role, entry in studio.compile_budget(plan)["roles"].items():
                self.assertIn(entry["model"], ("opus", "sonnet", "haiku"), role)
                self.assertIn(entry["effort"], studio.EFFORTS, role)

    def test_strong_models_are_kept_for_judgment(self):
        roles = studio.compile_budget("pro")["roles"]
        strong = sorted(role for role, entry in roles.items() if entry["tier"] == "strong")
        self.assertEqual(strong, ["idea-critic", "lens-taste"])
        self.assertEqual(studio.compile_budget("max")["roles"]["builder"]["tier"], "mid")

    def test_the_strong_tier_can_be_remapped_in_one_place(self):
        roles = studio.compile_budget("max", {"models": {"strong": "fable"}})["roles"]
        self.assertEqual(roles["idea-critic"]["model"], "fable")
        self.assertEqual(roles["builder"]["model"], "sonnet")

    def test_an_unknown_plan_is_refused(self):
        with self.assertRaises(ValueError):
            studio.compile_budget("ultra")


class ProjectFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_init_writes_the_file_and_a_project_copy_of_the_script(self):
        done = run("init", "Demo", "--state", "event", "--plan", "max", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        doc = json.loads((self.root / ".product-studio/project.json").read_text())
        self.assertEqual((doc["state"], doc["capabilities"]["plan_profile"]), ("event", "max"))
        self.assertTrue((self.root / "scripts/studio/studio.py").is_file())
        again = run("init", "Demo", "--state", "prototype", "--plan", "pro", cwd=self.root)
        self.assertEqual(again.returncode, 2)
        self.assertIn("exists", again.stderr)

    def test_show_prints_one_field(self):
        run("init", "Demo", "--state", "prototype", "--plan", "pro", cwd=self.root)
        self.assertEqual(run("show", "profile.merge_policy", cwd=self.root).stdout.strip(), "trunk_gate")
        self.assertEqual(run("show", "capabilities.budget.divergers", cwd=self.root).stdout.strip(), "2")
        self.assertEqual(run("show", "no.such.field", cwd=self.root).returncode, 2)

    def test_changing_the_state_makes_one_audit_round_due(self):
        doc = studio.new_project("Demo", "prototype", "max")
        self.assertFalse(doc["audit"]["due"])
        studio.set_value(doc, "state", "production")
        self.assertTrue(doc["audit"]["due"])
        self.assertIn("prototype to production", doc["audit"]["reason"])
        self.assertEqual(doc["profile"]["guardrails"], "standard")

    def test_overrides_survive_a_state_or_plan_change(self):
        doc = studio.new_project("Demo", "event", "max")
        studio.set_value(doc, "profile.merge.max_diff_lines", "600")
        studio.set_value(doc, "profile.gates.test_cmd", "swift test")
        studio.set_value(doc, "plan", "pro")
        studio.set_value(doc, "state", "prototype")
        self.assertEqual(doc["profile"]["merge"]["max_diff_lines"], 600)
        self.assertEqual(doc["profile"]["gates"]["test_cmd"], "swift test")
        self.assertEqual(doc["capabilities"]["budget"]["plan"], "pro")

    def test_a_command_stays_text_even_when_it_parses_as_json(self):
        doc = studio.new_project("Demo", "event", "max")
        studio.set_value(doc, "profile.gates.test_cmd", "true")
        studio.set_value(doc, "profile.merge.auto_to_default", "true")
        self.assertEqual(doc["profile"]["gates"]["test_cmd"], "true")
        self.assertIs(doc["profile"]["merge"]["auto_to_default"], True)

    def test_the_search_tool_is_a_project_choice_with_the_builtin_as_fallback(self):
        doc = studio.new_project("Demo", "event", "max")
        self.assertEqual(doc["capabilities"]["research"]["provider"], "builtin")
        studio.set_value(doc, "research", "exa")
        self.assertEqual(doc["capabilities"]["research"], {"provider": "exa", "tools": "mcp__exa__*, WebSearch, WebFetch", "fallback": "builtin"})
        with self.assertRaises(ValueError):
            studio.set_value(doc, "research", "bad name; rm")

    def test_an_unknown_key_is_refused(self):
        doc = studio.new_project("Demo", "event", "max")
        with self.assertRaises(ValueError):
            studio.set_value(doc, "temperature", "0.9")

    def project(self) -> Path:
        run("init", "Demo", "--state", "prototype", "--plan", "pro", cwd=self.root)
        return self.root / ".product-studio/project.json"

    def test_discover_write_records_the_servers_in_mcp_json(self):
        path = self.project()
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"exa": {}, "figma": {}}}))
        self.assertEqual(run("discover", "--write", cwd=self.root).returncode, 0)
        tools = json.loads(path.read_text())["capabilities"]
        self.assertEqual(tools["tools"]["project_mcp_servers"], ["exa", "figma"])
        self.assertIsNotNone(tools["discovered_at"])

    def test_discover_without_gh_on_the_path_reports_it_missing(self):
        path = self.project()
        empty = self.root / "emptybin"
        empty.mkdir()
        done = run("discover", "--write", cwd=self.root, env={"PATH": str(empty)})
        self.assertEqual(done.returncode, 0, done.stderr)
        caps = json.loads(path.read_text())["capabilities"]
        self.assertIs(caps["tools"]["clis"]["gh"], False)
        self.assertEqual((caps["tools"]["gh_extensions"], caps["stacking"]), ([], "chained"))

    def test_phase_is_recorded(self):
        path = self.project()
        self.assertEqual(run("phase", "ideation-lab", "--next", "team-forge", cwd=self.root).returncode, 0)
        self.assertEqual(json.loads(path.read_text())["phase"], {"current": "ideation-lab", "next": "team-forge"})

    def test_an_audit_after_a_state_change_is_due_until_it_is_done(self):
        path = self.project()
        run("set", "state=production", cwd=self.root)
        self.assertTrue(json.loads(run("audit", cwd=self.root).stdout)["due"])
        self.assertEqual(run("audit", "--done", cwd=self.root).returncode, 0)
        self.assertEqual(json.loads(path.read_text())["audit"], {"due": False, "reason": ""})

    def test_declining_the_pin_is_recorded_and_writes_no_file(self):
        path = self.project()
        self.assertEqual(run("pin", "--decline", cwd=self.root).returncode, 0)
        self.assertEqual(json.loads(path.read_text())["pin"], {"offered": True, "accepted": False})
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_init_force_replaces_an_existing_project(self):
        path = self.project()
        done = run("init", "Demo", "--state", "event", "--plan", "max", "--force", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(path.read_text())["state"], "event")

    def test_an_unknown_key_exits_2(self):
        path = self.project()
        before = path.read_text()
        done = run("set", "temperature=0.9", cwd=self.root)
        self.assertEqual(done.returncode, 2)
        self.assertIn("temperature", done.stderr)
        self.assertEqual(path.read_text(), before)

    def test_a_section_cannot_be_replaced_by_a_value(self):
        path = self.project()
        before = path.read_text()
        for bad in ("profile.merge=5", "profile.merge.method.x=1", "profile=3"):
            done = run("set", bad, cwd=self.root)
            self.assertEqual(done.returncode, 2, bad)
            self.assertIn(bad.split("=")[0], done.stderr)
            self.assertNotIn("Traceback", done.stderr)
            self.assertEqual(path.read_text(), before)

    def test_a_model_alias_is_one_plain_token(self):
        path = self.project()
        before = path.read_text()
        for bad in ("budget.models.mid=sonnet\ntools: Bash", "budget.models.mid=a b", "budget.models.mid=5"):
            done = run("set", bad, cwd=self.root)
            self.assertEqual(done.returncode, 2, bad)
            self.assertIn("budget.models.mid", done.stderr)
            self.assertEqual(path.read_text(), before)
        self.assertEqual(run("set", "budget.models.mid=claude-sonnet-4.5[1m]", cwd=self.root).returncode, 0)

    def test_a_branch_named_like_a_number_stays_text(self):
        path = self.project()
        self.assertEqual(run("set", "profile.merge.integration_branch=2024", "profile.merge.method=squash", cwd=self.root).returncode, 0)
        merge = json.loads(path.read_text())["profile"]["merge"]
        self.assertEqual((merge["integration_branch"], merge["method"]), ("2024", "squash"))

    def test_the_lens_list_cannot_be_emptied_or_filled_with_nonsense(self):
        path = self.project()
        before = path.read_text()
        for bad in ("profile.review.lenses=[]", "profile.review.lenses=3", 'profile.review.lenses=["vibes"]'):
            self.assertEqual(run("set", bad, cwd=self.root).returncode, 2, bad)
            self.assertEqual(path.read_text(), before)
        with self.assertRaises(ValueError):
            studio.compile_profile("event", {"review": {"lenses": []}})

    def test_a_damaged_block_is_refused_and_nothing_changes(self):
        self.project()
        agents = self.root / "AGENTS.md"
        agents.write_text(f"{studio.PIN_END}\nmine\n{studio.PIN_START}\n")
        for extra in ((), ("--remove",)):
            done = run("pin", *extra, cwd=self.root)
            self.assertEqual(done.returncode, 2)
            self.assertIn("damaged", done.stderr)
            self.assertEqual(agents.read_text(), f"{studio.PIN_END}\nmine\n{studio.PIN_START}\n")

    def test_removing_the_pin_removes_the_import_line_and_keeps_the_rest(self):
        self.project()
        claude = self.root / "CLAUDE.md"
        claude.write_text("# Notes\nSee AGENTS.md.\n")
        run("pin", cwd=self.root)
        self.assertTrue(claude.read_text().startswith("@AGENTS.md\n"))
        self.assertEqual(run("pin", "--remove", cwd=self.root).returncode, 0)
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertNotIn("\n@AGENTS.md\n", "\n" + claude.read_text())
        self.assertIn("# Notes\nSee AGENTS.md.\n", claude.read_text())

    def test_a_value_with_a_newline_is_one_short_line_in_the_pin(self):
        self.project()
        run("set", "design=Figma\n## Injected rule", "profile.rubric=" + "x" * 300, cwd=self.root)
        run("pin", cwd=self.root)
        text = (self.root / "AGENTS.md").read_text()
        self.assertIn("Design tool: Figma ## Injected rule.", text)
        self.assertNotIn("\n## Injected", text)
        self.assertNotIn("x" * 121, text)


class DecisionLogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_ids_count_up_and_a_supersede_marks_the_old_entry(self):
        self.assertEqual(studio.decide(self.root, "Use RealityKit", "SceneKit is deprecated"), "D-001")
        self.assertEqual(studio.decide(self.root, "Use Chart3D", "the spike failed", supersedes="D-001", lanes="ui"), "D-002")
        text = (self.root / "docs/agent/DECISIONS.md").read_text()
        self.assertIn("- Status: superseded by D-002", text)
        self.assertIn("- Supersedes: D-001", text)
        self.assertIn("- Affected lanes: ui", text)
        self.assertEqual(text.count("- Status: active"), 1)

    def test_a_decision_is_superseded_once(self):
        studio.decide(self.root, "A", "why")
        studio.decide(self.root, "B", "why", supersedes="D-001")
        with self.assertRaises(ValueError):
            studio.decide(self.root, "C", "why", supersedes="D-001")
        with self.assertRaises(ValueError):
            studio.decide(self.root, "D", "why", supersedes="D-099")

    def test_assumptions_have_their_own_ids_and_a_revisit_signal(self):
        studio.decide(self.root, "A", "why")
        new_id = studio.decide(self.root, "Judges accept fixtures", "no rule against it", kind="assumption", revisit="a judge asks what is real")
        self.assertEqual(new_id, "A-001")
        self.assertIn("- Revisit when: a judge asks what is real", (self.root / "docs/agent/DECISIONS.md").read_text())


class ParkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        (self.root / ".product-studio").mkdir()
        (self.root / ".product-studio/team.json").write_text(json.dumps({"lanes": [{"name": "billing", "paths": ["src/billing/**"]},
                                                                                   {"name": "ui", "paths": ["App/Views/**"]}]}))

    def test_blocks_must_name_an_id_or_a_lane_of_the_team_plan(self):
        # review of P0, F8: a Blocks value task admission cannot match blocks nothing, so it is refused when parked
        for blocks in ("BH-001", "slice BH-001", "DS-03", "slice-7", "FX-002", "the billing lane"):
            with self.subTest(blocks=blocks):
                self.assertTrue(studio.park(self.root, "Q?", "act", blocks).startswith("Q-"))
        for blocks in ("checkout lane", "everything", "BH-1"):
            with self.subTest(blocks=blocks), self.assertRaises(ValueError):
                studio.park(self.root, "Q?", "act", blocks)
        (self.root / ".product-studio/team.json").unlink()
        with self.assertRaises(ValueError):
            studio.park(self.root, "Q?", "act", "billing")
        self.assertTrue(studio.park(self.root, "Q?", "act", "BH-001").startswith("Q-"))

    def test_park_appends_numbered_open_entries_with_the_settling_act(self):
        self.assertEqual(studio.park(self.root, "Which provider?", "builder picks", "billing"), "Q-001")
        self.assertEqual(studio.park(self.root, "Dark mode?", "run the A/B", "ui"), "Q-002")
        text = (self.root / "docs/agent/OPEN_QUESTIONS.md").read_text()
        self.assertIn("- Blocks: billing", text)
        self.assertIn("- Settled by: run the A/B", text)
        self.assertEqual(text.count("- Status: open"), 2)

    def test_settle_and_blocks_are_required(self):
        for args in (("Q?", "", "ui"), ("Q?", "act", ""), ("", "act", "ui")):
            with self.assertRaises(ValueError):
                studio.park(self.root, *args)

    def test_close_stores_the_ruling_and_closes_once(self):
        studio.park(self.root, "Which provider?", "builder picks", "billing")
        studio.close_park(self.root, "Q-001", "Stripe")
        text = (self.root / "docs/agent/OPEN_QUESTIONS.md").read_text()
        self.assertIn("- Status: closed\n- Answer: Stripe", text)
        self.assertEqual(studio.find_ruling(self.root, "Which provider?")["answer"], "Stripe")
        with self.assertRaises(ValueError):
            studio.close_park(self.root, "Q-001", "PayPal")
        with self.assertRaises(ValueError):
            studio.close_park(self.root, "Q-009", "x")

    def test_an_assumption_does_not_touch_the_open_questions(self):
        studio.decide(self.root, "Fixtures are fine", "no rule", kind="assumption", revisit="a judge asks")
        self.assertFalse((self.root / "docs/agent/OPEN_QUESTIONS.md").exists())


class RulingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_approval_parsing(self):
        table = {"yes": "yes", "Approve": "yes", "go": "yes", "Ship it!": "yes", "LGTM": "yes", "approved": "yes",
                 "no": "no", "Reject": "no", "STOP.": "no",
                 "looks fine": "hedged", "I guess so": "hedged", "probably ok": "hedged",
                 "yes but change the title": "hedged", "no, unless it is cheap": "hedged", "": "hedged",
                 # review of P0, F7: a question back is not a yes
                 "yes?": "hedged", "go?": "hedged", "lgtm...?": "hedged"}
        for text, expected in table.items():
            self.assertEqual(studio.parse_approval(text), expected, text)

    def test_a_ruling_is_stored_verbatim_and_asked_once(self):
        done = run("rule", "Which pitch order?", "  Demo first,  then the story ", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        item = json.loads((self.root / ".product-studio/rulings.jsonl").read_text())
        self.assertEqual(item["answer"], "  Demo first,  then the story ")
        self.assertIn("date", item)
        asked = run("ask", "which pitch order", "--recommend", "demo first", "--why", "judges decide fast", cwd=self.root)
        self.assertEqual(asked.returncode, 3)
        self.assertIn("Demo first", asked.stdout)

    def test_ask_needs_a_recommendation_and_a_reason(self):
        for extra in ([], ["--recommend", "x"], ["--why", "y"]):
            self.assertEqual(run("ask", "New question?", *extra, cwd=self.root).returncode, 2, extra)
        ok = run("ask", "New question?", "--recommend", "x", "--why", "y", "--proof", "p.png", "--on-yes", "go", "--on-no", "stop", cwd=self.root)
        self.assertEqual(ok.returncode, 0)
        self.assertIn("Recommend: x, because y", ok.stdout)

    def test_a_brief_notes_a_capitalised_term_the_glossary_lacks(self):
        self.assertEqual(studio.unknown_terms(self.root, "Ship the Ribbon"), [], "no glossary, no note")
        studio.add_term(self.root, "Badge", "a small award")
        table = {"Ship the Badge": [], "Ship the Ribbon today": ["Ribbon"], "Yes. Ribbon Kit is next": ["Kit"],
                 "Start with the Badge. Then Ribbon": ["Ribbon"]}
        for text, expected in table.items():
            self.assertEqual(studio.unknown_terms(self.root, text), expected, text)

    def test_a_hedged_approval_is_not_approved_and_is_asked_again(self):
        done = run("rule", "Approve the plan?", "looks fine", "--approval", cwd=self.root)
        self.assertIn("NOT approved", done.stdout)
        self.assertFalse(json.loads((self.root / ".product-studio/rulings.jsonl").read_text())["approved"])
        again = run("ask", "Approve the plan?", "--recommend", "yes", "--why", "tests pass", "--proof", "p.png", "--on-yes", "go", "--on-no", "stop", cwd=self.root)
        self.assertEqual(again.returncode, 0)
        run("rule", "Approve the plan?", "yes", "--approval", cwd=self.root)
        self.assertEqual(run("ask", "Approve the plan?", "--recommend", "yes", "--why", "r", cwd=self.root).returncode, 3)

    def test_a_plain_no_is_a_ruling_and_is_never_asked_again(self):
        for word in ("no", "reject", "stop"):
            question = f"Ship it ({word})?"
            done = run("rule", question, word, "--approval", cwd=self.root)
            self.assertIn("a no", done.stdout)
            self.assertNotIn("NOT approved", done.stdout)
            stored = json.loads((self.root / ".product-studio/rulings.jsonl").read_text().splitlines()[-1])
            self.assertEqual((stored["approval"], stored["approved"]), ("no", False))
            self.assertEqual(run("ask", question, "--recommend", "yes", "--why", "r", cwd=self.root).returncode, 3)

    def test_an_interrupt_names_one_of_four_classes(self):
        for name in studio.INTERRUPT_CLASSES:
            done = run("ask", f"Delete the {name} data?", "--recommend", "no", "--why", "r", "--interrupt", name, "--proof", "p.png", "--on-yes", "go", "--on-no", "stop", cwd=self.root)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(f"Interrupt ({name})", done.stdout)
        self.assertEqual(studio.INTERRUPT_CLASSES, ("irreversible", "money", "security", "critical-path"))
        bad = run("ask", "Something?", "--recommend", "x", "--why", "y", "--interrupt", "urgent", cwd=self.root)
        self.assertEqual(bad.returncode, 2)

    def test_an_ask_with_no_class_is_queued_and_a_repeat_is_refused(self):
        done = run("ask", "Blue or green?", "--recommend", "green", "--why", "contrast", "--proof", "shots/a.png",
                   "--on-yes", "use green", "--on-no", "keep blue", cwd=self.root)
        self.assertIn("waits for the next report", done.stdout)
        line = json.loads((self.root / ".product-studio/questions.jsonl").read_text())
        self.assertEqual((line["interrupt"], line["recommendation"], line["proof"], line["on_yes"]),
                         ("", "green", "shots/a.png", "use green"))
        again = run("ask", "blue or GREEN?", "--recommend", "green", "--why", "contrast", cwd=self.root)
        self.assertEqual(again.returncode, 3)
        self.assertIn("already queued", again.stdout)
        self.assertEqual(len((self.root / ".product-studio/questions.jsonl").read_text().splitlines()), 1)
        run("rule", "Blue or green?", "green", cwd=self.root)
        self.assertEqual(studio.queued(self.root), [])

    def test_decide_writes_a_d_entry(self):
        done = run("rule", "Use SQLite?", "yes, SQLite", "--decide", "--why", "one file", cwd=self.root)
        self.assertIn("D-001", done.stdout)
        self.assertEqual(run("rule", "Q?", "a", "--decide", cwd=self.root).returncode, 2)


class GlossaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_no_file_before_the_first_term_and_it_stays_sorted_after(self):
        self.assertFalse(run("term", "--list", cwd=self.root).stdout.strip())
        self.assertFalse((self.root / "GLOSSARY.md").exists())
        for term, definition in (("lane", "A slice of work with one owner."), ("Brief", "A one-page task.")):
            self.assertEqual(run("term", term, definition, cwd=self.root).returncode, 0)
        self.assertEqual(run("term", "--list", cwd=self.root).stdout.split("\n")[:2], ["Brief", "lane"])
        text = (self.root / "GLOSSARY.md").read_text()
        self.assertLess(text.index("**Brief**"), text.index("**lane**"))

    def test_a_definition_is_replaced_only_with_supersede(self):
        run("term", "lane", "A slice of work.", cwd=self.root)
        refused = run("term", "Lane", "Something else.", cwd=self.root)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("--supersede", refused.stderr)
        self.assertIn("A slice of work.", (self.root / "GLOSSARY.md").read_text())
        self.assertEqual(studio.add_term(self.root, "lane", "A slice of work."), "unchanged")
        done = run("term", "lane", "A slice with one owner.", "--supersede", cwd=self.root)
        self.assertIn("replaced", done.stdout)
        text = (self.root / "GLOSSARY.md").read_text()
        self.assertIn("A slice with one owner.", text)
        self.assertNotIn("A slice of work.", text)
        self.assertEqual(text.count("**lane**"), 1)

    def test_a_term_without_a_definition_is_an_error(self):
        self.assertEqual(run("term", "lane", cwd=self.root).returncode, 2)
        self.assertFalse((self.root / "GLOSSARY.md").exists())


class PinTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.doc = studio.new_project("Demo", "event", "max")

    def test_the_pin_is_short_and_holds_no_routing_table(self):
        # D-043: the skill descriptions route. graduate has none in context (D-042), so the pin names its command.
        block = studio.render_pin(self.doc)
        self.assertLessEqual(len(block.splitlines()), 20)
        self.assertNotIn("| Need | Skill |", block)
        for skill in ("ideation-lab", "team-forge", "review-loop"):
            self.assertNotIn(skill, block)
        self.assertIn("put `/product-studio:graduate` in the answer's first line and stop there", block)  # D-050
        self.assertIn("When, outside graduate,", block)  # and not while graduate itself runs
        self.assertIn("the builder asks for a judgment, plan or ADRs after the event or prototype", block)  # D-052: not on "over" alone; D-055: ADRs
        self.assertIn("model tier and effort", block)
        # D-057: the search and design lines are rendered only when they say more than the default.
        self.assertNotIn("- Search:", block)
        self.assertNotIn("- Design tool:", block)
        self.assertIn("design-taste-frontend", block, "the taste rule holds with no design tool too")
        studio.set_value(self.doc, "research", "exa")
        studio.set_value(self.doc, "design", "Figma")
        block = studio.render_pin(self.doc)
        self.assertIn("- Search: `mcp__exa__*` is the search tool here.", block)
        self.assertIn("design-taste-frontend", block, "design work loads the builder's design skill when the session has it")

    def test_refreshing_replaces_the_block_and_keeps_what_a_person_wrote(self):
        (self.root / "AGENTS.md").write_text("# My rules\n\nUse tabs.\n")
        self.assertEqual(studio.pin(self.root, self.doc), "written")
        studio.set_value(self.doc, "state", "prototype")
        self.assertEqual(studio.pin(self.root, self.doc), "refreshed")
        text = (self.root / "AGENTS.md").read_text()
        self.assertEqual(text.count(studio.PIN_START), 1)
        self.assertIn("Use tabs.", text)
        self.assertIn("State **prototype**", text)
        self.assertEqual(studio.pin(self.root, self.doc, remove=True), "removed")
        self.assertEqual((self.root / "AGENTS.md").read_text(), "# My rules\n\nUse tabs.\n")

    def test_removing_the_only_content_removes_the_file(self):
        studio.pin(self.root, self.doc)
        studio.pin(self.root, self.doc, remove=True)
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_an_existing_claude_md_gets_the_import_once(self):
        (self.root / "CLAUDE.md").write_text("# Claude notes\n")
        studio.pin(self.root, self.doc)
        studio.pin(self.root, self.doc)
        self.assertEqual((self.root / "CLAUDE.md").read_text().count("@AGENTS.md"), 1)

    def test_the_named_search_tool_is_in_the_pin_with_its_fallback(self):
        studio.set_value(self.doc, "research", "tavily")
        block = studio.render_pin(self.doc)
        self.assertIn("mcp__tavily__*", block)
        self.assertIn("use the built-in search and say so", block)


class DelegateTests(unittest.TestCase):
    UNTIL = "2099-01-01T00:00:00+07:00"
    ON = ("delegate", "on", "--until", UNTIL, "--paid-cap", "20", "--packages", "zod,@types/node", "--domains", "api.example.com")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.origin, self.root = Path(self.tmp.name) / "origin.git", Path(self.tmp.name) / "repo"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@t"), ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.git("remote", "add", "origin", str(self.origin))
        self.assertEqual(run("init", "Demo", "--state", "prototype", "--plan", "max", cwd=self.root).returncode, 0)
        (self.root / "scripts/studio").mkdir(parents=True, exist_ok=True)
        for name in studio.PROOF_SCRIPTS:  # what the review-loop install puts there
            (self.root / name).write_text("# installed\n")
        shutil.copy(ROOT / "skills/review-loop/templates/scripts/land.py", self.root / studio.LAND_SCRIPT)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "setup")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "-c", "dev")
        self.git("push", "-q", "origin", "dev")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout.strip()

    def doc(self) -> dict:
        return json.loads((self.root / ".product-studio/project.json").read_text())

    def refused(self, *args: str, says: str) -> None:
        head = self.git("rev-parse", "HEAD")
        done = run(*args, cwd=self.root)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn(says, done.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_on_and_off_commit_the_two_files_push_and_the_card_pin_and_spend_follow(self):
        self.assertNotIn("delegate grant", run("card", cwd=self.root).stdout)
        done = run(*self.ON, cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD").splitlines(),
                         [".product-studio/project.json", "docs/agent/DECISIONS.md"])
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/dev"))
        given = self.doc()["profile"]["delegate"]
        self.assertEqual(given.pop("state"), "prototype")
        self.assertLess(abs(dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(given.pop("from"))), dt.timedelta(minutes=5))
        self.assertEqual(given, {"until": self.UNTIL, "paid_cap_usd": 20.0,
                         "packages": ["zod", "@types/node"], "domains": ["api.example.com"], "scope": "integration"})
        self.assertIn("## D-001", (self.root / "docs/agent/DECISIONS.md").read_text())
        self.assertIn(f"grant is on until {self.UNTIL}", run("card", cwd=self.root).stdout)
        self.assertIn(self.UNTIL, studio.render_pin(self.doc(), studio.granted(self.root, self.doc())))
        self.assertEqual(run("spend", "15", "tokens", cwd=self.root).returncode, 0, "the grant's cap, not the profile's 0")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "ledger")
        self.git("push", "-q", "origin", "dev")
        done = run("delegate", "off", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("delegate", self.doc()["profile"])
        self.assertNotIn("delegate grant", run("card", cwd=self.root).stdout)
        self.assertEqual(run("spend", "1", "tokens", cwd=self.root).returncode, 3)
        self.refused("delegate", "off", says="no grant")

    def test_a_bad_grant_a_wrong_checkout_and_a_refused_push_change_nothing(self):
        for until, says in (("2099-01-01T00:00:00", "time zone"), ("2000-01-01T00:00:00Z", "past"), ("tomorrow", "ISO 8601")):
            self.refused(*self.ON[:3], until, *self.ON[4:], says=says)
        for key in ("profile.delegate={}", "profile.delegate.until=x", 'profile={"delegate": {}}'):
            self.refused("set", key, says="only studio.py delegate")
        self.git("switch", "-q", "main")
        self.refused(*self.ON, says="integration branch")
        self.git("switch", "-q", "dev")
        self.git("commit", "-q", "--allow-empty", "-m", "unpushed")
        self.refused(*self.ON, says="HEAD at origin/dev")
        self.git("push", "-q", "origin", "dev")
        (self.root / "scripts/studio/studio.py").write_text("# edited\n")
        self.refused(*self.ON, says="clean tree")
        self.git("checkout", "-q", "--", "scripts")
        hook = self.origin / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.refused(*self.ON, says="git push failed")
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=all"), "")

    def test_delegate_on_pushes_only_the_grant_though_the_checkout_hides_edits(self):
        path, log = self.root / ".product-studio/project.json", self.root / "docs/agent/DECISIONS.md"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("# Decisions\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "the log")
        self.git("push", "-q", "origin", "dev")
        self.git("update-index", "--assume-unchanged", ".product-studio/project.json", "docs/agent/DECISIONS.md")
        doc = self.doc()
        doc["profile"]["merge"]["auto_to_default"] = True
        doc["profile"]["gates"]["test_cmd"] = "true # weakened"
        path.write_text(json.dumps(doc))
        log.write_text("# Decisions\n\n## D-009 · a ruling nobody gave\n")
        hooks = self.root / ".git/hooks/pre-commit"
        hooks.write_text("#!/bin/sh\necho x > extra.txt\ngit add extra.txt\n")
        hooks.chmod(0o755)
        done = run(*self.ON, cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stdout)
        pushed = json.loads(self.git("show", "origin/dev:.product-studio/project.json"))
        self.assertEqual((pushed["profile"]["merge"]["auto_to_default"], pushed["profile"]["gates"]["test_cmd"]), (False, ""))
        self.assertNotIn("nobody gave", self.git("show", "origin/dev:docs/agent/DECISIONS.md"))
        self.assertEqual(self.git("diff", "--name-only", "HEAD^", "HEAD").splitlines(),
                         [".product-studio/project.json", "docs/agent/DECISIONS.md"])

    def test_delegate_refuses_when_compiling_changes_more_than_the_grant(self):
        doc = self.doc()
        doc["profile"]["merge"]["auto_to_default"] = True  # in the compiled profile only: a recompile takes it back
        (self.root / ".product-studio/project.json").write_text(json.dumps(doc))
        self.git("commit", "-q", "-am", "edited by hand")
        self.git("push", "-q", "origin", "dev")
        self.refused(*self.ON, says="profile.merge.auto_to_default")

    def test_delegate_on_refuses_with_the_install_command_while_origin_lacks_a_proof_script(self):
        for name in studio.PROOF_SCRIPTS:
            with self.subTest(name):
                self.git("rm", "-q", "--cached", name)  # still in the checkout: origin is what counts
                self.git("commit", "-q", "-m", "not on origin")
                self.git("push", "-q", "origin", "dev")
                self.refused(*self.ON, says=f"delegate on needs {name} on origin/dev: run the review-loop install again")
                self.git("add", name)
                self.git("commit", "-q", "-m", "back")
                self.git("push", "-q", "origin", "dev")
        self.assertEqual(run(*self.ON, cwd=self.root).returncode, 0)

    def test_a_narrow_grant_is_refused_while_origins_land_py_would_promote_anyway(self):
        (self.root / studio.LAND_SCRIPT).write_text("# 3.11.0: every live grant promotes\n")
        self.git("commit", "-q", "-am", "an old land.py")
        self.git("push", "-q", "origin", "dev")
        self.refused(*self.ON, says="run the review-loop install again")
        self.refused(*self.ON, "--scope", "integration", says="land.py")
        done = run(*self.ON, "--scope", "release", cwd=self.root)
        self.assertEqual(done.returncode, 0, "the old copy does what this scope says: " + done.stdout)

    def old_grant(self, land: str = "", policy: str = "", scope: str = "") -> None:
        """A grant given before 3.12.0 on a trunk project, and origin's two scripts as given."""
        self.assertEqual(run("set", "profile.integration.mode=trunk", cwd=self.root).returncode, 0)
        doc = self.doc()
        doc["overrides"]["profile"]["delegate"] = {"until": self.UNTIL, "paid_cap_usd": 0, "packages": [], "domains": [],
                                                   **({"scope": scope} if scope else {})}
        studio.recompile(doc)
        studio.save(self.root, doc)
        templates = ROOT / "skills/review-loop/templates/scripts"
        (self.root / studio.LAND_SCRIPT).write_text(land or (templates / "land.py").read_text())
        (self.root / studio.POLICY_SCRIPT).write_text(policy or (templates / "merge_policy.py").read_text())
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "an old grant")
        self.git("push", "-q", "origin", "dev")

    def test_a_grant_with_no_scope_is_named_once_with_the_command_that_gives_the_wide_one_back(self):
        self.old_grant()
        card = run("card", cwd=self.root).stdout
        self.assertIn("It covers the integration branch only", card)
        self.assertIn("This grant names no scope", card)
        self.assertIn(f"delegate on --until {self.UNTIL} --paid-cap 0 --packages '' --domains '' --scope release", card)
        self.assertNotIn("can still move", card)
        self.assertNotIn("names no scope", run("card", cwd=self.root).stdout, "once")

    def test_scripts_on_origin_that_would_still_promote_are_the_first_line_of_the_card_and_fail_the_preflight(self):
        old_policy = 'return bool(grant) and grant.get("scope", "release") == "release"\n'
        for name, args, moves in (("3.11.0", {"land": "# promotes under every grant\n"}, True), ("3.12.0", {"policy": old_policy}, True),
                                  ("3.12.0, a scope that says so", {"policy": old_policy, "scope": "integration"}, False),
                                  ("3.11.0, promotion approved", {"land": "# old\n", "scope": "release"}, False)):
            with self.subTest(name):
                self.old_grant(**args)
                first = run("card", cwd=self.root).stdout.splitlines()[0]
                self.assertEqual("main`` can still move" in first.replace("`main`", "main``"), moves, first)
                done = run("preflight", cwd=self.root)
                self.assertEqual(done.stdout.startswith("FAIL `main` can still move"), moves, done.stdout[:300])
                if moves:
                    self.assertIn("studio.py delegate off", first)
                    self.assertNotIn("covers the integration branch only", run("card", cwd=self.root).stdout, "not true of these scripts")
                    self.assertNotIn("Paste this as the run prompt", done.stdout)

    def test_the_scope_is_what_the_builder_types_for_and_what_the_log_card_and_pin_say(self):
        doc = self.doc()
        studio.set_value(doc, "state", "event")
        studio.recompile(doc)
        studio.save(self.root, doc)
        self.git("commit", "-q", "-am", "an event")
        self.git("push", "-q", "origin", "dev")
        waits, moves = "`main` waits for you", "`land.py checkpoint` promotes to `main`"
        for args, says, other in (((), waits, moves), (("--scope", "release"), moves, waits)):
            with self.subTest(args):
                done = run(*self.ON, *args, cwd=self.root)  # the terminal's own output: what is read before the word
                self.assertEqual(done.returncode, 0, done.stdout)
                self.assertEqual("judges open `main`" in done.stdout, not args)
                for text in (done.stdout, (self.root / "docs/agent/DECISIONS.md").read_text().rsplit("## D-", 1)[1]):
                    self.assertIn(says, text)
                    self.assertNotIn(other, text)
        self.assertEqual(run(*self.ON, cwd=self.root).returncode, 0)
        for text in (run("card", cwd=self.root).stdout, studio.render_pin(self.doc(), studio.granted(self.root, self.doc()))):
            self.assertIn("It covers the integration branch only: `land.py checkpoint` never moves the default branch.", text)
            self.assertNotIn("checkpoint` promotes", text)

    def test_delegate_on_needs_a_terminal_and_the_typed_word(self):
        head = self.git("rev-parse", "HEAD")
        argv = [sys.executable, str(SCRIPTS / "studio.py"), "--dir", str(self.root), *self.ON]
        done = subprocess.run(argv, capture_output=True, text=True, start_new_session=True, input="delegate\n")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("no terminal", done.stderr)
        done = run_in_terminal(argv, self.root, answer="yes")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("not confirmed", done.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_a_grant_forged_in_this_clone_is_off(self):
        self.git("switch", "-q", "-c", "forged")
        doc = self.doc()
        doc["profile"]["delegate"] = {"until": self.UNTIL, "paid_cap_usd": 999, "packages": [], "domains": []}
        (self.root / ".product-studio/project.json").write_text(json.dumps(doc))
        self.git("commit", "-q", "-am", "a grant nobody gave")
        forged = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "dev")
        self.git("config", "remote.origin.fetch", "+refs/heads/nothing:refs/remotes/origin/nothing")
        self.git("update-ref", "refs/remotes/origin/dev", forged)
        self.assertIsNone(studio.granted(self.root, self.doc()))
        self.assertEqual(run("spend", "5", "tokens", cwd=self.root).returncode, 3)

    def test_the_grant_line_says_the_checkpoint_promotes_only_in_trunk_mode_and_a_new_grant_resets_live_failures(self):
        count = self.root / ".git/studio/live-failures"
        count.parent.mkdir(exist_ok=True)
        count.write_text("2\n")
        self.assertEqual(run(*self.ON, "--scope", "release", cwd=self.root).returncode, 0)
        self.assertFalse(count.exists())
        grant = studio.granted(self.root, self.doc())
        says = "The grant is the builder's approval for the default branch: `land.py checkpoint` promotes."
        for text in (run("card", cwd=self.root).stdout, studio.render_pin(self.doc(), grant)):
            self.assertNotIn("wait for the reset", text)
            self.assertIn(says, text)
        doc = self.doc()
        studio.set_value(doc, "profile.merge.release_branch", "main")
        self.assertIn("approval for the release branch `main`", studio.render_pin(doc, grant))
        self.assertIn("The release branch `main` moves only when a person approves", studio.render_pin(doc, grant))
        studio.set_value(doc, "profile.integration.mode", "pr")
        self.assertNotIn("checkpoint` promotes", studio.render_pin(doc, grant))
        self.assertNotIn("checkpoint` promotes", studio.render_pin(doc))

    def test_live_cmd_is_text_and_a_project_file_without_it_loads_it_empty(self):
        doc = self.doc()
        studio.set_value(doc, "profile.gates.live_cmd", "true")
        self.assertEqual(doc["profile"]["gates"]["live_cmd"], "true")
        del doc["overrides"]["profile"]["gates"], doc["profile"]["gates"]["live_cmd"]
        (self.root / ".product-studio/project.json").write_text(json.dumps(doc))
        self.assertEqual(studio.load(self.root)["profile"]["gates"]["live_cmd"], "")
        del doc["profile"]["gates"]["setup_cmd"]
        (self.root / ".product-studio/project.json").write_text(json.dumps(doc))
        self.assertEqual(studio.load(self.root)["profile"]["gates"]["setup_cmd"], "")

    def to_production(self) -> None:
        self.assertEqual(run("set", "state=production", cwd=self.root).returncode, 0)
        shutil.copy(ROOT / "skills/review-loop/templates/scripts/merge_policy.py", self.root / studio.POLICY_SCRIPT)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "production")
        self.git("push", "-q", "origin", "dev")

    def test_production_takes_a_grant_of_14_days_for_the_integration_branch_only(self):
        self.to_production()
        self.assertNotIn("delegate", self.doc()["profile"], "off until it is given")
        until = lambda days: (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days)).isoformat()  # noqa: E731
        on = lambda days, *more: ("delegate", "on", "--until", until(days), "--paid-cap", "0", "--packages", "zod", "--domains", "", *more)  # noqa: E731
        self.refused(*on(15), says="more than 14 days")
        self.refused(*on(5, "--scope", "release"), says="refused in production")
        done = run(*on(13), cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Everything else waits for the builder, the release branch too.", run("card", cwd=self.root).stdout)
        self.assertEqual(run("set", "profile.merge.max_diff_lines=300", cwd=self.root).returncode, 0)
        self.assertEqual(self.doc()["profile"]["delegate"]["state"], "production", "another setting keeps it")
        self.git("checkout", "-q", "--", ".")
        (self.root / studio.POLICY_SCRIPT).write_text("# 3.12.0\n")
        self.git("commit", "-q", "-am", "old scripts")
        self.git("push", "-q", "origin", "dev")
        self.refused(*on(13), says="that knows a grant in production")

    def with_gh(self, *args: str) -> tuple[subprocess.CompletedProcess[str], str]:
        """A studio.py command with a gh that only writes down what it was asked."""
        bin_, said = Path(self.tmp.name) / "bin", Path(self.tmp.name) / "gh.log"
        bin_.mkdir(exist_ok=True)
        (bin_ / "gh").write_text(f'#!/bin/sh\necho "$@" >> {said}\n[ "$1" = pr ] && echo https://github.com/x/y/pull/41\nexit 0\n')
        (bin_ / "gh").chmod(0o755)
        done = subprocess.run([sys.executable, str(SCRIPTS / "studio.py"), *args], cwd=self.root, capture_output=True, text=True,
                              env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"})
        return done, said.read_text() if said.is_file() else ""

    def branch_doc(self, kind: str) -> tuple[str, dict]:
        ref = self.git("ls-remote", "origin", f"refs/heads/delegate/{kind}-*").split()
        self.git("fetch", "-q", "origin", ref[1])
        return ref[0], json.loads(self.git("show", f"{ref[0]}:.product-studio/project.json"))

    def test_an_agent_asks_for_a_grant_by_pull_request_and_gets_none(self):
        self.to_production()
        self.git("switch", "-q", "-c", "work")
        (self.root / ".product-studio/project.json").write_text("{\"unfinished\": 1}")  # its own branch and tree stay as they are
        self.git("checkout", "-q", "--", ".")
        (self.root / "scratch.txt").write_text("mine")
        before, until = self.git("rev-parse", "origin/dev"), (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=9)).isoformat()
        done, said = self.with_gh("delegate", "request", "--until", until, "--why", "three contract changes wait each day")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("land.py approved 41", done.stdout)
        self.assertIn("--label needs-human", said)
        self.assertEqual((self.git("ls-remote", "origin", "refs/heads/dev").split()[0], self.git("branch", "--show-current")), (before, "work"))
        head, doc = self.branch_doc("grant")
        self.assertEqual(self.git("diff", "--name-only", before, head).splitlines(), [".product-studio/project.json", "docs/agent/DECISIONS.md"])
        self.assertEqual((doc["profile"]["delegate"]["scope"], doc["profile"]["delegate"]["state"]), ("integration", "production"))
        entry = self.git("show", f"{head}:docs/agent/DECISIONS.md")
        for word in ("three contract changes wait each day", "It clears contracts and behaviours", f"It ends {doc['profile']['delegate']['until']}"):
            self.assertIn(word, entry)
        self.assertIsNone(studio.granted(self.root, self.doc()), "asked for, not given")
        self.assertEqual(self.git("worktree", "list").count("\n"), 0)
        self.refused("delegate", "request", "--until", self.UNTIL, says="more than 14 days")

    def test_off_works_from_another_branch_and_an_unclean_tree(self):
        self.assertEqual(run(*self.ON, cwd=self.root).returncode, 0)
        self.git("switch", "-q", "-c", "work")
        (self.root / "docs/agent/DECISIONS.md").write_text("mine\n")
        done = run("delegate", "off", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(studio.granted(self.root, self.doc()))
        self.assertEqual((self.root / "docs/agent/DECISIONS.md").read_text(), "mine\n")

    def test_off_works_on_a_project_file_an_older_studio_compiled(self):
        self.assertEqual(run(*self.ON, cwd=self.root).returncode, 0)
        path = self.root / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        doc["profile"]["review"]["fixer_rounds"] = 2  # as 3.12.0 wrote it: this one compiles 1
        path.write_text(json.dumps(doc))
        self.git("commit", "-qam", "an older file")
        self.git("push", "-q", "origin", "HEAD:dev")
        done = run("delegate", "off", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(studio.granted(self.root, self.doc()))
        self.assertEqual(self.doc()["profile"]["review"]["fixer_rounds"], 2, "nothing else moves")

    def test_a_protected_integration_branch_gets_a_pull_request_that_ends_the_grant(self):
        sys.path.insert(0, str(ROOT / "skills/review-loop/templates/scripts"))
        import merge_policy
        self.assertEqual(run(*self.ON, cwd=self.root).returncode, 0)
        hook = self.origin / "hooks/update"
        hook.write_text('#!/bin/sh\n[ "$1" = refs/heads/dev ] && { echo "GH006: Protected branch update failed" >&2; exit 1; }\nexit 0\n')
        hook.chmod(0o755)
        before = self.git("rev-parse", "HEAD")
        done, said = self.with_gh("delegate", "off")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("The grant holds until it lands", done.stdout)
        self.assertNotIn("needs-human", said)
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain")), (before, ""))
        head, _ = self.branch_doc("off")
        shown = lambda ref: self.git("show", f"{ref}:.product-studio/project.json")  # noqa: E731
        self.assertTrue(merge_policy.ends_grant([".product-studio/project.json", "docs/agent/DECISIONS.md"], self.git("diff", before, head),
                                                {"project_file": {"base": shown(before), "head": shown(head)}}))

    def test_an_escaped_defect_ends_the_grant(self):
        self.assertEqual(run(*self.ON, cwd=self.root).returncode, 0)
        done = run("trust", "--escaped", "7", "--type", "ui", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(studio.granted(self.root, self.doc()))
        self.assertIn("a defect escaped, traced to #7", self.git("show", "origin/dev:docs/agent/DECISIONS.md"))

    def test_a_grant_ends_with_the_state_it_was_given_in(self):
        self.assertEqual(run(*self.ON, cwd=self.root).returncode, 0)
        self.assertIsNotNone(studio.granted(self.root, self.doc()))
        self.to_production()
        self.assertNotIn("delegate", self.doc()["profile"])
        self.assertNotIn("delegate grant is on", run("card", cwd=self.root).stdout)

    def test_expired_production_and_checkout_only_grants_are_off(self):
        now = dt.datetime.now(dt.timezone.utc)
        grant = {"until": self.UNTIL, "paid_cap_usd": 5, "packages": [], "domains": []}
        sys.path.insert(0, str(ROOT / "skills/review-loop/templates/scripts"))
        import merge_policy
        cases = [("event", grant, True), ("prototype", grant, True), ("production", grant, False),
                 ("event", {**grant, "until": "2000-01-01T00:00:00Z"}, False), ("event", {**grant, "until": "2099-01-01T00:00:00"}, False),
                 *(("event", {**grant, "scope": scope}, scope in ("integration", "release")) for scope in ("integration", "release", "all", None, [])),
                 ("event", {**grant, "paid_cap_usd": True}, False), ("event", {**grant, "packages": "zod"}, False), ("event", None, False)]
        for state, found, live in cases:
            for function in (studio.live_grant, merge_policy.live_grant):
                with self.subTest((state, found, function.__module__)):
                    self.assertEqual(function(state, {"delegate": found}, now) is not None, live)
        day = lambda n: (now + dt.timedelta(days=n)).isoformat()  # noqa: E731
        good = {**grant, "until": day(9), "from": day(-5), "scope": "integration", "state": "production"}
        without = lambda key: {name: value for name, value in good.items() if name != key}  # noqa: E731
        for name, state, found, live in (
                ("as given", "production", good, True), ("after its end", "production", {**good, "until": day(-1)}, False),
                ("15 days", "production", {**good, "until": day(10.1)}, False), ("not begun", "production", {**good, "from": day(1)}, False),
                ("scope release", "production", {**good, "scope": "release"}, False), ("no scope", "production", without("scope"), False),
                ("no start", "production", without("from"), False), ("no state", "production", without("state"), False),
                ("an event's", "production", {**good, "state": "event"}, False), ("a prototype's", "event", {**good, "state": "prototype"}, False)):
            for function in (studio.live_grant, merge_policy.live_grant):
                with self.subTest(name, module=function.__module__):
                    self.assertEqual(function(state, {"delegate": found}, now) is not None, live)
        for scope, wide in ((None, False), ("integration", False), ("release", True)):
            given = {**grant, "scope": scope} if scope else grant
            self.assertEqual((studio.promotes(given), merge_policy.promotes(given)), (wide, wide), scope)
            for state in ("event", "prototype"):
                self.assertEqual(studio.old_grant(given, state, "main"), merge_policy.old_grant(given, state, "main"))
        doc = self.doc()
        doc["overrides"] = {"profile": {"delegate": grant}}
        studio.recompile(doc)
        studio.save(self.root, doc)
        self.assertIsNone(studio.granted(self.root, doc), "only the checkout holds it")
        studio.set_value(doc, "state", "production")
        self.assertNotIn("delegate", doc["overrides"]["profile"])
        self.assertNotIn("delegate", studio.compile_profile("production", {"delegate": grant}))


class PreflightTests(unittest.TestCase):
    """3.10.0: `studio.py preflight`, with stand-ins for gh, npm and npx on PATH and no network."""
    setUp, git, doc = DelegateTests.setUp, DelegateTests.git, DelegateTests.doc
    BAR = ("| ID | State | Given | When | Then | Status | Evidence |\n|---|---|---|---|---|---|---|\n"
           "| BH-001 | Cold start | new | open | the list shows | planned | |\n"
           "| BH-008 | Permission denied | not applicable | - | - | planned | |\n")

    def prepare(self, *failing: str) -> None:
        bin_dir = Path(self.tmp.name) / "bin"
        bin_dir.mkdir(exist_ok=True)
        for tool in ("gh", "npm", "npx", "claude"):
            says = "2.1.356 (Claude Code)" if tool == "claude" else "1.0.0"
            (bin_dir / tool).write_text(f"#!/bin/sh\necho '{says}'\nexit {int(tool in failing)}\n")
            (bin_dir / tool).chmod(0o755)
        # The machine's own user and managed settings are not this test's.
        self.home, self.managed = Path(self.tmp.name) / "home", Path(self.tmp.name) / "managed"
        for patch in (mock.patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                                                   "CLAUDE_CONFIG_DIR": str(self.home)}),
                      mock.patch.object(studio, "MANAGED_DIR", self.managed)):
            patch.start()
            self.addCleanup(patch.stop)

    def preflight(self, unreachable: str = "") -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(studio, "_answers", lambda host: unreachable), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = studio.main(["--dir", str(self.root), "preflight"])
        return code, out.getvalue()

    def test_every_failure_is_reported_and_nothing_is_printed_to_paste(self):
        self.prepare("gh", "npm", "npx")
        (self.root / "env.example").write_text("# keys\nPF_TEST_KEY=\n")
        (self.root / ".env").write_text("PF_TEST_KEY=hidden\n")
        (self.root / "index.html").write_text("<p>")
        self.git("add", "index.html")
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        for says in ("FAIL gh is signed in", "ok   origin has the branch dev", "ok   origin has the branch main",
                     "FAIL a delegate grant is live", "FAIL PF_TEST_KEY is set", "FAIL the test browser",
                     "FAIL gates.smoke_cmd is set"):
            self.assertIn(says, out)
        for never in ("hidden", "ultracode", "/goal"):
            self.assertNotIn(never, out)

    def test_a_grant_is_checked_and_a_pass_prints_the_two_blocks(self):
        self.prepare()
        self.assertEqual(run(*DelegateTests.ON, cwd=self.root).returncode, 0)
        code, out = self.preflight(unreachable="no route")
        self.assertEqual(code, 1, out)
        for says in ("FAIL api.example.com is an allowed domain", "FAIL api.example.com answers over HTTPS: no route",
                     "FAIL registry.npmjs.org is an allowed domain", "ok   npm knows the package @types/node",
                     "ok   the paid cap 20 USD"):
            self.assertIn(says, out)
        doc = self.doc()
        domains = [*doc["profile"]["isolation"]["allowed_domains"], "*.example.com", "registry.npmjs.org"]
        self.assertEqual(run("set", f"profile.isolation.allowed_domains={json.dumps(domains)}",
                             "profile.gates.smoke_cmd=true", "profile.gates.test_cmd=true", cwd=self.root).returncode, 0)
        bar = self.root / studio.COMPLETION_BAR
        bar.parent.mkdir(parents=True)
        bar.write_text(self.BAR)
        code, out = self.preflight()
        self.assertEqual(code, 0, out)
        self.assertIn("\n\nclaude --model fable --effort medium\n/effort ultracode\n\nFor the plan and the contract pull request type `/effort high` first", out)
        self.assertNotIn("--effort ultracode", out)
        self.assertIn("keep the computer awake, and write any line if automatic continue has stopped", out)
        prompt, goal = out.split("\nPaste this as the run prompt:\n\n")[1].split("\n/goal ")
        self.assertNotIn("ultracode", prompt.lower(), "the keyword turns a request into one workflow")
        self.assertNotIn("wait for the reset", prompt)
        goal = goal.split("\n\n")[0]
        for says in (DelegateTests.UNTIL, "zod, @types/node", "team.json", "taste-board.md) and reference design", "explore no design directions", "compare lock.md",
                     "D- entry with the old line and the new line", "Only the builder edits lock.md", "at most 3 tries", "380 px", "A- entry",
                     "one workflow per lane or per check", "names its own model", "build no wait"):
            self.assertIn(says, prompt)
        self.assertIn("BH-001 Cold start: the list shows", goal)
        self.assertNotIn("BH-008", goal)
        self.assertTrue(goal.strip().endswith(DelegateTests.UNTIL))
        bar.write_text(self.BAR + "".join(f"| BH-{n:03} | S | g | w | {'long ' * 40}| planned | |\n" for n in range(20, 60)))
        line = studio.goal_condition(self.root, self.doc(), studio.granted(self.root, self.doc()))
        self.assertLess(len(line), 4000)
        self.assertTrue("BH-059" in line and line.endswith(DelegateTests.UNTIL))

    def commit(self, files: dict[str, str]) -> None:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)
        self.git("add", "-f", *files)
        self.git("commit", "-qm", "files")
        self.git("push", "-q", "origin", "HEAD:dev")

    def test_a_grant_on_a_project_with_interface_files_needs_a_filled_board_on_origin(self):
        self.prepare()
        self.assertEqual(run(*DelegateTests.ON, cwd=self.root).returncode, 0)
        template = (ROOT / "skills/ideation-lab/templates/taste-board.md").read_text()
        board, filled = studio.TASTE_BOARD, "- [ ] the route name is readable\n"
        self.assertNotIn("taste board", self.preflight()[1], "no interface file, nothing to judge")
        self.commit({"Views/CardView.swift": "struct CardView {}\n"})
        missing = "FAIL origin/dev has a taste board with statements"
        self.assertIn(missing, self.preflight()[1])
        for empty in ("", template):
            self.commit({board: empty})
            self.assertIn(missing, self.preflight()[1])
        (self.root / board).write_text(filled)
        self.assertIn(missing, self.preflight()[1], "only the checkout holds it")
        self.git("checkout", "-q", board)
        self.commit({board: filled})
        self.assertIn("has 1 statement(s); no reference design", self.preflight()[1])
        self.commit({f"{studio.REFERENCE_DIR}/README.md": "home\n", f"{studio.REFERENCE_DIR}/home-phone.png": "p",
                     f"{studio.REFERENCE_DIR}/home-desktop.png": "d"})
        out = self.preflight()[1]
        self.assertIn("reference screens: home; last change", out)
        # A local branch of the same name does not stand in for what origin holds.
        self.git("update-ref", "refs/heads/origin/dev", "HEAD~3")
        self.assertIn("reference screens: home", self.preflight()[1])

    def ready(self, **gates: str) -> None:
        """A grant on origin and every other check passing."""
        self.prepare()
        self.assertEqual(run(*DelegateTests.ON, cwd=self.root).returncode, 0)
        domains = [*self.doc()["profile"]["isolation"]["allowed_domains"], "*.example.com", "registry.npmjs.org"]
        self.set(f"profile.isolation.allowed_domains={json.dumps(domains)}", "profile.gates.smoke_cmd=true",
                 *(f"profile.gates.{key}={value}" for key, value in {"test_cmd": "true", **gates}.items()))

    def set(self, *values: str) -> None:
        self.assertEqual(run("set", *values, cwd=self.root).returncode, 0)
        self.git("commit", "-qam", "set")
        self.git("push", "-q", "origin", "HEAD:dev")

    def test_a_project_with_no_test_command_does_not_pass(self):
        self.ready(test_cmd="")
        self.set("profile.testing.fast_cmd=")
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL gates.test_cmd is set", out)

    def test_the_fast_loop_must_pass_in_a_fresh_worktree_after_the_projects_setup(self):
        (self.root / ".gitignore").write_text("installed\n")
        self.commit({".gitignore": "installed\n"})
        (self.root / "installed").write_text("in this checkout only\n")
        self.ready(test_cmd="test -e installed")
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL the fast loop passes in a fresh worktree of origin/dev: `test -e installed` failed", out)
        self.set("profile.gates.setup_cmd=touch installed")
        code, out = self.preflight()
        self.assertEqual(code, 0, out)
        self.assertIn("ok   the fast loop passes in a fresh worktree of origin/dev", out)
        self.assertEqual(self.git("worktree", "list").count("\n"), 0, "the worktree is removed")

    def test_missing_planted_bugs_are_said_and_do_not_fail(self):
        self.ready()
        code, out = self.preflight()
        self.assertEqual(code, 0, out)
        self.assertIn("docs/agent/mutants.json is not on origin/dev yet, so no promotion is recommended until it is", out)
        self.commit({"docs/agent/mutants.json": "{}"})
        self.assertNotIn("is not on origin/dev yet", self.preflight()[1])

    def test_pr_mode_does_not_pass_under_a_grant(self):
        self.ready()
        self.set("profile.integration.mode=pr")
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL integration.mode is trunk", out)

    def test_a_narrow_grant_leaves_promotion_out_of_the_run_and_out_of_its_goal(self):
        self.ready()
        code, out = self.preflight()
        self.assertEqual(code, 0, out)
        prompt, goal = out.split("\nPaste this as the run prompt:\n\n")[1].split("\n/goal ")
        self.assertIn("Never run `land.py promote`", prompt)
        self.assertIn("the app run from the integration branch", prompt)
        for never in ("and promote with", "After each promotion", "public address"):
            self.assertNotIn(never, prompt)
        self.assertNotIn("promoted", goal.split("\n\n")[0], "a goal the run cannot reach never ends")
        self.assertEqual(run(*DelegateTests.ON, "--scope", "release", cwd=self.root).returncode, 0)
        prompt, goal = self.preflight()[1].split("\nPaste this as the run prompt:\n\n")[1].split("\n/goal ")
        self.assertIn("After each promotion", prompt)
        self.assertNotIn("Never run", prompt)
        self.assertIn("the integration branch was promoted", goal)

    def test_the_run_prompt_says_what_is_exempt_from_test_first(self):
        prompt = studio.run_prompt({"until": DelegateTests.UNTIL, "paid_cap_usd": 0, "packages": [], "domains": []})
        self.assertIn("class and style values", prompt)
        self.assertIn("new markup and text included, needs a test that renders it", prompt)
        self.assertNotIn("Interface work about looks is exempt.", prompt)

    def test_the_lock_the_run_starts_with_is_stored_once_for_the_checkpoint(self):
        self.prepare()
        store = self.root / ".git/studio/lock-read.md"
        self.commit({studio.LOCK_FILE: "- A timer app\n"})
        self.preflight()
        self.assertEqual(store.read_text(), "- A timer app\n")
        self.commit({studio.LOCK_FILE: "- A habit app\n"})
        self.preflight()
        self.assertEqual(store.read_text(), "- A timer app\n", "a later preflight does not take a change as read")

    def settings(self, where: Path, **data) -> None:
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(json.dumps(data))

    def session(self) -> str:
        checks = studio.session_checks(self.root, self.doc()["profile"])
        return "\n".join(f"{'ok' if passed else 'FAIL'} {line}" for passed, line in checks)

    def test_an_old_or_unreadable_claude_code_fails(self):
        self.prepare()
        for says, passes in (("2.1.284 (Claude Code)", True), ("3.0.0", True), ("2.1.283 (Claude Code)", False),
                             ("2.0.999 (Claude Code)", False), ("claude version 2.1.356", False), ("2.1 (Claude Code)", False), ("", False)):
            (Path(self.tmp.name) / "bin/claude").write_text(f"#!/bin/sh\necho '{says}'\n")
            with self.subTest(says):
                self.assertEqual(studio.claude_version(self.root)[0], passes)
        (Path(self.tmp.name) / "bin/claude").write_text("#!/bin/sh\necho 2.1.100\n")
        self.assertEqual(run(*DelegateTests.ON, cwd=self.root).returncode, 0)
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL Claude Code is 2.1.284 or newer: `claude --version` said '2.1.100'", out)
        self.assertNotIn("claude --model", out, "nothing to paste")
        self.settings(self.root / ".claude/settings.json", env={studio.SUBAGENT_EFFORT: "medium"})
        for says, passes in (("2.1.314", False), ("2.1.315", True)):
            (Path(self.tmp.name) / "bin/claude").write_text(f"#!/bin/sh\necho {says}\n")
            self.assertEqual("ok Claude Code is 2.1.315 or newer" in self.session(), passes, "only where the project relies on it")
        self.prepare("claude")
        self.assertFalse(studio.claude_version(self.root)[0])

    def test_automatic_continue_that_is_off_fails(self):
        self.prepare()
        user, managed = self.home / "settings.json", self.managed / "managed-settings.json"
        project, local = self.root / ".claude/settings.json", self.root / ".claude/settings.local.json"
        key = "autoContinueAtUsageLimit"
        cases = (({}, True), ({user: True}, True), ({user: False}, False), ({managed: False}, False),
                 ({project: True}, False), ({local: False}, False), ({user: True, project: False}, True),
                 ({managed: True, local: True}, True), ({user: False, project: True}, False))
        for files, passes in cases:
            for path in (user, managed, project, local):
                path.unlink(missing_ok=True)
            for path, value in files.items():
                self.settings(path, **{key: value})
            with self.subTest({str(path.relative_to(self.tmp.name)): value for path, value in files.items()}):
                line = "ok Claude Code continues by itself after a usage limit"
                self.assertEqual(line in self.session(), passes, self.session())
        user.write_text("{")
        self.assertIn(f"FAIL {user} can be read as a settings file", self.session())
        for template in ROOT.glob("skills/**/module.json"):
            self.assertNotIn(key, template.read_text())

    def test_a_step_of_a_slice_that_would_ask_fails_and_the_limits_are_said(self):
        self.prepare()
        user, project = self.home / "settings.json", self.root / ".claude/settings.json"
        out = self.session()
        self.assertIn("ok no rule and no mode asks at a step of a slice (permission mode auto", out)
        self.assertIn("Not seen: hooks; auto mode's classifier", out)
        lead = self.doc()["profile"]
        lead["lead"]["ultracode"] = False
        self.assertIn("first workflow launch asks once", studio.session_checks(self.root, lead)[-1][1])
        # The installed rules ask for promote, approved and delegate: none is a step of a slice.
        rules = json.loads((ROOT / "skills/review-loop/templates/module.json").read_text())["settings"]
        installed = {kind: [rule for part in rules for rule in part["add"].get("permissions", {}).get(kind, [])]
                     for kind in ("deny", "ask", "allow")}
        self.settings(project, permissions={**installed, "defaultMode": "auto"})
        self.assertIn("ok no rule and no mode asks", self.session())
        self.settings(user, permissions={"ask": ["Bash(git commit:*)"], "deny": ["Bash(scripts/studio/land.py land *)"]})
        out = self.session()
        self.assertIn(f"FAIL a slice would stop: `git commit -m message` asks: the ask rule Bash(git commit:*) in {user}", out)
        self.assertIn("`scripts/studio/land.py land branch` is refused by the deny rule", out)
        self.settings(user, permissions={"ask": ["Agent", "Edit(src/**)"]})
        self.assertEqual([line.split(" asks")[0] for line in self.session().split("\n") if line.startswith("FAIL")],
                         ["FAIL a slice would stop: starting an agent"], "a rule on a path is not judged, as the line says")
        # Manual mode: what no rule allows asks, an edit included; a project's own "auto" does not count.
        self.settings(user, permissions={"defaultMode": "default"})
        self.assertEqual(studio.permission_mode(studio.claude_settings(self.root)[0]), "default")
        out = self.session()
        for says in ("editing a file has no allow rule", "starting a workflow has no allow rule", "`git add file` has no allow rule",
                     "`python3 scripts/studio/studio.py decide text` has no allow rule"):
            self.assertIn(says, out)
        self.assertNotIn("land.py checkpoint`", out, "the installed allow rule covers it")
        self.settings(user, permissions={"defaultMode": "acceptEdits",
                                         "allow": ["Workflow", "Bash(git *)", "Bash(npm test:*)",
                                                                             "Bash(python3 scripts/studio/studio.py *)"]})
        doc = self.doc()
        studio.set_value(doc, "profile.gates.test_cmd", "npm test && ./check.sh 2>&1 | tail -5")
        studio.save(self.root, doc)
        self.assertEqual([line for line in self.session().split("\n") if line.startswith("FAIL")],
                         ["FAIL a slice would stop: `./check.sh 2>&1` has no allow rule in permission mode acceptEdits: "
                          "allow it, or run in auto mode"])
        # A rule reaches a command behind a variable, a wrapper or a subshell; a settings file of another shape is reported.
        self.settings(user, permissions={"ask": ["Bash(npm test)"]})
        studio.set_value(doc, "profile.gates.test_cmd", "(cd web && CI=1 timeout 30 npm test)")
        studio.save(self.root, doc)
        self.assertIn("asks: the ask rule Bash(npm test)", self.session())
        self.settings(user, permissions={"ask": None})
        self.assertIn(f"FAIL {user} can be read as a settings file", self.session())

    def test_the_mode_claude_starts_in(self):
        def mode(*files: tuple[str, dict]) -> str:
            return studio.permission_mode([(scope, Path(scope), {"permissions": data}) for scope, data in files])

        for files, expected in (((), "auto"), ((("project", {"defaultMode": "auto"}),), "auto"),
                                ((("project", {"defaultMode": "bypassPermissions"}),), "default"),
                                ((("local", {"defaultMode": "auto"}), ("user", {"defaultMode": "acceptEdits"})), "acceptEdits"),
                                ((("project", {"defaultMode": "plan"}), ("user", {"defaultMode": "auto"})), "plan"),
                                ((("user", {"defaultMode": "auto", "disableAutoMode": "disable"}),), "default"),
                                ((("user", {"defaultMode": "manual"}),), "default"),
                                ((("user", {"defaultMode": "bypassPermissions", "disableBypassPermissionsMode": "disable"}),), "default"),
                                ((("managed", {"defaultMode": "dontAsk"}), ("user", {"defaultMode": "auto"})), "dontAsk")):
            with self.subTest(files):
                self.assertEqual(mode(*files), expected)

    def test_the_start_lines_name_the_lead_from_the_profile(self):
        doc = self.doc()
        self.assertEqual(doc["profile"]["lead"], {"model": "fable", "effort": "medium", "ultracode": True})
        del doc["profile"]["lead"]
        (self.root / ".product-studio/project.json").write_text(json.dumps(doc))
        self.assertEqual(studio.load(self.root)["profile"]["lead"]["model"], "fable", "an old file gets the defaults")
        for key, value in (("model", "opus"), ("effort", "xhigh"), ("ultracode", "false")):
            doc = studio.set_value(studio.load(self.root), f"profile.lead.{key}", value)
            studio.save(self.root, doc)
        self.assertEqual(studio.start_lines(self.doc()["profile"]["lead"]), "claude --model opus --effort xhigh")
        for key, value in (("model", "sonnet"), ("effort", "ultracode"), ("ultracode", "on")):
            with self.subTest(key), self.assertRaises(ValueError):
                studio.set_value(studio.load(self.root), f"profile.lead.{key}", value)
        hand = self.doc()
        hand["profile"]["lead"]["model"] = "haiku"
        self.assertIn("FAIL invalid lead", "\n".join(f"{'ok' if p else 'FAIL'} {line}"
                      for p, line in studio.session_checks(self.root, hand["profile"])))

    def test_the_board_is_read_as_the_merge_policy_reads_it(self):
        sys.path.insert(0, str(ROOT / "skills/review-loop/templates/scripts"))
        import merge_policy
        template = (ROOT / "skills/ideation-lab/templates/taste-board.md").read_text()
        self.assertEqual((studio.TASTE_BOARD, studio.REFERENCE_DIR, studio.SCREENSHOT.pattern),
                         (merge_policy.TASTE_BOARD, merge_policy.REFERENCE_DIR, merge_policy.SCREENSHOT.pattern))
        for board in ("", template, "- [ ] one", "* [x] two", "- [ ] <statement>", "<!-- - [ ] hidden -->", "- a bullet", "- [ ]\nnext"):
            with self.subTest(board[:30]):
                self.assertEqual(not studio.board_statements(board), "with a statement" in merge_policy.basis_gap({"board": board}))


class FrictionTests(unittest.TestCase):
    def test_a_repeat_is_reported_and_only_a_read_only_command_gets_an_allow_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / ".product-studio/friction.jsonl"
            log.parent.mkdir()
            rows = [("Bash", "gh pr view"), ("Bash", "gh pr view"), ("Bash", "rm -rf build"), ("Bash", "rm -rf build"), ("Bash", "git status")]
            log.write_text("".join(json.dumps({"tool": t, "key": k, "reason": "asked"}) + "\n" for t, k in rows) + "not json\n")
            report = {item["key"]: item for item in studio.friction(root)}
            self.assertEqual(sorted(report), ["gh pr view", "rm -rf build"])
            self.assertIn("allow rule candidate", report["gh pr view"]["fix"])
            self.assertNotIn("allow rule", report["rm -rf build"]["fix"])


class RunTraceTests(unittest.TestCase):
    """The run trace (spec 4.12): the lead adds what only the session knows; a field nobody gave is absent."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assertEqual(run("init", "Demo", "--state", "prototype", "--plan", "pro", cwd=self.root).returncode, 0)

    def lines(self) -> list[dict]:
        return [json.loads(line) for line in (self.root / ".product-studio/runs.jsonl").read_text().splitlines()]

    def test_run_records_the_given_fields_and_leaves_the_rest_out(self):
        done = run("run", "Add scoring", "--slice", "S-3", "--model", "lead=opus", "--model", "builder=sonnet",
                   "--tokens", "1200", "--duration", "42.5", "--outcome", "landed", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        entry = self.lines()[0]
        self.assertEqual({key: entry[key] for key in entry if key != "time"},
                         {"task": "Add scoring", "slice": "S-3", "models": {"lead": "opus", "builder": "sonnet"},
                          "tokens": 1200, "duration_s": 42.5, "outcome": "landed"})
        run("run", "Bare task", cwd=self.root)
        self.assertEqual(set(self.lines()[1]), {"time", "task"}, "nothing is guessed")

    def test_a_bad_outcome_or_model_pair_is_refused_and_writes_nothing(self):
        self.assertNotEqual(run("run", "x", "--outcome", "done", cwd=self.root).returncode, 0)
        self.assertNotEqual(run("run", "x", "--model", "lead", cwd=self.root).returncode, 0)
        self.assertFalse((self.root / ".product-studio/runs.jsonl").exists())

    def test_runs_prints_the_last_n(self):
        for task in ("a", "b", "c"):
            run("run", task, cwd=self.root)
        done = run("runs", "--last", "2", cwd=self.root)
        self.assertEqual([json.loads(line)["task"] for line in done.stdout.splitlines()], ["b", "c"])

    def test_the_trace_is_git_ignored_even_in_a_project_made_before_it_existed(self):
        ignore = self.root / ".product-studio/.gitignore"
        self.assertIn("runs.jsonl", ignore.read_text().splitlines())
        ignore.write_text("friction.jsonl\nusage.json\n")
        run("set", "profile.licences=silent", cwd=self.root)
        self.assertIn("runs.jsonl", ignore.read_text().splitlines())


class MetricsTests(unittest.TestCase):
    """Human-load metrics (spec P1-9), on synthetic logs: the one place the six numbers are computed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        (self.root / ".product-studio").mkdir()
        self.now = dt.datetime(2026, 1, 10, 12, 0, tzinfo=dt.timezone.utc)

    def lines(self, name: str, *items: dict) -> None:
        with (self.root / ".product-studio" / name).open("a") as handle:
            handle.writelines(json.dumps(item) + "\n" for item in items)

    def stack(self, number: int, at: str) -> None:
        folder = self.root / ".git/studio/stacked"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{number}.json").write_text(json.dumps({"pr": number, "at": at}))

    def test_no_data_gives_none_and_nothing_below_target(self):
        found = studio.metrics(self.root, at=self.now)
        self.assertEqual((found["auto_land_rate"], found["median_minutes_to_ruling"], found["oldest_stacked_minutes"]), (None, None, None))
        self.assertEqual((found["questions_asked"], found["open_questions"], found["below_target"]), (0, 0, []))
        self.assertNotIn("retro", studio.metrics_text(found))

    def test_the_times_are_n_a_without_data_and_for_a_trace_written_before_they_were_measured(self):
        self.lines("runs.jsonl", {"task": "old", "class": "leaf", "outcome": "landed"})
        text = studio.metrics_text(studio.metrics(self.root, at=self.now))
        self.assertIn("Time (median): commit to landing n/a; review round n/a; fast loop n/a (last ten n/a); slowest command n/a.", text)

    def test_measure_runs_the_fast_loop_once_and_says_the_number_against_its_budget(self):
        doc = studio.new_project("Demo", "production", "max")
        self.assertEqual(studio.measure(self.root, doc["profile"], once=True), "", "no loop is set")
        studio.set_value(doc, "profile.testing.fast_cmd", "echo run >> ran")
        studio.save(self.root, doc)
        self.assertIn("within its budget of 60 s", studio.measure(self.root, doc["profile"], once=True))
        self.assertEqual(studio.measure(self.root, doc["profile"], once=True), "", "the trace has it")
        self.assertIn("within", studio.measure(self.root, doc["profile"], once=False))
        self.assertEqual((self.root / "ran").read_text(), "run\n" * 2)
        self.lines("runs.jsonl", {"gates": [{"cmd": "echo run >> ran", "s": 75, "ok": True}]})
        self.assertIn("takes 75 s, over its budget of 60 s", studio.loop_line(self.root, doc["profile"]))
        studio.set_value(doc, "profile.testing.fast_cmd", "exit 3")
        studio.save(self.root, doc)
        self.assertIn("failed after", studio.measure(self.root, doc["profile"], once=True))

    def test_the_times_come_from_the_trace(self):
        # Seen in a builder's web project: CI went from 4 minutes to between 58 and 77 and no number said so (D-093).
        doc = studio.new_project("Demo", "event", "max")
        studio.set_value(doc, "profile.testing.fast_cmd", "npm run fast")
        studio.save(self.root, doc)
        loop = lambda s, ok=True: {"cmd": "npm run fast", "s": s, "ok": ok}  # noqa: E731
        self.lines("runs.jsonl", *[{"task": "t", "gates": [loop(s)]} for s in (900, 900, *[10] * 10)],
                   {"task": "a", "outcome": "landed", "commit_to_landing_s": 600, "gates": [{"cmd": "npm test", "s": 130.5, "ok": True}]},
                   {"task": "b", "outcome": "landed", "commit_to_landing_s": 1800, "gates": [loop(25), loop(1, ok=False)]})
        found = studio.metrics(self.root, at=self.now)
        self.assertEqual((found["median_minutes_to_landing"], found["fast_loop_s"], found["fast_loop_median_s"]), (20, 25, 10))
        self.assertEqual(found["slowest_command"], {"cmd": "npm test", "s": 130.5}, "the 900 s runs are older than the last ten")
        self.assertIn("fast loop 25 s (last ten 10 s); slowest command `npm test` 130.5 s.", studio.metrics_text(found))

    def test_what_one_review_round_costs(self):
        # One CI step of a builder's web project took 4,502 s, so every fix cost over an hour and no number said so (D-093).
        lap = lambda pr, commit, s, cmd, took: {"task": "round", "pr": pr, "commit": commit, "round_s": s, "round_cmd": {"cmd": cmd, "s": took}}  # noqa: E731
        self.lines("runs.jsonl", lap(7, "a", 60, "fast", 50), lap(7, "a", 4800, "studio-gate", 4502), lap(7, "b", 600, "fast", 500), lap(8, "a", 1200, "fast", 900))
        found = studio.metrics(self.root, at=self.now)
        self.assertEqual((found["median_minutes_per_round"], found["round_command"]), (20, {"cmd": "studio-gate", "s": 4502}), "one line per commit, the newest")
        self.assertIn("review round 20 min (mostly `studio-gate`)", studio.metrics_text(found))

    def test_questions_rulings_and_the_last_report_marker(self):
        self.lines("questions.jsonl",
                   {"question": "Old?", "at": "2026-01-01T00:00:00+00:00", "interrupt": "irreversible"},
                   {"reported": "2026-01-05T00:00:00+00:00"},
                   {"question": "New A?", "at": "2026-01-06T00:00:00+00:00", "interrupt": "irreversible"},
                   {"question": "New B?", "at": "2026-01-06T01:00:00+00:00"})
        self.lines("rulings.jsonl", {"question": "New A?", "answer": "go", "at": "2026-01-06T00:30:00+00:00"},
                   {"question": "Old?", "answer": "go", "at": "2026-01-01T01:30:00+00:00"})
        found = studio.metrics(self.root, at=self.now)
        self.assertEqual((found["questions_asked"], found["interrupts_since_report"]), (2, 1))
        self.assertEqual(found["median_minutes_to_ruling"], 60)  # 30 and 90 minutes
        self.assertEqual(found["open_questions"], 1)  # New B? is still open

    def test_the_auto_land_rate_is_leaf_runs_only_and_at_or_under_sixty_is_below_target(self):
        self.lines("runs.jsonl", *[{"task": str(n), "class": "leaf", "outcome": "landed" if n < 3 else "stacked"} for n in range(5)],
                   {"task": "s", "class": "spine", "outcome": "landed"})
        found = studio.metrics(self.root, at=self.now)
        self.assertEqual(found["auto_land_rate"], 60)
        self.assertEqual(len(found["below_target"]), 1)
        self.assertIn("The retro must name why.", studio.metrics_text(found))
        self.lines("runs.jsonl", {"task": "z", "class": "leaf", "outcome": "landed"})
        self.assertEqual(studio.metrics(self.root, at=self.now)["below_target"], [])  # 4 of 6

    def test_a_persons_landing_is_not_the_policys(self):
        # D-074: 5 landed by the policy, 5 stacked and then approved, read 67%. An old trace has no "by" and no "doubts".
        for new in (True, False):
            with self.subTest(new=new):
                (self.root / ".product-studio/runs.jsonl").unlink(missing_ok=True)
                leaf = {"task": "t", "class": "leaf"}
                self.lines("runs.jsonl", *[{**leaf, "pr": n, "outcome": "landed"} for n in range(1, 6)])
                for n in range(6, 11):
                    self.lines("runs.jsonl", {**leaf, "pr": n, "outcome": "stacked", **({"doubts": ["size"]} if new else {})},
                               {**leaf, "pr": n, "outcome": "landed", **({"by": "person"} if new else {})})
                found = studio.metrics(self.root, at=self.now)
                self.assertEqual(found["auto_land_rate"], 50)
                self.assertEqual(found["below_target"], ["auto-land rate 50% on leaf slices"])
                general = studio.trust(self.root)["general"]
                self.assertEqual((general["clean"], general["sampled"]), (5, ["#5 t"]))

    def test_a_policy_landing_after_a_stack_counts_once_the_trace_says_who(self):
        # A person took the label off and the policy then landed it: the stacked line has doubts, so the missing "by" means the policy.
        leaf = {"task": "t", "pr": 1, "class": "leaf"}
        self.lines("runs.jsonl", {**leaf, "outcome": "stacked", "doubts": ["size"]}, {**leaf, "outcome": "landed"})
        self.assertEqual(studio.metrics(self.root, at=self.now)["auto_land_rate"], 50)
        self.assertEqual(studio.trust(self.root)["general"]["clean"], 1)

    def test_a_stacked_pull_request_older_than_one_report_cycle_is_below_target(self):
        self.lines("questions.jsonl", {"reported": "2026-01-08T00:00:00+00:00"})
        self.stack(1, "2026-01-07T00:00:00+00:00")  # was stacked before the last report
        self.stack(2, "2026-01-09T00:00:00+00:00")
        found = studio.metrics(self.root, at=self.now)
        self.assertEqual((found["stacked_over_one_cycle"], found["oldest_stacked_minutes"]), (1, 5040))
        self.assertIn("older than one report cycle", studio.metrics_text(found))
        only_new = studio.metrics(self.root, open_prs=["2"], at=self.now)  # pull request 1 was merged since
        self.assertEqual((only_new["stacked_over_one_cycle"], only_new["oldest_stacked_minutes"]), (0, 60 * 36))

    def test_parked_questions_count_as_open_items_and_the_command_prints_json(self):
        (self.root / "docs/agent").mkdir(parents=True)
        (self.root / "docs/agent/OPEN_QUESTIONS.md").write_text(
            "## Q-001 · now · One?\n- Status: open\n\n## Q-002 · now · Two?\n- Status: closed\n")
        done = subprocess.run([sys.executable, str(ROOT / "skills/product-studio/scripts/studio.py"), "--dir", str(self.root), "metrics", "--json"],
                              capture_output=True, text=True)
        self.assertEqual(json.loads(done.stdout)["open_questions"], 1, done.stderr)
        self.assertFalse((self.root / ".product-studio/questions.jsonl").exists(), "metrics writes no log")


class ConstraintsTests(unittest.TestCase):
    def project(self, state: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.assertEqual(run("init", "Demo", "--state", state, "--plan", "pro", cwd=root).returncode, 0)
        return root

    def test_each_state_has_its_own_constraints_mode(self):
        for state, mode in (("event", "none"), ("prototype", "floor"), ("production", "interview")):
            self.assertEqual(studio.compile_profile(state)["constraints"], mode)

    def test_a_profile_written_before_constraints_gets_the_default_when_loaded(self):
        root = self.project("production")
        path = root / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        del doc["profile"]["constraints"]
        path.write_text(json.dumps(doc))
        self.assertEqual(run("show", "profile.constraints", cwd=root).stdout.strip(), "interview")

    def test_the_event_state_has_no_constraints_file(self):
        root = self.project("event")
        done = run("constraints", "init", "--floor", cwd=root)
        self.assertEqual(done.returncode, 2)
        self.assertFalse((root / "CONSTRAINTS.md").exists())
        self.assertEqual(run("constraints", "check", cwd=root).returncode, 0)

    def test_a_prototype_gets_the_floor_with_no_question_and_no_q(self):
        root = self.project("prototype")
        self.assertEqual(run("constraints", "init", cwd=root).returncode, 2)  # no interview in a prototype
        self.assertEqual(run("constraints", "init", "--floor", cwd=root).returncode, 0)
        self.assertEqual(len(studio.constraint_rows(root)), 5)
        self.assertFalse((root / studio.OPEN_QUESTIONS).exists())

    def test_production_floor_parks_one_q_per_unanswered_question_and_not_for_architecture(self):
        root = self.project("production")
        done = run("constraints", "init", "--floor", "--set", "C-1=90% of new lines", "--check", "C-1=true", cwd=root)
        self.assertEqual(done.returncode, 0, done.stderr)
        parked = (root / studio.OPEN_QUESTIONS).read_text()
        self.assertEqual(parked.count("\n## Q-"), 3)  # performance, accessibility, security
        self.assertNotIn("C-1 coverage", parked)
        self.assertNotIn("C-5", parked)
        rows = {row["id"]: row for row in studio.constraint_rows(root)}
        self.assertEqual(rows["C-1"]["number"], "90% of new lines")
        self.assertEqual((rows["C-1"]["on_fail"], rows["C-5"]["on_fail"]), ("block", "warn"))

    def test_the_interview_answers_park_nothing(self):
        root = self.project("production")
        done = run("constraints", "init", "--on-fail", "C-2=block", "--check", "C-2=true | cat", cwd=root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((root / studio.OPEN_QUESTIONS).exists())
        row = {row["id"]: row for row in studio.constraint_rows(root)}["C-2"]
        self.assertEqual((row["on_fail"], row["check command"]), ("block", "true | cat"))  # a pipe survives the table
        self.assertEqual(run("constraints", "init", cwd=root).returncode, 2)  # never replaced without --force

    def test_detection_fills_the_check_commands_before_anything_is_asked(self):
        root = self.project("production")
        (root / "package.json").write_text('{"devDependencies": {"eslint": "9", "pa11y-ci": "1"}}')
        (root / ".github/workflows").mkdir(parents=True)
        found = studio.detect_stack(root)
        self.assertEqual((found["stack"], found["test_runner"], found["ci"]), ("node", "npm test", "github-actions"))
        self.assertIn("eslint", found["linters"])
        run("constraints", "init", cwd=root)
        rows = {row["id"]: row for row in studio.constraint_rows(root)}
        self.assertEqual(rows["C-3"]["check command"], "npx --no-install pa11y-ci")
        self.assertEqual(rows["C-4"]["check command"], "npm audit --audit-level=high")

    def test_check_prints_pass_warn_block_and_unchecked_and_exits_one_on_a_block(self):
        root = self.project("production")
        run("constraints", "init", "--check", "C-1=true", "--check", "C-2=false", "--check", "C-4=false",
            "--on-fail", "C-4=block", "--check", "C-3=", cwd=root)
        done = run("constraints", "check", "--json", cwd=root)
        status = {item["id"]: item["status"] for item in json.loads(done.stdout)}
        self.assertEqual(status, {"C-1": "pass", "C-2": "warn", "C-3": "unchecked", "C-4": "block", "C-5": "unchecked"})  # not set: a note
        self.assertEqual(done.returncode, 1)
        self.assertIn("unchecked", run("constraints", "check", cwd=root).stdout)

    def test_init_writes_a_number_only_with_a_check_command(self):
        root = self.project("production")
        bare = {**os.environ, "PATH": "/usr/bin:/bin"}  # a gitleaks on this machine would fill C-4
        self.assertEqual(run("constraints", "init", "--floor", cwd=root, env=bare).returncode, 0)
        for row in studio.constraint_rows(root):  # an empty project: no check can be filled
            self.assertEqual((row["number"], row["check command"]), ("not set", ""), row)
            self.assertRegex((root / "CONSTRAINTS.md").read_text(), rf"(?m)^- {row['id']} .+: .+\.$")  # and it says why
        self.assertEqual(run("constraints", "check", cwd=root).returncode, 0)  # a note, not a failure
        self.assertEqual(len((root / studio.OPEN_QUESTIONS).read_text().split("\n## Q-")) - 1, 4)  # C-5 has no question
        (root / "package.json").write_text("{}")
        run("constraints", "init", "--force", "--check", "C-2=true", cwd=root)
        rows = {row["id"]: row for row in studio.constraint_rows(root)}
        self.assertEqual(rows["C-2"]["number"], "p95 response under 300 ms")
        self.assertEqual((rows["C-4"]["number"], rows["C-4"]["check command"]), ("no high-severity vulnerability", "npm audit --audit-level=high"))
        self.assertEqual(rows["C-3"]["number"], "not set")

    def test_coverage_and_performance_are_filled_only_where_the_project_has_the_tool(self):
        lighthouse = '{"devDependencies": {"@lhci/cli": "0.15"}}'
        cases = [
            ({"Package.swift": ""}, "C-1", "swift test --enable-code-coverage"),
            ({"App.xcodeproj/x": ""}, "C-1", ""),
            ({"package.json": '{"scripts": {"test": "tsc && node --test dist/"}}'}, "C-1",
             "tsc && node --test --experimental-test-coverage --test-coverage-lines=80 dist/"),  # its own arguments stay
            ({"package.json": '{"devDependencies": {"jest": "30"}}'}, "C-1", ""),
            ({"pyproject.toml": "pytest-cov"}, "C-1", "python3 -m pytest -q --cov"),
            ({"package.json": lighthouse, "lighthouserc.json": '{"ci": {"assert": {}}}'}, "C-2", "npx --no-install lhci collect"),
            ({"package.json": lighthouse, "lighthouserc.json": '{"ci": {"upload": {}}}'}, "C-2", ""),
            ({"package.json": lighthouse}, "C-2", ""),
        ]
        for files, cid, command in cases:
            with self.subTest(files=files), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for name, text in files.items():
                    (root / name).parent.mkdir(exist_ok=True)
                    (root / name).write_text(text)
                _, found, why = studio.constraint_defaults(studio.detect_stack(root), root)[cid]
                self.assertTrue(found.startswith(command) if command else found == "", found)
                self.assertEqual(bool(found), not why)

    def test_the_swift_coverage_command_survives_the_table_and_holds_80_percent_of_the_sources(self):
        root = self.project("production").resolve()
        (root / "Package.swift").write_text("")
        (root / "bin").mkdir()
        (root / "bin/swift").write_text('#!/bin/sh\ncase "$*" in *--show-codecov-path*) echo "$PWD/cov.json";; esac\n')
        (root / "bin/swift").chmod(0o755)
        self.assertEqual(run("constraints", "init", "--floor", cwd=root).returncode, 0)
        row = {row["id"]: row for row in studio.constraint_rows(root)}["C-1"]
        self.assertEqual((row["number"], row["check command"]), ("80% of lines", studio.SWIFT_COVERAGE))
        own, dependency = str(root / "Sources/A/A.swift"), str(root / ".build/checkouts/B/Sources/B.swift")
        env = {**os.environ, "PATH": f"{root / 'bin'}:{os.environ['PATH']}"}
        for files, code in (([(own, 8, 10), (dependency, 0, 99)], 0), ([(own, 7, 10), (dependency, 99, 99)], 1), ([(dependency, 9, 9)], 1)):
            with self.subTest(files=files):
                (root / "cov.json").write_text(json.dumps({"data": [{"files": [
                    {"filename": name, "summary": {"lines": {"covered": covered, "count": count}}} for name, covered, count in files]}]}))
                self.assertEqual(subprocess.run(row["check command"], shell=True, cwd=root, env=env, capture_output=True).returncode, code)

    def test_force_keeps_a_row_the_builder_added_and_a_long_command_is_refused(self):
        root = self.project("production")
        run("constraints", "init", cwd=root)
        path = root / "CONSTRAINTS.md"
        path.write_text(path.read_text().replace("| C-5 |", "| C-6 | bundle size | 200 kB | true | warn |\n| C-5 |"))
        self.assertEqual(run("constraints", "init", "--force", cwd=root).returncode, 0)
        self.assertEqual({row["id"]: row for row in studio.constraint_rows(root)}["C-6"]["check command"], "true")
        before = path.read_text()
        self.assertEqual(run("constraints", "init", "--force", "--check", "C-2=true " + "x" * 400, cwd=root).returncode, 2)
        self.assertEqual(path.read_text(), before)

    def test_a_number_given_with_no_check_is_refused(self):
        root = self.project("production")
        done = run("constraints", "init", "--set", "C-1=90% of new lines", cwd=root)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--check C-1=", done.stderr)
        self.assertFalse((root / "CONSTRAINTS.md").exists())

    def test_none_is_a_decision_that_passes_and_needs_no_check(self):
        root = self.project("production")
        done = run("constraints", "init", "--set", "C-1=NONE", cwd=root)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = {row["id"]: row for row in studio.constraint_rows(root)}["C-1"]
        self.assertEqual((row["number"], row["check command"]), ("NONE", ""))
        self.assertEqual(run("constraints", "check", cwd=root).returncode, 0)
        status = {item["id"]: item["status"] for item in json.loads(run("constraints", "check", "--json", cwd=root).stdout)}
        self.assertEqual(status["C-1"], "unchecked")
        self.assertEqual(run("constraints", "init", "--force", "--set", "C-1=80%", cwd=root).returncode, 2)  # still refused

    def test_force_keeps_the_rows_a_call_does_not_name(self):
        root = self.project("production")
        run("constraints", "init", "--set", "C-4=no leak", "--check", "C-4=true", "--on-fail", "C-4=warn", cwd=root)
        rows = lambda: {row["id"]: row for row in studio.constraint_rows(root)}  # noqa: E731
        c4 = ("no leak", "true", "warn")
        get = lambda row: (row["number"], row["check command"], row["on_fail"])  # noqa: E731
        self.assertEqual(run("constraints", "init", "--force", "--set", "C-1=none", cwd=root).returncode, 0)
        self.assertEqual((get(rows()["C-4"]), rows()["C-1"]["number"], rows()["C-1"]["check command"]), (c4, "none", ""))
        run("constraints", "init", "--force", "--set", "C-1=80%", "--check", "C-1=true", cwd=root)
        self.assertEqual((get(rows()["C-4"]), rows()["C-1"]["number"], rows()["C-1"]["check command"]), (c4, "80%", "true"))
        run("constraints", "init", "--force", "--check", "C-4=false", cwd=root)
        self.assertEqual((get(rows()["C-4"]), rows()["C-1"]["check command"]), (("no leak", "false", "warn"), "true"))

    def test_check_names_each_numbered_row_with_no_check_and_fails(self):
        root = self.project("production")
        (root / "CONSTRAINTS.md").write_text("| id | constraint | number | check command | on_fail |\n|---|---|---|---|---|\n"
                                             "| C-1 | coverage | 80% |  | block |\n| C-2 | perf | 5 s |  | warn |\n"
                                             "| C-3 | a11y | not set |  | warn |\n| C-4 | sec |  |  | block |\n| C-5 | arch | 1 | true | warn |\n")
        done = run("constraints", "check", cwd=root)
        self.assertEqual(done.returncode, 1)
        for cid in ("C-1", "C-2"):
            self.assertIn(f"no check for {cid}: add its check command or remove the number", done.stdout)
        self.assertNotIn("no check for C-3", done.stdout)
        self.assertNotIn("no check for C-4", done.stdout)
        status = {item["id"]: item["status"] for item in json.loads(run("constraints", "check", "--json", cwd=root).stdout)}
        self.assertEqual(status, {"C-1": "no_check", "C-2": "no_check", "C-3": "unchecked", "C-4": "unchecked", "C-5": "pass"})

    def test_a_missing_file_says_so_and_a_hand_edited_on_fail_reads_as_block(self):
        root = self.project("production")
        self.assertIn("constraints init", run("constraints", "check", cwd=root).stdout)
        (root / "CONSTRAINTS.md").write_text("| id | constraint | number | check command | on_fail |\n|---|---|---|---|---|\n"
                                             "| C-9 | x | 1 | false | maybe |\n")
        self.assertEqual(run("constraints", "check", cwd=root).returncode, 1)


class EventKitTests(unittest.TestCase):
    def kit(self, *extra: str, files: dict[str, str] | None = None):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for name, text in (files or {}).items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        return root, run("prepare", "--event", *extra, cwd=root)

    def test_it_writes_the_kit_in_an_empty_repository(self):
        root, done = self.kit("--partners", "Acme Cloud,Beta")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads((root / ".product-studio/project.json").read_text())["state"], "event")
        self.assertEqual((root / "env.example").read_text().splitlines()[1:], ["ACME_CLOUD_API_KEY=", "BETA_API_KEY="])
        self.assertIn(".env", (root / ".gitignore").read_text().splitlines())
        self.assertIn("gate dry run", done.stdout)
        self.assertIn("test: not set", done.stdout)

    BRIEF = """# Track brief

## Partner technologies

Minimum count to use: 2

| Partner tech | Bonus offered | Planned use | Source |
|---|---|---|---|
| Acme | credits | the search | https://docs.Acme.io/start and (https://api.acme.io:8443/v1) |
| Beta | prize | the maps | <https://beta.example.com/x> |
| Placeholder | none | none | <link> |

## Side challenges

| Challenge | Prize | Compete | Reason |
|---|---|---|---|
| Side | cash | yes | https://not-a-partner.example.org/rules |
"""

    def test_it_adds_the_hosts_of_the_partner_rows_of_the_track_brief_to_the_allowlist(self):
        root, done = self.kit("--partners", "Acme,Beta", files={".product-studio/ideation/track-brief.md": self.BRIEF})
        self.assertEqual(done.returncode, 0, done.stderr)
        added = ["docs.acme.io", "api.acme.io", "beta.example.com"]
        for host in added:
            self.assertIn(f"added {host}", done.stdout)
        self.assertNotIn("not-a-partner", done.stdout)
        domains = json.loads((root / ".product-studio/project.json").read_text())["profile"]["isolation"]["allowed_domains"]
        self.assertEqual(domains, list(studio.ALLOWED_DOMAINS) + added)
        self.assertFalse([d for d in domains if "*" in d])
        again = run("prepare", "--event", "--partners", "Acme,Beta", cwd=root)
        self.assertNotIn("allowlist: added", again.stdout)
        self.assertEqual(json.loads((root / ".product-studio/project.json").read_text())["profile"]["isolation"]["allowed_domains"], domains)

    def test_with_no_track_brief_it_says_the_allowlist_holds_only_the_defaults(self):
        root, done = self.kit("--partners", "acme")
        self.assertIn("no track-brief.md: the allowlist holds only the defaults", done.stdout)
        domains = json.loads((root / ".product-studio/project.json").read_text())["profile"]["isolation"]["allowed_domains"]
        self.assertEqual(domains, list(studio.ALLOWED_DOMAINS))

    def test_the_key_check_is_a_stub_that_fails_and_never_prints_a_key(self):
        root, _ = self.kit("--partners", "acme")
        script = root / "scripts/studio/check_keys.py"
        env = {"PATH": "/usr/bin:/bin"}
        missing = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, env=env)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("acme: missing", missing.stdout)
        stub = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                              env={**env, "ACME_API_KEY": "sk-secret-123"})
        self.assertEqual(stub.returncode, 1)
        self.assertIn("acme: not wired", stub.stdout)
        self.assertNotIn("sk-secret-123", stub.stdout + stub.stderr)

    def test_a_repository_with_product_code_is_refused_and_left_alone(self):
        root, done = self.kit("--partners", "acme", files={"src/app.py": "print(1)\n"})
        self.assertEqual(done.returncode, 2)
        self.assertIn("product code", done.stderr)
        self.assertFalse((root / ".product-studio").exists() or (root / "env.example").exists())

    def test_harness_files_do_not_count_as_product_code(self):
        root, done = self.kit("--partners", "acme", files={"README.md": "x", "docs/notes.md": "x", ".claude/settings.json": "{}"})
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_second_run_keeps_the_project_file(self):
        root, _ = self.kit("--partners", "acme")
        run("set", "profile.gates.test_cmd=true", cwd=root)
        again = run("prepare", "--event", "--partners", "acme,beta", cwd=root)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("test: true", again.stdout)
        self.assertIn("BETA_API_KEY=", (root / "env.example").read_text())

    def test_prepare_needs_the_event_flag_and_distinct_partner_names(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertNotEqual(run("prepare", cwd=root).returncode, 0)
        self.assertEqual(run("prepare", "--event", "--partners", "a b,a-b", cwd=root).returncode, 2)


class GrowthLoopTests(unittest.TestCase):
    """The growth loop (spec P1-15, 3.6; eval 8): scores from the builder's own answers, at most one offer per report."""

    TODAY = dt.date(2026, 11, 30)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assertEqual(run("init", "Demo", "--state", "prototype", "--plan", "pro", cwd=self.root).returncode, 0)

    @staticmethod
    def event(kind: str, concept: str, decision: str = "", day: str = "2026-11-29") -> dict:
        return {"event": kind, "concept": concept, "decision": decision, "at": f"{day}T10:00:00+00:00"}

    def write(self, *events: dict) -> None:
        path = self.root / studio.SIGNALS
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(item) + "\n" for item in events))

    def report(self, explain: str = "") -> list[str]:
        return studio.learning_report(self.root, studio.load(self.root), explain=explain, today=self.TODAY)

    def test_teach_back_is_asked_only_for_a_marked_concept_and_recorded_with_its_signal(self):
        said = "it makes the numbers smaller, so the model fits"
        bad = run("learning", "record", "quantization", "--said", said, "--rating", "right", cwd=self.root)
        self.assertNotEqual(bad.returncode, 0)  # unmarked: nothing is asked, nothing recorded
        self.assertEqual(run("learning", "mark", "Quantization", cwd=self.root).returncode, 0)
        self.assertEqual(studio.marked(self.root), ["quantization"])
        done = run("learning", "record", "quantization", "--said", said, "--rating", "off", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        records = list((self.root / studio.RECORDS).glob("*-quantization.md"))
        self.assertEqual(len(records), 1)
        self.assertIn(said, records[0].read_text())
        self.assertEqual([item["event"] for item in studio.signals(self.root)], ["explain-off"])
        self.assertNotEqual(run("learning", "record", "quantization", "--said", " ", "--rating", "right", cwd=self.root).returncode, 0)

    def test_the_weights_and_thresholds_are_the_spec_table(self):
        self.assertEqual(studio.SIGNAL_WEIGHTS, {"wait-what": 1, "explain-off": 2, "you-decide": 1, "reversed": 2,
                                                 "explain-right": -2, "override": -3})
        self.assertEqual((studio.GAP, studio.WINDOW, studio.OWNED_DAYS, studio.SILENCE_DAYS), (4, 10, 7, 30))

    def test_wait_what_on_three_decisions_offers_one_lesson_on_that_concept_only(self):
        self.write(self.event("wait-what", "quantization", "D-001"), self.event("wait-what", "lora rank", "D-001"),
                   self.event("wait-what", "quantization", "D-002"), self.event("wait-what", "quantization", "D-003"),
                   self.event("wait-what", "quantization", "D-003"), self.event("explain-off", "lora rank", "D-004"))
        scores = studio.concept_scores(studio.signals(self.root), self.TODAY)
        self.assertEqual((scores["quantization"]["score"], scores["quantization"]["gap"]), (4, True))
        self.assertFalse(scores["lora rank"]["gap"])
        lines = self.report()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("Lesson offer: quantization was unclear on 3 of the last 3 decisions", lines[0])
        self.assertNotIn("lora", lines[0])

    def test_first_time_questions_with_no_repeats_offer_nothing(self):
        concepts = ("quantization", "lora rank", "actor isolation", "metal", "core ml", "swiftdata")
        self.write(*(self.event("wait-what", concept, f"D-00{n}") for n, concept in enumerate(concepts)),
                   *(self.event("wait-what", "quantization", "D-000") for _ in range(4)))  # many questions, one decision
        self.assertEqual({found["score"] for found in studio.concept_scores(studio.signals(self.root), self.TODAY).values()}, {0})
        self.assertEqual(self.report(), [])

    def test_two_declines_silence_the_concept_for_thirty_days(self):
        gap = [self.event("explain-off", "quantization", "D-001"), self.event("explain-off", "quantization", "D-002")]
        self.write(*gap, self.event("declined", "quantization"))
        self.assertTrue(self.report(), "one decline does not silence")
        self.write(*gap, self.event("declined", "quantization"), self.event("declined", "quantization", day="2026-11-29"))
        self.assertEqual(self.report(), [])
        self.assertEqual(studio.lesson_offer(studio.signals(self.root), dt.date(2026, 12, 29)).split(":")[0], "Lesson offer")

    def test_explain_back_at_most_once_and_off_leaves_no_lesson_task(self):
        self.write(self.event("explain-off", "quantization", "D-001"), self.event("explain-off", "quantization", "D-002"))
        lines = self.report(explain="2")
        self.assertEqual(sum("why would you choose it" in line for line in lines), 1)
        self.assertEqual(sum(line.startswith("Lesson offer") for line in lines), 1)
        self.assertEqual(run("learning", "off", cwd=self.root).returncode, 0)
        self.assertEqual(run("learning", "report", "--explain", "2", cwd=self.root).stdout, "")
        done = run("signal", "wait-what", "--concept", "metal", "--decision", "D-003", cwd=self.root)
        self.assertIn("learning is off: nothing logged", done.stdout)
        self.assertEqual(len(studio.signals(self.root)), 2)
        run("learning", "on", cwd=self.root)
        self.assertIn("Lesson offer", run("learning", "report", cwd=self.root).stdout)

    def test_it_is_on_after_an_event_and_says_nothing_until_signals_exist(self):
        self.assertEqual({state: studio.compile_profile(state)["learning"] for state in studio.PRESETS},
                         {"event": "off", "prototype": "on", "production": "on"})
        self.assertEqual(self.report(explain="1"), [])
        self.assertIn("learning/", (self.root / ".product-studio/.gitignore").read_text().splitlines())
        doc = json.loads((self.root / studio.STATE).read_text())
        del doc["profile"]["learning"]  # a file written before the growth loop existed
        (self.root / studio.STATE).write_text(json.dumps(doc))
        self.assertEqual(studio.load(self.root)["profile"]["learning"], "on")

    def test_a_click_counts_only_on_a_concept_already_at_two_and_ownership_needs_spacing(self):
        self.write(self.event("you-decide", "metal", "D-001"), self.event("explain-off", "metal", "D-002"),
                   self.event("you-decide", "metal", "D-003"))
        self.assertEqual(studio.concept_scores(studio.signals(self.root), self.TODAY)["metal"]["score"], 3)
        rights = [self.event("explain-right", "metal", "D-004", "2026-11-20"), self.event("explain-right", "metal", "D-005", "2026-11-26")]
        self.write(*rights)
        self.assertFalse(studio.concept_scores(studio.signals(self.root), self.TODAY)["metal"]["owned"], "6 days is fluency")
        self.write(*rights, self.event("explain-right", "metal", "D-006", "2026-11-27"))
        self.assertTrue(studio.concept_scores(studio.signals(self.root), self.TODAY)["metal"]["owned"])

    def test_one_lesson_a_week_and_three_skips_ask_once_about_the_cadence(self):
        gap = [self.event("explain-off", "metal", "D-001"), self.event("explain-off", "metal", "D-002")]
        self.write(*gap, self.event("lesson", "metal", day="2026-11-27"))
        self.assertEqual(self.report(), [])
        self.write(*gap, *(self.event("declined", concept) for concept in ("a", "b", "c")))
        self.assertIn("declined the last 3 lesson offers", self.report()[0])
        self.assertEqual(self.report(), [], "asked once, then silent")

    def test_show_lists_scores_and_events_and_forget_deletes_one(self):
        self.write(self.event("explain-off", "metal", "D-001"), self.event("override", "swiftdata", "D-002"))
        shown = run("learning", "show", cwd=self.root).stdout
        self.assertIn("metal: score 2, tracked (events 1)", shown)
        self.assertIn("swiftdata: score -3", shown)
        self.assertIn("2. 2026-11-29 override swiftdata D-002", shown)
        self.assertEqual(run("learning", "forget", "1", cwd=self.root).returncode, 0)
        self.assertEqual([item["event"] for item in studio.signals(self.root)], ["override"])
        self.assertEqual(run("learning", "forget", "9", cwd=self.root).returncode, 2)

    def test_a_scored_signal_needs_its_concept_and_decision(self):
        self.assertEqual(run("signal", "wait-what", "--concept", "metal", cwd=self.root).returncode, 2)
        done = run("signal", "wait-what", "--concept", " Actor  Isolation ", "--decision", "D-007", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(studio.signals(self.root)[0]["concept"], "actor isolation")
        self.assertEqual(run("signal", "lesson", "--concept", "metal", cwd=self.root).returncode, 0)
        self.assertEqual(run("learning", "decline", "metal", cwd=self.root).returncode, 0)
        self.assertEqual([item["event"] for item in studio.signals(self.root)], ["wait-what", "lesson", "declined"])


class TrustTests(unittest.TestCase):
    """The trust ramp (spec P1-19): the audit level per task type, from the run trace."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".product-studio").mkdir()

    def land(self, count: int, kind: str | None = None, start: int = 1) -> None:
        with (self.root / ".product-studio/runs.jsonl").open("a") as handle:
            for number in range(start, start + count):
                item = {"task": f"slice {number}", "pr": number, "class": "leaf", "outcome": "landed"}
                handle.write(json.dumps({**item, **({"type": kind} if kind else {})}) + "\n")

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPTS / "studio.py"), "--dir", str(self.root), *args], capture_output=True, text=True)

    def test_a_new_type_is_audited_one_in_five_and_the_sample_is_listed(self):
        self.assertIn("starts at 1 in 5", self.cli("trust").stdout)
        self.land(12)
        found = studio.trust(self.root)["general"]
        self.assertEqual((found["one_in"], found["clean"], found["sampled"]), (5, 12, ["#5 slice 5", "#10 slice 10"]))
        self.assertIn("8 more clean for 1 in 10", self.cli("trust").stdout)

    def test_twenty_clean_leaf_landings_lower_the_sample_to_one_in_ten(self):
        self.land(19)
        self.assertEqual(studio.trust(self.root)["general"]["one_in"], 5)
        self.land(11, start=20)  # 30 landings: samples at 5, 10, 15, 20, then 30
        found = studio.trust(self.root)["general"]
        self.assertEqual(found["one_in"], 10)
        self.assertEqual([item.split()[0] for item in found["sampled"]], ["#5", "#10", "#15", "#20", "#30"])

    def test_one_escaped_defect_resets_that_type_only_and_prints_the_check_to_write(self):
        self.land(25, "ui")
        self.land(25, "data")
        done = self.cli("trust", "--escaped", "#7", "--type", "ui")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("back to 1 in 5", done.stdout)
        self.assertIn("turn it into a check", done.stdout)
        self.assertIn("D-", done.stdout)
        found = studio.trust(self.root)
        self.assertEqual((found["ui"]["one_in"], found["ui"]["clean"], found["ui"]["sampled"], found["ui"]["escaped"]), (5, 0, [], 1))
        self.assertEqual(found["data"]["one_in"], 10)
        self.land(5, "ui", start=100)
        self.assertEqual(studio.trust(self.root)["ui"]["sampled"], ["#104 slice 104"])

    def test_a_stacked_run_and_a_spine_landing_are_not_clean_leaf_landings(self):
        with (self.root / ".product-studio/runs.jsonl").open("a") as handle:
            handle.write(json.dumps({"task": "a", "class": "leaf", "outcome": "stacked"}) + "\n")
            handle.write(json.dumps({"task": "b", "class": "spine", "outcome": "landed"}) + "\n")
        self.assertEqual(studio.trust(self.root)["general"]["clean"], 0)

    def test_escaped_needs_a_pull_request_number_and_a_type(self):
        self.assertNotEqual(self.cli("trust", "--escaped", "7").returncode, 0)
        self.assertNotEqual(self.cli("trust", "--escaped", "seven", "--type", "ui").returncode, 0)
        self.assertFalse((self.root / ".product-studio/runs.jsonl").exists())

    def test_brief_prints_only_types_with_a_sample(self):
        self.land(3)
        self.assertEqual(self.cli("trust", "--brief").stdout, "")
        self.land(2, start=4)
        self.assertIn("audit sample: #5 slice 5", self.cli("trust", "--brief").stdout)



class RetroAndMemoryTests(unittest.TestCase):
    """P1-20: a retro on about 1 session in 5, one change per checkpoint, dated entries that never say "currently"."""

    def project(self, state: str = "production") -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.assertEqual(run("init", "Demo", "--state", state, "--plan", "pro", cwd=root).returncode, 0)
        return root

    def friction(self, root: Path) -> None:
        with (root / studio.FRICTION).open("a") as handle:
            handle.write(json.dumps({"tool": "Bash", "key": "ls", "reason": "prompt"}) + "\n")

    def due(self, root: Path) -> bool:
        done = run("retro", "--due", cwd=root)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.startswith("Retro due")

    def test_a_long_chain_is_one_row_with_its_minutes_and_is_said_once_at_the_next_session(self):
        for state in studio.PRESETS:
            with self.subTest(state), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                studio.save(root, studio.new_project("Demo", state, "max"))
                start = dt.datetime(2026, 12, 27, 1, 0, tzinfo=dt.timezone.utc)
                lines = [{"ts": (start + dt.timedelta(seconds=10 * n)).isoformat(), "event": "PostToolUseFailure", "tool": "Read", "key": "out/a.json", "reason": "x"}
                         for n in range(738)] + [{"ts": (start + dt.timedelta(hours=9)).isoformat(), "tool": "Read", "key": "out/a.json", "reason": "x"}]
                (root / ".product-studio/friction.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
                (row,) = studio.friction(root)
                self.assertEqual((row["count"], row["minutes"]), (739, 122.8))
                self.assertIn("for 123 minutes: Read `out/a.json`", studio.card(root))
                self.assertNotIn("minutes: Read", studio.card(root))

    def test_one_session_in_five_without_friction(self):
        root = self.project()
        self.assertEqual([self.due(root) for _ in range(10)], [False] * 4 + [True] + [False] * 4 + [True])

    def test_a_session_that_logged_friction_goes_first_and_only_once_per_window(self):
        root = self.project()
        self.assertFalse(self.due(root))
        self.friction(root)
        self.assertTrue(self.due(root), "the session after friction goes first")
        self.friction(root)
        self.assertEqual([self.due(root) for _ in range(3)], [False] * 3, "one retro per window of five")
        self.assertFalse(self.due(root))
        self.assertFalse(self.due(root), "the window rolled over: no friction since, so the fifth session is next")
        self.assertEqual([self.due(root) for _ in range(3)], [False, False, True])

    def test_a_patch_needs_a_failure_that_happened_twice(self):
        root = self.project()
        asked = lambda *extra: run("retro", "--patch", "allow ls in settings", "--answers", "ls prompt", *extra, cwd=root)  # noqa: E731
        self.friction(root)
        refused = asked()
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("1 time(s)", refused.stderr)
        self.friction(root)
        (root / studio.RUNS).write_text(json.dumps({"outcome": "ls prompt"}) + "\n")
        done = asked()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("branch: self-patch/allow-ls-in-settings", done.stdout)
        self.assertIn("3 occurrences", done.stdout)
        self.assertIn(".claude/**", done.stdout)
        self.assertIn("never merged automatically", done.stdout)
        self.assertEqual(run("retro", "--patch", "x", cwd=root).returncode, 2, "--answers is required")
        self.assertFalse((root / ".claude").exists(), "the command edits nothing")

    def test_a_patch_is_a_production_practice(self):
        root = self.project("prototype")
        self.friction(root)
        self.friction(root)
        self.assertIn("production", run("retro", "--patch", "x", "--answers", "ls", cwd=root).stderr)
        self.assertIn("production", run("consolidate", cwd=root).stderr)

    def test_consolidate_flags_and_never_fixes(self):
        root = self.project()
        notes = root / studio.NOTES
        old = studio.add_note(root, "Old layout", "The layout of the app.")
        studio.add_note(root, "New layout", "The layout, replacing the old.", supersedes=old)
        studio.add_note(root, "Cites the old", f"See {old} for the layout.")
        (notes / "N-004.md").write_text("# N-004 · 2026-12-01 · Dated\n- Status: active\n\nChanged today, see the log.\n")
        studio.decide(root, "Cache the feed", "slow", lanes="feed")
        studio.decide(root, "Cache the feed.", "slow again", lanes="feed")
        studio.decide(root, "Pick a font", "taste", lanes="ui")
        before = {p: p.read_text() for p in (*notes.glob("*.md"), root / studio.DECISIONS)}
        done = run("consolidate", cwd=root)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = done.stdout
        self.assertRegex(out, rf"N-003.md:\d+: cites {old}, which was superseded")
        self.assertIn("N-004.md:4: relative date word \"today\"", out)
        self.assertIn("N-004.md: orphan", out)
        self.assertNotIn(f"orphan, no other file links to {old}", out, "a superseding note links the old one")
        self.assertIn("D-001 and D-002 are open on the same lanes", out)
        self.assertNotIn("D-003", out)
        self.assertIn("Brief for one agent", out)
        self.assertEqual(before, {p: p.read_text() for p in before}, "it fixes nothing")

    def test_a_clean_project_has_no_flags(self):
        root = self.project()
        studio.add_note(root, "Layout", "The layout.")
        (root / "docs/agent/INDEX.md").write_text("See N-001.\n")
        self.assertTrue(run("consolidate", cwd=root).stdout.startswith("No flags."))

    def test_event_and_prototype_have_one_retro_at_graduate_and_no_counter(self):
        for state in ("event", "prototype"):
            root = self.project(state)
            self.friction(root)
            self.assertEqual(run("retro", "--due", cwd=root).stdout.strip(), "one retro, at graduate")
            self.assertFalse((root / studio.RETRO).exists(), state)
        self.assertEqual({s: studio.compile_profile(s)["retro"] for s in studio.PRESETS},
                         {"event": "graduate", "prototype": "graduate", "production": "sampled"})
        doc = json.loads((root / studio.STATE).read_text())
        del doc["profile"]["retro"]  # a file written before this layer
        (root / studio.STATE).write_text(json.dumps(doc))
        self.assertEqual(studio.load(root)["profile"]["retro"], "graduate")

    def test_done_records_one_change_per_checkpoint(self):
        root = self.project()
        first = run("retro", "--done", "D-001", "--change", "add", cwd=root)
        self.assertNotEqual(first.returncode, 0, "no D- entry yet")
        run("decide", "Add a hook for X", "--why", "blocked 3 times: the same prompt", cwd=root)
        run("decide", "Remove the Y rule", "--why", "", cwd=root)
        self.assertIn("no retro is open", run("retro", "--done", "D-001", "--change", "add", cwd=root).stderr)
        for _ in range(5):
            self.due(root)
        self.assertIn("add, move, remove", run("retro", "--done", "D-001", "--change", "tweak", cwd=root).stderr)
        self.assertIn("failure it answers", run("retro", "--done", "D-002", "--change", "remove", cwd=root).stderr)
        self.assertEqual(run("retro", "--done", "D-001", "--change", "add", cwd=root).returncode, 0)
        again = run("retro", "--done", "D-001", "--change", "move", cwd=root)
        self.assertEqual(again.returncode, 2)
        self.assertIn("one change per checkpoint", again.stderr)
        for _ in range(5):
            self.due(root)
        self.assertEqual(run("retro", "--done", "D-001", "--change", "move", cwd=root).returncode, 0, "the next window is a new checkpoint")

    def test_graduate_has_one_checkpoint(self):
        root = self.project("event")
        run("decide", "Move the rule into a hook", "--why", "broken twice", cwd=root)
        self.assertEqual(run("retro", "--done", "D-001", "--change", "move", cwd=root).returncode, 0)
        self.assertIn("graduate already has one", run("retro", "--done", "D-001", "--change", "add", cwd=root).stderr)

    def test_entries_carry_a_date_and_a_commit_and_a_change_supersedes(self):
        root = self.project()
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"], cwd=root, check=True)
        short = studio._commit(root)
        self.assertTrue(short)
        run("decide", "Use SQLite", "--why", "one file", cwd=root)
        run("decide", "Use Postgres", "--why", "two writers", "--supersedes", "D-001", cwd=root)
        body = (root / studio.DECISIONS).read_text()
        self.assertEqual(body.count(f"- Commit: {short}"), 2)
        self.assertIn(dt.date.today().isoformat(), body)
        self.assertIn("- Status: superseded by D-002", body)
        run("note", "Storage layout", "The cache lives in one folder.", cwd=root)
        second = run("note", "Storage layout", "The cache moved to two folders.", "--supersedes", "N-001", cwd=root)
        self.assertEqual(second.stdout.strip(), "N-002")
        old, new = ((root / studio.NOTES / f"N-00{n}.md").read_text() for n in (1, 2))
        self.assertIn("- Status: superseded by N-002", old)
        self.assertIn(f"- Commit: {short}", new)
        self.assertIn("- Supersedes: N-001", new)
        self.assertIn(dt.date.today().isoformat(), new)
        self.assertNotEqual(run("note", "x", "y", "--supersedes", "N-001", cwd=root).returncode, 0, "N-001 is no longer active")

    def test_the_word_currently_is_refused_in_what_the_script_writes(self):
        root = self.project()
        for args in (("decide", "The cache is currently local", "--why", "x"), ("decide", "Use X", "--why", "Currently slow"),
                     ("note", "Layout", "It is currently flat."), ("park", "Is it currently safe?", "--settle", "test", "--blocks", "BH-001")):
            done = run(*args, cwd=root)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn('"currently"', done.stderr)
        self.assertFalse((root / studio.DECISIONS).exists())
        self.assertFalse((root / studio.NOTES).exists())

    def test_the_pin_points_at_the_standards_and_the_lenses_read_them(self):
        pin = studio.render_pin(studio.new_project("Demo", "production", "pro"))
        self.assertIn("docs/agent/CODING_STANDARDS.md", pin)
        for lens in (ROOT / "skills/review-loop/templates/agents").glob("lens-*.md"):
            self.assertEqual("CODING_STANDARDS.md" in lens.read_text(), lens.name != "lens-doubt.md", lens.name)
        module = json.loads((ROOT / "skills/team-forge/templates/module.json").read_text())
        self.assertIn("docs/agent/CODING_STANDARDS.md", [f["dst"] for f in module["files"]])
        self.assertIn("never followed", (ROOT / "skills/product-studio/references/rules-more.md").read_text())

class PaidAndPrivateTests(unittest.TestCase):
    """Spec P2-15: the ledger and its cap, the private paths in the profile, and the gate on tests."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def project(self, state: str = "event") -> None:
        studio.save(self.root, studio.new_project("Demo", state, "pro"))

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPTS / "studio.py"), "--dir", str(self.root), *args], capture_output=True, text=True)

    def test_the_defaults_are_ask_every_time_and_no_private_path(self):
        for state in ("event", "prototype", "production"):
            profile = studio.compile_profile(state)
            self.assertEqual((profile["budget"]["paid_cap_usd"], profile["merge"]["private_paths"]), (0, []))
        self.assertEqual([studio.compile_profile(s)["budget"]["paid_guard"] for s in ("event", "prototype", "production")], [False, False, True])

    def test_a_version_two_file_without_the_new_fields_loads_with_the_defaults(self):
        self.project()
        path = self.root / studio.STATE
        doc = json.loads(path.read_text())
        for gone in (("budget",), ("merge", "private_paths"), ("isolation", "private_guard")):
            node = doc["profile"]
            for part in gone[:-1]:
                node = node[part]
            del node[gone[-1]]
        path.write_text(json.dumps(doc))
        loaded = studio.load(self.root)["profile"]
        self.assertEqual((loaded["budget"]["paid_cap_usd"], loaded["merge"]["private_paths"], loaded["isolation"]["private_guard"]), (0, [], "prose"))

    def test_the_bad_values_are_refused(self):
        self.project()
        for key, value in (("profile.budget.paid_cap_usd", "-1"), ("profile.budget.paid_cap_usd", '"ten"'),
                           ("profile.merge.private_paths", '"data"'), ("profile.isolation.private_guard", '"sometimes"')):
            with self.subTest(key=key, value=value):
                self.assertEqual(self.cli("set", f"{key}={value}").returncode, 2)

    def test_with_a_cap_of_zero_every_spend_is_a_money_question_and_nothing_is_written(self):
        self.project()
        done = self.cli("spend", "0.40", "embedding run")
        self.assertEqual(done.returncode, 3)
        self.assertIn("--interrupt money", done.stderr)
        self.assertFalse((self.root / studio.LEDGER).exists())

    def test_the_ledger_sums_and_the_cap_stops_the_call_that_would_pass_it(self):
        self.project("prototype")
        self.assertEqual(self.cli("set", "profile.budget.paid_cap_usd=5").returncode, 0)
        for usd, code in (("2", 0), ("2.5", 0), ("0.5", 0), ("0.01", 3)):
            with self.subTest(usd=usd):
                self.assertEqual(self.cli("spend", usd, "image | run").returncode, code)
        rows = [line for line in (self.root / studio.LEDGER).read_text().splitlines() if line.startswith("| 20")]
        self.assertEqual(len(rows), 3)
        self.assertAlmostEqual(studio.ledger_total(self.root), 5.0)
        self.assertIn("| 5.00 |", rows[-1])
        self.assertEqual(self.cli("spend", "0", "x").returncode, 2)
        self.assertEqual(self.cli("spend", "1", " ").returncode, 2)

    def test_a_test_that_names_a_private_path_fails_the_gate_in_production_only(self):
        paths = '["data/users/**", "exports/*.csv"]'
        for state, expected in (("production", 1), ("prototype", 0), ("event", 0)):
            with self.subTest(state=state):
                self.project(state)
                self.assertEqual(self.cli("set", f"profile.merge.private_paths={paths}").returncode, 0)
                (self.root / "tests").mkdir(exist_ok=True)
                (self.root / "tests/test_a.py").write_text("open('data/users/anna.json')\n")
                (self.root / "src").mkdir(exist_ok=True)
                (self.root / "src/loader.py").write_text("open('data/users/anna.json')\n")
                self.assertEqual(self.cli("private-check").returncode, expected)
        self.project("production")
        self.cli("set", f"profile.merge.private_paths={paths}")
        (self.root / "tests/test_a.py").write_text("open('tests/fixtures/anna.json')\n")
        self.assertEqual(self.cli("private-check").returncode, 0)
        (self.root / "tests/test_a.py").write_text("read('exports/day1.csv')\n")
        done = self.cli("private-check")
        self.assertEqual(done.returncode, 1)
        self.assertIn("tests/test_a.py", done.stderr)


class BenchTests(unittest.TestCase):
    def project(self, n: int) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.assertEqual(run("init", "Demo", "--state", "production", "--plan", "pro", cwd=root).returncode, 0)
        for i in range(n):
            big = i % 2 == 0
            outcome = "landed" if big or i % 4 == 1 else "failed"
            run("run", f"task {i}", "--slice", f"s{i}", "--model", f"builder={'opus' if big else 'sonnet'}",
                "--tokens", "1000", "--outcome", outcome, cwd=root)
        return root

    def test_it_refuses_below_thirty_slices(self):
        done = run("bench", cwd=self.project(29))
        self.assertEqual(done.returncode, 2)
        self.assertIn("not enough runs", done.stderr)

    def test_the_table_counts_and_calls_ties_by_margin(self):
        root = self.project(30)
        rows = {r["model"]: r for r in studio.bench_table(studio.bench_slices(root))}
        self.assertEqual((rows["opus"]["landed"], rows["sonnet"]["landed"], rows["sonnet"]["failed"]), (15, 8, 7))
        self.assertTrue(rows["opus"]["tied"])
        self.assertFalse(rows["sonnet"]["tied"])
        self.assertTrue(all(r["tied"] for r in studio.bench_table(studio.bench_slices(root), margin=7)))
        self.assertIn("behind", run("bench", cwd=root).stdout)

    def test_plan_stops_at_the_money_interrupt_and_changes_nothing(self):
        root = self.project(30)
        before = (root / ".product-studio/project.json").read_text()
        done = run("bench", "--plan", "builder=sonnet", cwd=root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Slices to replay: 15 of 30. Token estimate: 15000", done.stdout)
        self.assertIn("money", done.stdout)
        self.assertEqual((root / ".product-studio/project.json").read_text(), before)
        self.assertFalse((root / "docs/agent/budget_ledger.md").exists())

class PlanDefaultTests(unittest.TestCase):
    """3.6.0 item 4: the last plan answer is this machine's default; with none stored, nothing is guessed."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.home = Path(tmp.name) / "project", Path(tmp.name) / "home"
        self.root.mkdir()
        self.env = {**os.environ, "STUDIO_HOME": str(self.home)}

    def init(self, *plan: str) -> subprocess.CompletedProcess[str]:
        return run("init", "Demo", "--state", "prototype", *plan, cwd=self.root, env=self.env)

    def test_no_stored_default_means_no_guess(self):
        done = self.init()
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("Ask the builder", done.stderr)
        self.assertFalse((self.root / ".product-studio/project.json").exists())

    def test_set_plan_writes_the_default_and_init_reads_it(self):
        self.assertEqual(self.init("--plan", "max").returncode, 0)
        self.assertEqual(json.loads((self.home / "defaults.json").read_text()), {"plan": "max"})
        self.assertEqual(run("set", "plan=pro", cwd=self.root, env=self.env).returncode, 0)
        self.assertEqual(json.loads((self.home / "defaults.json").read_text()), {"plan": "pro"})
        other = self.root.parent / "other"
        other.mkdir()
        self.assertEqual(run("init", "Two", "--state", "event", cwd=other, env=self.env).returncode, 0)
        self.assertEqual(json.loads((other / ".product-studio/project.json").read_text())["capabilities"]["plan_profile"], "pro")

    def test_a_home_that_cannot_be_written_warns_and_the_command_goes_on(self):
        self.home.write_text("a file, not a folder")
        done = self.init("--plan", "pro")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("warning", done.stderr)


if __name__ == "__main__":
    unittest.main()
