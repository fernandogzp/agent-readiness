#!/usr/bin/env python3
"""Tests for agent-readiness. Each one builds a throwaway git repository and runs the real script on it.

    python3 test_agent_readiness.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = str(Path(__file__).resolve().parent / "agent-readiness")


def make_repo(files: dict) -> str:
    d = tempfile.mkdtemp(prefix="agent-readiness-test-")
    for name, text in files.items():
        path = Path(d) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "init", "-q", "-b", "main"], cwd=d, check=True)
    subprocess.run([*git, "add", "-A"], cwd=d, check=True)
    return d


def run(*args):
    r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def report(path):
    rc, out = run(path, "--json")
    assert rc == 0, out
    return json.loads(out)[0]


def report_of(case, files):
    d = make_repo(files)
    case.addCleanup(shutil.rmtree, d, True)
    return report(d)


BARE = {"main.py": "print('hi')\n"}

READY = {
    "README.md": "# demo\n\nA small package used by the tests.\n\n## Setup\n\n```\nmake install\nmake test\n```\n" + "More words.\n" * 20,
    "AGENTS.md": "# Agents\n\nBuild with `make build`. Test with `make test`. Lint with `make lint`.\n" + "Detail.\n" * 40,
    "Makefile": "install:\n\tpip install -e .\nbuild:\n\tpython -m build\ntest:\n\tpytest\nlint:\n\truff check .\n",
    "pyproject.toml": "[project]\nname = 'demo'\nrequires-python = '>=3.11'\n\n[tool.ruff]\nselect = ['E', 'F']\n\n"
                      "[tool.ruff.format]\n\n[tool.mypy]\nstrict = true\n\n[tool.pytest.ini_options]\ntestpaths = ['tests']\n",
    ".python-version": "3.12\n",
    ".gitignore": ".env\n.env.*\n*.pem\n*.key\n",
    ".github/workflows/ci.yml": "on: push\njobs:\n  ci:\n    runs-on: ubuntu-latest\n    steps:\n"
                                "      - run: ruff check . && mypy . && pytest --cov\n",
    "src/demo/__init__.py": "",
    "src/demo/core.py": "def add(a: int, b: int) -> int:\n    return a + b\n",
    **{f"tests/test_{i}.py": f"def test_{i}():\n    assert True\n" for i in range(6)},
}


class AgentReadiness(unittest.TestCase):
    def repo(self, files):
        d = make_repo(files)
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_a_bare_repository_is_level_1(self):
        rep = report(self.repo(BARE))
        self.assertEqual(rep["level"], 1)
        self.assertLess(rep["overall"], 40)

    def test_a_prepared_repository_scores_higher_and_passes_testing(self):
        bare, ready = report(self.repo(BARE)), report(self.repo(READY))
        self.assertGreater(ready["overall"], bare["overall"])
        self.assertGreaterEqual(ready["level"], 2)
        passed = {c["id"] for c in ready["criteria"] if c["pass"]}
        for cid in ("lint", "tests_exist", "test_command", "ci_exists", "ci_runs_tests", "agent_doc", "readme_exists"):
            self.assertIn(cid, passed)

    def test_the_level_needs_the_testing_pillar_too(self):
        """Good docs and style, but no tests, no test command and no CI: the overall score clears a gate, the level does not."""
        files = {k: v for k, v in READY.items() if not k.startswith(("tests/", ".github/"))}
        files["Makefile"] = "install:\n\tpip install -e .\nbuild:\n\tpython -m build\nlint:\n\truff check .\n"
        files["pyproject.toml"] = files["pyproject.toml"].split("[tool.pytest")[0]
        files.update({"docs/ARCHITECTURE.md": "# Architecture\n\n" + "One module.\n" * 30,
                      "CONTRIBUTING.md": "# Contributing\n\nOpen a pull request.\n",
                      ".env.example": "TOKEN=change-me\n",
                      ".pre-commit-config.yaml": "repos: []\n",
                      ".github/dependabot.yml": "version: 2\nupdates: []\n",
                      ".github/pull_request_template.md": "## Test plan\n"})
        rep = report(self.repo(files))
        self.assertEqual(rep["pillars"]["testing"], 0)
        self.assertGreaterEqual(rep["overall"], 40)
        self.assertEqual(rep["level"], 1)

    def test_a_criterion_that_does_not_apply_leaves_the_count(self):
        rep = report(self.repo({"README.md": "# notes\n", "notes.txt": "x\n"}))
        by_id = {c["id"]: c for c in rep["criteria"]}
        self.assertFalse(by_id["typecheck"]["applicable"])
        self.assertLess(rep["applicable"], len(rep["criteria"]))

    def test_an_extensionless_script_with_a_shebang_gives_its_language(self):
        """A tool that is one script with no extension, like ci-fast, is still Python."""
        test = {"test_tool.py": "def test_x():\n    assert True\n"}
        for first, lang in (("#!/usr/bin/env python3", "py"), ("#!/usr/bin/python3.12", "py"),
                            ("#!/usr/bin/python", "py"), ("#! /usr/bin/env -S python3 -u", "py"),
                            ("#!/usr/bin/env node", "js"), ("#!/usr/bin/env -S node --no-warnings", "js")):
            with self.subTest(first=first):
                rep = report(self.repo({"tool": first + "\nprint('hi')\n", **test}))
                self.assertEqual(rep["langs"], [lang])
                by_id = {c["id"]: c for c in rep["criteria"]}
                self.assertTrue(by_id["tests_exist"]["applicable"])

    def test_a_shebang_that_names_no_known_language_gives_none(self):
        test = {"test_tool.py": "def test_x():\n    assert True\n"}
        for name, text in (("bash shebang", "#!/bin/bash\necho hi\n"),
                           ("env sh shebang", "#!/usr/bin/env sh\necho hi\n"),
                           ("a comment that mentions python", "# python3 script, run it with python3\nprint('hi')\n"),
                           ("python on the second line", "#!/bin/bash\n# exec python3 later\n"),
                           ("a shebang with a space before it", " #!/usr/bin/env python3\nprint('hi')\n")):
            with self.subTest(name):
                rep = report(self.repo({"tool": text, "notes.txt": "x\n"}))
                self.assertEqual(rep["langs"], [])
        # a shell script is not Python even when a test file sits beside it
        self.assertEqual(report(self.repo({"tool": "#!/bin/bash\necho hi\n", **test}))["langs"], [])

    def test_only_files_without_an_extension_are_read_for_a_shebang(self):
        files = {"run.sh": "#!/usr/bin/env python3\nprint('hi')\n", "notes.txt": "#!/usr/bin/env python3\n"}
        self.assertEqual(report(self.repo(files))["langs"], [])

    def test_a_helper_script_does_not_add_a_language_to_a_repository_that_has_one(self):
        files = {"go.mod": "module demo\n\ngo 1.22\n", "main.go": "package main\n", "release": "#!/usr/bin/env python3\n"}
        self.assertEqual(report(self.repo(files))["langs"], ["go"])
        # and a script in a scripts/ directory is a helper, not the project
        self.assertEqual(report(self.repo({"scripts/release": "#!/usr/bin/env python3\n"}))["langs"], [])

    def test_a_tracked_env_file_fails_the_secret_check(self):
        rep = report(self.repo({**BARE, ".env": "TOKEN=x\n"}))
        by_id = {c["id"]: c for c in rep["criteria"]}
        self.assertFalse(by_id["no_tracked_secrets"]["pass"])

    def test_every_failed_criterion_comes_with_a_fix(self):
        rep = report(self.repo(BARE))
        for c in rep["criteria"]:
            if c["applicable"] and not c["pass"]:
                self.assertTrue(c["fix"], c["id"])
        self.assertLessEqual(len(rep["top_fixes"]), 3)

    def test_it_never_runs_the_repository(self):
        d = self.repo({**READY,
                       "setup.py": "open('RAN', 'w').write('setup')\n",
                       "conftest.py": "open('RAN', 'w').write('conftest')\n",
                       "Makefile": "test:\n\ttouch RAN\n"})
        before = sorted(p.name for p in Path(d).iterdir())
        for flag in ("--json", "--md"):
            self.assertEqual(run(d, flag)[0], 0)
        self.assertEqual(run(d)[0], 0)
        self.assertEqual(sorted(p.name for p in Path(d).iterdir()), before)
        self.assertFalse((Path(d) / "RAN").exists())

    def test_markdown_table_has_one_row_per_repository(self):
        a, b = self.repo(BARE), self.repo(READY)
        rc, out = run(a, b, "--md")
        self.assertEqual(rc, 0)
        self.assertEqual(len([line for line in out.splitlines() if line.startswith("| ")]), 3)

    def test_pillar_scores_are_percentages_out_of_100(self):
        rep = report(self.repo(READY))
        self.assertEqual(rep["pillars"]["testing"], 100)
        for value in rep["pillars"].values():
            if value is not None:
                self.assertGreaterEqual(value, 0)
                self.assertLessEqual(value, 100)

    def test_the_level_gate_is_inclusive_at_exactly_the_threshold(self):
        """Overall exactly 40 with testing above the gate is level 2, not level 1."""
        files = {
            "src/a.py": "x = 1\n",
            "src/b.py": "y = 2\n",
            "src/c.py": "z = 3\n",
            "tests/test_a.py": "def test_a():\n    assert True\n",
            "tests/test_b.py": "def test_b():\n    assert True\n",
            "tests/test_c.py": "def test_c():\n    assert True\n",
            "pytest.ini": "[pytest]\n",
            ".github/workflows/ci.yml": "on: push\njobs:\n  ci:\n    runs-on: ubuntu-latest\n    steps: []\n",
            "README.md": "# demo\n\nA demo repository used by the tests.\n\n## Setup\n\nRun it.\n" + "More words.\n" * 20,
            "AGENTS.md": "# Agents\n\nRun the tests with `pytest`.\n" + "Detail.\n" * 60,
            "docs/ARCHITECTURE.md": "# Architecture\n\nOne module.\n",
            "CONTRIBUTING.md": "# Contributing\n\nOpen a pull request.\n",
            ".env.example": "TOKEN=change-me\n",
            ".gitignore": ".env\n*.pem\n*.key\n",
        }
        rep = report(self.repo(files))
        self.assertEqual(rep["overall"], 40)
        self.assertEqual(rep["pillars"]["testing"], 50)
        self.assertEqual(rep["level"], 2)

    def test_a_missing_ci_config_hides_its_dependent_failures_from_top_fixes(self):
        files = {k: v for k, v in READY.items() if k != ".github/workflows/ci.yml"}
        rep = report(self.repo(files))
        ids = [x["id"] for x in rep["top_fixes"]]
        self.assertIn("ci_exists", ids)
        self.assertNotIn("ci_runs_tests", ids)
        self.assertNotIn("ci_style", ids)

    def test_build_is_not_applicable_without_a_language_or_build_file(self):
        rep = report(self.repo(BARE))
        build = next(c for c in rep["criteria"] if c["id"] == "build_entry")
        self.assertFalse(build["applicable"])
        self.assertFalse(build["pass"])
        self.assertEqual(build["evidence"], "n/a")

    def test_pyproject_scripts_declare_a_build_entry(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n\n[project.scripts]\ndemo = 'demo:main'\n",
                 "src/demo.py": "def main():\n    pass\n"}
        rep = report(self.repo(files))
        build = next(c for c in rep["criteria"] if c["id"] == "build_entry")
        self.assertTrue(build["applicable"])
        self.assertTrue(build["pass"])
        self.assertEqual(build["evidence"], "pyproject scripts")

    def test_a_versioned_dockerfile_declares_a_build_entry(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n",
                 "Dockerfile.dev": "FROM python:3.12\n"}
        rep = report(self.repo(files))
        build = next(c for c in rep["criteria"] if c["id"] == "build_entry")
        self.assertTrue(build["applicable"])
        self.assertTrue(build["pass"])
        self.assertEqual(build["evidence"], "Dockerfile")

    def test_a_directory_that_is_not_a_repository_is_refused(self):
        d = tempfile.mkdtemp(prefix="agent-readiness-test-")
        self.addCleanup(shutil.rmtree, d, True)
        rc, out = run(d)
        self.assertNotEqual(rc, 0)
        self.assertIn("not a git repo", out)

    def test_a_repository_without_a_readme_fails_the_readme_criterion(self):
        rep = report(self.repo(BARE))
        readme = next(c for c in rep["criteria"] if c["id"] == "readme_exists")
        self.assertTrue(readme["applicable"])
        self.assertFalse(readme["pass"])
        self.assertEqual(readme["evidence"], "no root README")

    def test_a_readme_of_exactly_200_bytes_passes(self):
        rep = report(self.repo({**BARE, "README.md": "x" * 200}))
        readme = next(c for c in rep["criteria"] if c["id"] == "readme_exists")
        self.assertTrue(readme["applicable"])
        self.assertTrue(readme["pass"])
        self.assertEqual(readme["evidence"], "README.md 200B")

    def test_test_command_is_not_applicable_without_a_language(self):
        rep = report(self.repo({"README.md": "# notes\n"}))
        cmd = next(c for c in rep["criteria"] if c["id"] == "test_command")
        self.assertFalse(cmd["applicable"])
        self.assertFalse(cmd["pass"])
        self.assertEqual(cmd["evidence"], "n/a")

    def test_a_placeholder_npm_test_script_does_not_declare_a_test_command(self):
        files = {"package.json": json.dumps({"name": "demo", "scripts": {
                     "test": 'echo "Error: no test specified" && exit 1'}}),
                 "index.js": "console.log('hi')\n"}
        rep = report(self.repo(files))
        cmd = next(c for c in rep["criteria"] if c["id"] == "test_command")
        self.assertTrue(cmd["applicable"])
        self.assertFalse(cmd["pass"])

    def test_a_makefile_test_target_declares_the_test_command(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n", "main.py": "print('hi')\n",
                 "Makefile": "test:\n\tpytest\n"}
        rep = report(self.repo(files))
        cmd = next(c for c in rep["criteria"] if c["id"] == "test_command")
        self.assertTrue(cmd["applicable"])
        self.assertTrue(cmd["pass"])
        self.assertEqual(cmd["evidence"], "Makefile test target")

    def test_typecheck_without_a_language_reports_na_not_an_error(self):
        """No code language: the criterion is a real n/a with evidence, not an internal error."""
        rep = report(self.repo({"README.md": "# notes\n", "notes.txt": "x\n"}))
        tc = next(c for c in rep["criteria"] if c["id"] == "typecheck")
        self.assertFalse(tc["applicable"])
        self.assertFalse(tc["pass"])
        self.assertEqual(tc["evidence"], "n/a")

    def test_plain_js_with_checkjs_passes_typecheck(self):
        """A JS-only repo is checked through jsconfig.json's checkJs."""
        files = {"package.json": json.dumps({"name": "demo"}),
                 "jsconfig.json": '{"compilerOptions": {"checkJs": true}}\n',
                 "index.js": "console.log(\'hi\')\n"}
        rep = report(self.repo(files))
        self.assertEqual(rep["langs"], ["js"])
        tc = next(c for c in rep["criteria"] if c["id"] == "typecheck")
        self.assertTrue(tc["applicable"])
        self.assertTrue(tc["pass"])
        self.assertEqual(tc["evidence"], "checkJs")

    def test_plain_js_without_checkjs_fails_typecheck_for_that_reason(self):
        files = {"package.json": json.dumps({"name": "demo"}),
                 "index.js": "console.log(\'hi\')\n"}
        rep = report(self.repo(files))
        self.assertEqual(rep["langs"], ["js"])
        tc = next(c for c in rep["criteria"] if c["id"] == "typecheck")
        self.assertTrue(tc["applicable"])
        self.assertFalse(tc["pass"])
        self.assertEqual(tc["evidence"], "plain JS without checkJs/tsconfig")

    def test_a_tsconfig_covers_js_files_beside_ts_without_checkjs(self):
        """js next to ts is checked through the tsconfig; no checkJs key is needed then."""
        files = {"tsconfig.json": '{"compilerOptions": {}}\n',
                 **{f"m{i}.ts": "export const x = 1;\n" for i in range(3)},
                 **{f"m{i}.js": "module.exports = 1;\n" for i in range(3)}}
        rep = report(self.repo(files))
        self.assertEqual(rep["langs"], ["js", "ts"])
        tc = next(c for c in rep["criteria"] if c["id"] == "typecheck")
        self.assertTrue(tc["applicable"])
        self.assertTrue(tc["pass"])
        self.assertEqual(tc["evidence"], "tsconfig")

    def test_markdown_separator_has_a_cell_for_every_column(self):
        rc, out = run(self.repo(BARE), "--md")
        self.assertEqual(rc, 0)
        lines = out.splitlines()
        header = [cell.strip() for cell in lines[0].strip("|").split("|")]
        separator = [cell.strip() for cell in lines[1].strip("|").split("|")]
        self.assertEqual(separator, ["---"] * len(header))

    def test_markdown_shows_langs_or_a_dash_and_the_test_file_count(self):
        py = self.repo(READY)
        none = self.repo({"README.md": "# notes\n", "notes.txt": "x\n"})
        rc, out = run(py, none, "--md")
        self.assertEqual(rc, 0)
        lines = out.splitlines()
        header = [cell.strip() for cell in lines[0].strip("|").split("|")]
        rows = {}
        for line in lines[2:]:
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            rows[cells[0]] = cells
        li, ti = header.index("langs"), header.index("test files")
        py_cells = rows[Path(py).name]
        none_cells = rows[Path(none).name]
        self.assertEqual(py_cells[li], "py")
        self.assertEqual(py_cells[ti], "6")
        self.assertEqual(none_cells[li], "-")
        self.assertEqual(none_cells[ti], "0")

    def test_no_arguments_prints_usage_and_exits_two(self):
        """A repository is required: with none on the command line, print usage and exit 2."""
        rc, out = run()
        self.assertEqual(rc, 2)
        self.assertIn("Usage:", out)

    def test_help_flag_next_to_a_path_prints_usage_and_scores_nothing(self):
        """--help takes precedence over a path argument: nothing is scored."""
        d = self.repo(BARE)
        _, out = run("--help", d)
        self.assertIn("Usage:", out)
        self.assertNotIn(Path(d).name, out)

    def test_formatter_is_na_with_evidence_for_a_repo_without_a_language(self):
        rep = report(self.repo({"README.md": "# notes\n", "notes.txt": "x\n"}))
        f = next(c for c in rep["criteria"] if c["id"] == "formatter")
        self.assertFalse(f["applicable"])
        self.assertFalse(f["pass"])
        self.assertEqual(f["evidence"], "n/a")

    def test_a_prettier_config_passes_the_formatter_criterion(self):
        files = {"package.json": '{"name": "demo"}\n',
                 "index.js": "console.log('hi')\n",
                 ".prettierrc": "{}\n"}
        rep = report(self.repo(files))
        f = next(c for c in rep["criteria"] if c["id"] == "formatter")
        self.assertTrue(f["applicable"])
        self.assertTrue(f["pass"])
        self.assertEqual(f["evidence"], ".prettierrc")

    def test_a_pyproject_formatter_section_passes_the_formatter_criterion(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n\n[tool.black]\nline-length = 100\n",
                 "main.py": "print('hi')\n"}
        rep = report(self.repo(files))
        f = next(c for c in rep["criteria"] if c["id"] == "formatter")
        self.assertTrue(f["applicable"])
        self.assertTrue(f["pass"])
        self.assertEqual(f["evidence"], "pyproject formatter")

    def test_lint_is_na_with_evidence_for_a_repo_without_a_language(self):
        rep = report(self.repo({"README.md": "# notes\n", "notes.txt": "x\n"}))
        lint = next(c for c in rep["criteria"] if c["id"] == "lint")
        self.assertFalse(lint["applicable"])
        self.assertFalse(lint["pass"])
        self.assertEqual(lint["evidence"], "n/a")

    def test_a_single_linter_config_is_reported_as_lint_evidence(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n",
                 "main.py": "print('hi')\n",
                 ".flake8": "[flake8]\nmax-line-length = 100\n"}
        rep = report(self.repo(files))
        lint = next(c for c in rep["criteria"] if c["id"] == "lint")
        self.assertTrue(lint["applicable"])
        self.assertTrue(lint["pass"])
        self.assertEqual(lint["evidence"], ".flake8")

    def test_a_setup_cfg_flake8_section_passes_the_lint_criterion(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n",
                 "main.py": "print('hi')\n",
                 "setup.cfg": "[flake8]\nmax-line-length = 100\n"}
        rep = report(self.repo(files))
        lint = next(c for c in rep["criteria"] if c["id"] == "lint")
        self.assertTrue(lint["applicable"])
        self.assertTrue(lint["pass"])
        self.assertEqual(lint["evidence"], "setup.cfg/tox.ini flake8")

    def test_tests_substantial_is_na_without_a_language(self):
        rep = report(self.repo({"README.md": "# notes\n", "notes.txt": "x\n"}))
        sub = next(c for c in rep["criteria"] if c["id"] == "tests_substantial")
        self.assertFalse(sub["applicable"])
        self.assertFalse(sub["pass"])
        self.assertEqual(sub["evidence"], "n/a")

    def test_tests_substantial_is_na_when_there_are_no_source_files(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n",
                 **{f"tests/test_{i}.py": "def test_i():\n    assert True\n" for i in range(5)}}
        rep = report(self.repo(files))
        sub = next(c for c in rep["criteria"] if c["id"] == "tests_substantial")
        self.assertFalse(sub["applicable"])
        self.assertFalse(sub["pass"])
        self.assertEqual(sub["evidence"], "n/a")

    def test_tests_substantial_scores_with_a_single_source_file(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n",
                 "main.py": "print('hi')\n",
                 **{f"tests/test_{i}.py": "def test_i():\n    assert True\n" for i in range(5)}}
        rep = report(self.repo(files))
        sub = next(c for c in rep["criteria"] if c["id"] == "tests_substantial")
        self.assertTrue(sub["applicable"])
        self.assertTrue(sub["pass"])
        self.assertEqual(sub["evidence"], "5/1 = 500%")

    def test_agent_doc_substance_fails_with_no_agent_doc_when_none_exists(self):
        """Without an agent doc the criterion is a real failure, not an internal error."""
        rep = report(self.repo(BARE))
        sub = next(c for c in rep["criteria"] if c["id"] == "agent_doc_substance")
        self.assertTrue(sub["applicable"])
        self.assertFalse(sub["pass"])
        self.assertEqual(sub["evidence"], "no agent doc")

    def test_agent_doc_substance_needs_both_enough_size_and_commands(self):
        """A short doc with a command, or a long doc without one, does not pass substance."""
        short = "# Agents\n\nRun pytest.\n"
        rep = report(self.repo({**BARE, "AGENTS.md": short}))
        sub = next(c for c in rep["criteria"] if c["id"] == "agent_doc_substance")
        self.assertFalse(sub["pass"])
        self.assertEqual(sub["evidence"], f"AGENTS.md {len(short)}B, too short (< 500B)")

        long_no_cmd = "# Agents\n\n" + "Detail.\n" * 80
        rep = report(self.repo({**BARE, "AGENTS.md": long_no_cmd}))
        sub = next(c for c in rep["criteria"] if c["id"] == "agent_doc_substance")
        self.assertFalse(sub["pass"])
        self.assertEqual(sub["evidence"], f"AGENTS.md {len(long_no_cmd)}B, no run/test/lint commands")

    def test_a_passing_criterion_has_no_fix(self):
        rep = report(self.repo(READY))
        lint = next(c for c in rep["criteria"] if c["id"] == "lint")
        self.assertTrue(lint["applicable"])
        self.assertTrue(lint["pass"])
        self.assertIsNone(lint["fix"])

    def test_top_fixes_drop_tests_substantial_when_tests_exist_fails(self):
        files = {k: v for k, v in READY.items() if k not in {f"tests/test_{i}.py" for i in range(2, 6)}}
        rep = report(self.repo(files))
        by_id = {c["id"]: c for c in rep["criteria"]}
        self.assertFalse(by_id["tests_exist"]["pass"])
        self.assertFalse(by_id["tests_substantial"]["pass"])
        ids = [x["id"] for x in rep["top_fixes"]]
        self.assertIn("tests_exist", ids)
        self.assertNotIn("tests_substantial", ids)


class LangFix(unittest.TestCase):
    def repo(self, files):
        d = make_repo(files)
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def fix_for(self, files, criterion):
        rep = report(self.repo(files))
        return {c["id"]: c for c in rep["criteria"]}[criterion]["fix"]

    def test_formatter_fix_omits_python_hint_for_a_javascript_repo(self):
        fix = self.fix_for({"package.json": '{"name": "demo"}\n'}, "formatter")
        self.assertIn("ts/js:", fix)
        self.assertNotIn("py:", fix)

    def test_formatter_fix_omits_ts_hint_for_a_python_repo(self):
        fix = self.fix_for({"pyproject.toml": "[project]\nname = 'demo'\n"}, "formatter")
        self.assertIn("py:", fix)
        self.assertNotIn("ts/js:", fix)

    def test_lint_fix_omits_go_hint_for_a_python_and_rust_repo(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n",
                 "Cargo.toml": "[package]\nname = 'demo'\nversion = '0.1.0'\n"}
        fix = self.fix_for(files, "lint")
        self.assertIn("py:", fix)
        self.assertNotIn("go:", fix)


class FalseResults(unittest.TestCase):
    def criterion(self, files, cid):
        d = make_repo(files)
        self.addCleanup(shutil.rmtree, d, True)
        return {c["id"]: c for c in report(d)["criteria"]}[cid]

    def test_a_gitignore_that_leaves_dot_env_tracked_does_not_cover_it(self):
        for line in (".env.local", ".env.*", "!.env", ".env/", "*.env\n!.env"):
            c = self.criterion({**BARE, ".gitignore": line + "\n*.pem\n"}, "gitignore_secrets")
            self.assertFalse(c["pass"], line)

    def test_a_gitignore_pattern_that_matches_dot_env_covers_it(self):
        for line in (".env", "/.env", "**/.env", ".env*", "*.env", "*.env*", ".e*", ".env   ", ".env\r"):
            c = self.criterion({**BARE, ".gitignore": line + "\n*.pem\n"}, "gitignore_secrets")
            self.assertTrue(c["pass"], (line, c["evidence"]))

    def test_an_env_file_with_a_name_before_the_dot_is_a_tracked_secret(self):
        for name in ("prod.env", "deploy/production.env"):
            c = self.criterion({**BARE, name: "TOKEN=x\n"}, "no_tracked_secrets")
            self.assertFalse(c["pass"], name)

    def test_a_name_env_is_reported_by_its_name_and_the_report_says_so(self):
        for name, text in (("prod.env", "TOKEN=x\n"), ("versions.env", "NODE_VERSION=20\n"), ("config/common.env", "")):
            c = self.criterion({**BARE, name: text}, "no_tracked_secrets")
            self.assertEqual((c["pass"], c["evidence"]), (False, f"tracked: {name} (a name.env is judged by its name, it was not read)"))
        for name in (".env", ".env.local", "secrets.env", "id_rsa"):
            c = self.criterion({**BARE, name: "x\n"}, "no_tracked_secrets")
            self.assertEqual((c["pass"], c["evidence"]), (False, f"tracked: {name}"))

    def test_a_sure_secret_is_not_pushed_out_of_the_list(self):
        files = {**BARE, **{f"{c}.env": "A=1\n" for c in "abcde"}, "z/id_rsa": "x\n"}
        evidence = self.criterion(files, "no_tracked_secrets")["evidence"]
        self.assertTrue(evidence.startswith("tracked: z/id_rsa, a.env, b.env, c.env (+2)"), evidence)

    def test_a_public_certificate_is_not_a_secret_also_when_it_is_deleted_on_disk(self):
        path = make_repo({**BARE, "ca.pem": "-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n"})
        self.addCleanup(shutil.rmtree, path, True)
        for _ in range(2):
            self.assertTrue(next(c for c in report(path)["criteria"] if c["id"] == "no_tracked_secrets")["pass"])
            (Path(path) / "ca.pem").unlink(missing_ok=True)

    def test_a_public_key_in_gitignore_covers_no_secret(self):
        for line, covers in (("id_rsa.pub", False), ("id_rsa", True), ("id_rsa*", True), ("id_*", True), ("id_ed25519", True), ("*.pem", True), ("**/*.key", True), ("*.p12", True),
                             ("secrets/", True), ("/secret", True), ("*.pub", False), ("*.pem\n!*.pem", False), ("# *.pem", False)):
            c = self.criterion({**BARE, ".gitignore": f".env\n{line}\n"}, "gitignore_secrets")
            self.assertEqual(c["pass"], covers, (line, c["evidence"]))

    def test_a_folder_that_ignores_all_its_files_says_nothing_about_keys(self):
        keep = {"storage/logs/.gitignore": "*\n!.gitignore\n", "logs/.gitignore": "/*\n"}
        self.assertFalse(self.criterion({**BARE, ".gitignore": ".env\n", **keep}, "gitignore_secrets")["pass"])
        self.assertTrue(self.criterion({**BARE, ".gitignore": ".env\n", **keep, "certs/.gitignore": "*.key\n"}, "gitignore_secrets")["pass"])
        for line in ("id_rsa_deploy", "id_rsa_*", "id_rsa.*", "/id_ed25519"):
            self.assertTrue(self.criterion({**BARE, ".gitignore": f".env\n{line}\n"}, "gitignore_secrets")["pass"], line)

    def test_a_circleci_config_that_goes_on_in_a_folder_below(self):
        files = {**BARE, "pyproject.toml": "[project]\nname = 'x'\n", ".circleci/config.yml": "setup: true\n", ".circleci/workflows/main.yml": "run: pytest && ruff check .\n"}
        for cid in ("ci_runs_tests", "ci_style"):
            self.assertTrue(self.criterion(files, cid)["pass"], cid)

    def test_an_odd_package_json_elsewhere_does_not_hide_what_is_declared(self):
        files = {**BARE, "pyproject.toml": "[project]\nname = 'x'\nrequires-python = '>=3.11'\n", "pytest.ini": "[pytest]\n", "docs/package.json": '{"engines": "node >= 18", "scripts": ["x"]}'}
        for cid in ("runtime_pin", "test_command"):
            c = self.criterion(files, cid)
            self.assertTrue(c["pass"], (cid, c["evidence"]))

    def test_only_a_yaml_file_is_a_circleci_config(self):
        for name, there in ((".circleci/config.yml", True), (".circleci/other-yaml", False), (".circleci/notes/x.yml", False)):
            c = self.criterion({**BARE, "pyproject.toml": "[project]\nname = 'x'\n", name: "x: 1\n"}, "ci_exists")
            self.assertEqual(c["pass"], there, name)

    def test_a_byte_order_mark_does_not_hide_the_language_of_a_script(self):
        d = make_repo({"tool": "\ufeff#!/usr/bin/env python3\nprint(1)\n"})
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(report(d)["langs"], ["py"])

    def test_what_could_not_be_checked_counts_and_says_so(self):
        good = {"name": "x", "scripts": {"test": "jest"}, "engines": {"node": "20"}}
        base = report_of(self, {"index.js": "1\n", "package.json": json.dumps(good)})
        for odd in ({**good, "scripts": ["jest"]}, {**good, "engines": "20"}, {**good, "scripts": 5, "engines": ["20"]}):
            got = report_of(self, {"index.js": "1\n", "package.json": json.dumps(odd)})
            self.assertEqual(got["applicable"], base["applicable"], odd)
            self.assertLessEqual(got["overall"], base["overall"], odd)

    def test_the_size_of_an_agent_doc_is_in_bytes(self):
        text = "run `make test`: " + "\u6d4b" * 170                       # 187 letters, 527 bytes
        c = self.criterion({**BARE, "AGENTS.md": text}, "agent_doc_substance")
        self.assertTrue(c["pass"], c["evidence"])
        self.assertIn("527B", c["evidence"])

    def test_an_example_env_file_is_not_a_tracked_secret(self):
        for name in ("example.env", "sample.env", "prod.example.env", "env-template.env", ".env.example", "docker/default.env", "versions.defaults.env"):
            c = self.criterion({**BARE, name: "TOKEN=\n"}, "no_tracked_secrets")
            self.assertTrue(c["pass"], (name, c["evidence"]))

    def ci(self, step):
        return {**BARE, "pyproject.toml": "[project]\nname = 'demo'\n",
                ".github/workflows/ci.yml": "on: push\njobs:\n  ci:\n    steps:\n" + step}

    def test_a_comment_in_ci_runs_nothing(self):
        step = ("      # TODO: add pytest, ruff and gitleaks\n"
                "      - run: echo hi  # then pytest --cov and codeql\n")
        for cid in ("ci_runs_tests", "ci_style", "coverage", "secret_scanning", "sast_ci"):
            self.assertFalse(self.criterion(self.ci(step), cid)["pass"], cid)

    def test_a_hash_inside_quotes_does_not_hide_the_command_after_it(self):
        for step in ('      - run: echo "# tests" && pytest\n', "      - run: echo ' # ' && pytest\n",
                     "      # it's the tests\n      - run: pytest\n",
                     "      - run: echo ${#PATH} && pytest\n"):
            self.assertTrue(self.criterion(self.ci(step), "ci_runs_tests")["pass"], step)

    def test_a_strict_tsconfig_with_globs_in_it_is_strict(self):
        text = ('{\n  // paths\n  "compilerOptions": {"paths": {"@/*": ["./src/*"]}, "strict": true},\n'
                '  "include": ["**/*.ts"] /* all */\n}\n')
        c = self.criterion({"tsconfig.json": text, "a.ts": "export const a = 1\n"}, "typecheck_strict")
        self.assertTrue(c["pass"], c["evidence"])

    def test_strict_or_checkjs_in_a_comment_does_not_count(self):
        text = '{\n  // "strict": true,\n  /* "checkJs": true */\n  "compilerOptions": {}\n}\n'
        self.assertFalse(self.criterion({"tsconfig.json": text}, "typecheck_strict")["pass"])
        self.assertFalse(self.criterion({"jsconfig.json": text, "package.json": "{}\n"}, "typecheck")["pass"])

    def test_the_config_of_another_language_does_not_pass_lint_or_formatter(self):
        py = {"pyproject.toml": "[project]\nname = 'demo'\n"}
        js = {"package.json": '{"name": "demo"}\n'}
        for files in ({**py, ".prettierrc": "{}\\n", ".eslintrc": "{}\\n"},
                      {**js, "ruff.toml": "line-length = 100\\n"}):
            for cid in ("lint", "formatter"):
                c = self.criterion(files, cid)
                self.assertFalse(c["pass"], (sorted(files), cid, c["evidence"]))

    def test_the_config_of_one_of_the_languages_passes(self):
        files = {"pyproject.toml": "[project]\nname = 'demo'\n", "package.json": '{"name": "demo"}\n',
                 ".prettierrc": "{}\n", ".eslintrc": "{}\n"}
        for cid in ("lint", "formatter"):
            self.assertTrue(self.criterion(files, cid)["pass"], cid)

    def test_h_prints_the_usage(self):
        rc, out = run("-h")
        self.assertEqual(rc, 2)
        self.assertIn("Usage:", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
