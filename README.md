# agent-readiness

A read-only scorecard for git repositories. It counts the things that let a coding agent check its own
work: a test command, CI that runs it, a linter, a type checker, a file that tells the agent how the
project is built.

## What it is, and what it is not

An agent that cannot run the tests cannot know whether its change works. It can only say that it does.
This script looks for the signals that make checking possible and reports which ones are missing, with a
fix for each.

- It is **not** a measure of code quality. A repository can score high and be badly written.
- It is **not** Factory AI's Agent Readiness rubric. It is an independent approximation of the same idea,
  with every criterion and threshold written down below.
- It counts that a signal **exists**. It does not check that your CI is green or that your tests are good.

## It only reads

It lists tracked files with `git ls-files` and reads their contents. It never runs the repository's code,
tests, linters, package managers or build tools, and it writes nothing. One of the tests plants a
`setup.py`, a `conftest.py` and a Makefile that would each leave a file behind if they ran, and checks that
nothing appears.

## Usage

It is one Python file with no dependencies. Copy `agent-readiness` to a directory in your `PATH`.

```
agent-readiness <repo> [<repo>...]            failed criteria, with a fix for each
agent-readiness <repo> [<repo>...] --md       one table row per repository
agent-readiness <repo> [<repo>...] --json     everything, for another program
```

## Real output

Its report on this repository:

```
$ ./agent-readiness .
agent-readiness: L1  overall 27% (8/30)  style=17%  build=0%  testing=17%  docs=80%  devenv=0%  security=40%  tasks=0%
   FAIL lint                 
        fix: py: add [tool.ruff] to pyproject.toml (select E,F,I,B)
   FAIL formatter            
        fix: py: add [tool.ruff.format] (or black) to pyproject.toml
   FAIL typecheck            python without mypy/pyright config
        fix: py: add [tool.mypy] (or pyrightconfig.json) to pyproject.toml and run it in CI
   FAIL typecheck_strict     python type checker not strict
        fix: py: set strict = true (or disallow_untyped_defs) under [tool.mypy]
   FAIL hooks                
        fix: add .pre-commit-config.yaml (ruff/eslint + gitleaks) so agent edits are checked before commit
   FAIL build_entry          
        fix: add a Makefile (or package.json scripts) with build/run targets
   FAIL runtime_pin          
        fix: add .python-version and requires-python in pyproject.toml
   FAIL tests_exist          1 test files (need >= 3)
        fix: add tests: start with smoke/regression tests for the core entry points so agents have a pass/fail signal
   FAIL tests_substantial    1 test / 1 source = 100% (need >= 5 % and >= 5 files)
        fix: grow the test suite toward >= 1 test file per 20 source files, starting with the most-edited modules
   FAIL test_command         
        fix: add [tool.pytest.ini_options] and a `make test` target
   FAIL ci_runs_tests        CI does not run tests
        fix: make the CI workflow run the test command
   FAIL coverage             
        fix: add coverage config (pytest-cov / c8 / vitest coverage) and report it in CI
   FAIL arch_doc             no docs/ or ARCHITECTURE.md
        fix: add docs/ARCHITECTURE.md (module map + data flow) so agents can navigate
   FAIL env_example          
        fix: add .env.example listing every required variable with dummy values
   FAIL container_env        no docker-compose / devcontainer
        fix: add docker-compose.yml or .devcontainer/ so dependencies (DB, redis) start with one command
   FAIL setup_script         
        fix: add `make setup` (or scripts/setup.sh) that installs deps and seeds a dev environment
   FAIL secret_scanning      
        fix: add .gitleaks.toml and a gitleaks pre-commit hook / CI step
   FAIL dep_updates          
        fix: add .github/dependabot.yml (or renovate.json) for the repo's ecosystems
   FAIL sast_ci              
        fix: add CodeQL or semgrep plus pip-audit/npm audit to CI
   FAIL contributing         
        fix: add CONTRIBUTING.md: branch naming, how to run checks, review expectations
   FAIL pr_template          
        fix: add .github/pull_request_template.md with a test-plan checklist
   FAIL issue_template       
        fix: add .github/ISSUE_TEMPLATE/ (bug, task) with reproduction/acceptance fields
```

And on the tools I have published, this one included:

```
$ ./agent-readiness ../agent-readiness ../cc-guard ../ci-fast ../heavy ../proof-profile --md
| repo | level | overall | style | build | testing | docs | devenv | security | tasks | langs | test files |
|---|---|---|---|---|---|---|---|---|---|---|---|
| heavy | L1 | 46% | n/a | n/a | n/a | 80% | n/a | 40% | 0% | - | 0 |
| proof-profile | L1 | 33% | 17% | 0% | 50% | 80% | 0% | 40% | 0% | py | 4 |
| agent-readiness | L1 | 27% | 17% | 0% | 17% | 80% | 0% | 40% | 0% | py | 1 |
| cc-guard | L1 | 27% | 0% | 0% | 33% | 60% | 33% | 20% | 33% | py | 1 |
| ci-fast | L1 | 27% | 17% | 0% | 17% | 80% | 0% | 40% | 0% | py | 1 |
```

These are low scores, and I publish the table as it came out. The first version of this table had them between
13 % and 23 %. For four of the five, adding CI that runs the tests and a guide for agents raised the documentation
score; cc-guard has not had that change.

An earlier version of the script saw no language in `agent-readiness` and `ci-fast`, which are each one script
with no extension, so their tests and CI were not counted and both showed 46 %. It now reads the first line of
a file with no extension: a `python3` shebang makes the file Python. Both are now seen as Python and fell to
27 %, because the Python criteria (a linter, a type checker, a test command...) now apply and they fail them.
That is a lower score and a truer one. `heavy` is a bash script, and the scorer has no shell language, so it
still shows 46 % with its tests and CI not counted: that blind spot is still there.

All five stay at level 1. Level 2 needs 40 % overall and 40 % in the testing pillar. `proof-profile` has the
testing (50 %, with four test files) but not the overall score. `agent-readiness` and `ci-fast` have 17 % in testing
and cc-guard has 33 %: each has one test file, and the script asks for three. In `agent-readiness` and `ci-fast` the CI
runs `python3 <file>`, and the script does not recognise that as a test command or as CI running tests. That is a blind
spot of this tool, shown here on my own repositories: it knows a pytest-style layout better than a plain
`python3 test_x.py`.

## How it scores

- 31 yes-or-no criteria in 7 pillars. Each criterion counts the same.
- A criterion that does not apply leaves the count. A repository with no Python has no mypy check to fail.
- Pillar score = passed / applicable, inside the pillar. Overall = passed / applicable, over everything.
- Level 1 to 5. A level needs the overall score **and** the testing pillar to reach its gate:
  40 % for level 2, 60 % for level 3, 75 % for level 4, 90 % for level 5. Good documentation cannot buy a
  level that the tests have not earned.
- A tracked `name.env` (`prod.env`, `common.env`) is reported by its name. It is not read, because no reading of it is sure
  to find every secret, and the report says so. A file with only harmless values can be called `name.defaults.env`: names with
  example, sample, template, dist or default are not reported, and neither are files in test, example and docs folders.
- The plain report lists every failed criterion. `--json` also ranks the three fixes that help an agent most.

| Pillar | Criterion | What it looks for |
|---|---|---|
| style | `lint` | linter configured for one of the repository's languages |
| style | `formatter` | formatter configured for one of the repository's languages |
| style | `typecheck` | type checker configured |
| style | `typecheck_strict` | type checker strict |
| style | `hooks` | pre-commit/lefthook/husky |
| style | `ci_style` | CI runs lint/type checks |
| build | `lockfile` | lockfile tracked |
| build | `build_entry` | declared build/run entry |
| build | `runtime_pin` | runtime version pinned |
| testing | `tests_exist` | test files exist (>= 3) |
| testing | `tests_substantial` | tests >= 5 % of source files |
| testing | `test_command` | declared test command |
| testing | `ci_exists` | CI config tracked |
| testing | `ci_runs_tests` | CI runs tests |
| testing | `coverage` | coverage configured |
| docs | `readme_exists` | README (>= 200 B) |
| docs | `readme_setup` | README has setup/run |
| docs | `agent_doc` | AGENTS.md or CLAUDE.md |
| docs | `agent_doc_substance` | agent doc >= 500 B with commands |
| docs | `arch_doc` | architecture/design doc |
| devenv | `env_example` | .env.example present |
| devenv | `container_env` | docker-compose/devcontainer |
| devenv | `setup_script` | setup script/target |
| security | `gitignore_secrets` | a .gitignore pattern matches `.env` itself, and keys or secrets |
| security | `no_tracked_secrets` | no secret-bearing files tracked |
| security | `secret_scanning` | secret scanning configured |
| security | `dep_updates` | dependabot/renovate config |
| security | `sast_ci` | SAST / dependency audit in CI |
| tasks | `contributing` | CONTRIBUTING |
| tasks | `pr_template` | PR template |
| tasks | `issue_template` | issue templates |

The exact rule behind each criterion is a short function in the script. Read it before you trust a score.

## Tests

`python3 test_agent_readiness.py` builds throwaway git repositories and runs the real script on them. The same
lint and tests run on GitHub on every push: see [`.github/workflows/ci.yml`](.github/workflows/ci.yml). This is
its real output:

```
test_a_bare_repository_is_level_1 (__main__.AgentReadiness.test_a_bare_repository_is_level_1) ... ok
test_a_criterion_that_does_not_apply_leaves_the_count (__main__.AgentReadiness.test_a_criterion_that_does_not_apply_leaves_the_count) ... ok
test_a_directory_that_is_not_a_repository_is_refused (__main__.AgentReadiness.test_a_directory_that_is_not_a_repository_is_refused) ... ok
test_a_helper_script_does_not_add_a_language_to_a_repository_that_has_one (__main__.AgentReadiness.test_a_helper_script_does_not_add_a_language_to_a_repository_that_has_one) ... ok
test_a_makefile_test_target_declares_the_test_command (__main__.AgentReadiness.test_a_makefile_test_target_declares_the_test_command) ... ok
test_a_missing_ci_config_hides_its_dependent_failures_from_top_fixes (__main__.AgentReadiness.test_a_missing_ci_config_hides_its_dependent_failures_from_top_fixes) ... ok
test_a_passing_criterion_has_no_fix (__main__.AgentReadiness.test_a_passing_criterion_has_no_fix) ... ok
test_a_placeholder_npm_test_script_does_not_declare_a_test_command (__main__.AgentReadiness.test_a_placeholder_npm_test_script_does_not_declare_a_test_command) ... ok
test_a_prepared_repository_scores_higher_and_passes_testing (__main__.AgentReadiness.test_a_prepared_repository_scores_higher_and_passes_testing) ... ok
test_a_prettier_config_passes_the_formatter_criterion (__main__.AgentReadiness.test_a_prettier_config_passes_the_formatter_criterion) ... ok
test_a_pyproject_formatter_section_passes_the_formatter_criterion (__main__.AgentReadiness.test_a_pyproject_formatter_section_passes_the_formatter_criterion) ... ok
test_a_readme_of_exactly_200_bytes_passes (__main__.AgentReadiness.test_a_readme_of_exactly_200_bytes_passes) ... ok
test_a_repository_without_a_readme_fails_the_readme_criterion (__main__.AgentReadiness.test_a_repository_without_a_readme_fails_the_readme_criterion) ... ok
test_a_setup_cfg_flake8_section_passes_the_lint_criterion (__main__.AgentReadiness.test_a_setup_cfg_flake8_section_passes_the_lint_criterion) ... ok
test_a_shebang_that_names_no_known_language_gives_none (__main__.AgentReadiness.test_a_shebang_that_names_no_known_language_gives_none) ... ok
test_a_single_linter_config_is_reported_as_lint_evidence (__main__.AgentReadiness.test_a_single_linter_config_is_reported_as_lint_evidence) ... ok
test_a_tracked_env_file_fails_the_secret_check (__main__.AgentReadiness.test_a_tracked_env_file_fails_the_secret_check) ... ok
test_a_tsconfig_covers_js_files_beside_ts_without_checkjs (__main__.AgentReadiness.test_a_tsconfig_covers_js_files_beside_ts_without_checkjs)
js next to ts is checked through the tsconfig; no checkJs key is needed then. ... ok
test_a_versioned_dockerfile_declares_a_build_entry (__main__.AgentReadiness.test_a_versioned_dockerfile_declares_a_build_entry) ... ok
test_agent_doc_substance_fails_with_no_agent_doc_when_none_exists (__main__.AgentReadiness.test_agent_doc_substance_fails_with_no_agent_doc_when_none_exists)
Without an agent doc the criterion is a real failure, not an internal error. ... ok
test_agent_doc_substance_needs_both_enough_size_and_commands (__main__.AgentReadiness.test_agent_doc_substance_needs_both_enough_size_and_commands)
A short doc with a command, or a long doc without one, does not pass substance. ... ok
test_an_extensionless_script_with_a_shebang_gives_its_language (__main__.AgentReadiness.test_an_extensionless_script_with_a_shebang_gives_its_language)
A tool that is one script with no extension, like ci-fast, is still Python. ... ok
test_build_is_not_applicable_without_a_language_or_build_file (__main__.AgentReadiness.test_build_is_not_applicable_without_a_language_or_build_file) ... ok
test_every_failed_criterion_comes_with_a_fix (__main__.AgentReadiness.test_every_failed_criterion_comes_with_a_fix) ... ok
test_formatter_is_na_with_evidence_for_a_repo_without_a_language (__main__.AgentReadiness.test_formatter_is_na_with_evidence_for_a_repo_without_a_language) ... ok
test_help_flag_next_to_a_path_prints_usage_and_scores_nothing (__main__.AgentReadiness.test_help_flag_next_to_a_path_prints_usage_and_scores_nothing)
--help takes precedence over a path argument: nothing is scored. ... ok
test_it_never_runs_the_repository (__main__.AgentReadiness.test_it_never_runs_the_repository) ... ok
test_lint_is_na_with_evidence_for_a_repo_without_a_language (__main__.AgentReadiness.test_lint_is_na_with_evidence_for_a_repo_without_a_language) ... ok
test_markdown_separator_has_a_cell_for_every_column (__main__.AgentReadiness.test_markdown_separator_has_a_cell_for_every_column) ... ok
test_markdown_shows_langs_or_a_dash_and_the_test_file_count (__main__.AgentReadiness.test_markdown_shows_langs_or_a_dash_and_the_test_file_count) ... ok
test_markdown_table_has_one_row_per_repository (__main__.AgentReadiness.test_markdown_table_has_one_row_per_repository) ... ok
test_no_arguments_prints_usage_and_exits_two (__main__.AgentReadiness.test_no_arguments_prints_usage_and_exits_two)
A repository is required: with none on the command line, print usage and exit 2. ... ok
test_only_files_without_an_extension_are_read_for_a_shebang (__main__.AgentReadiness.test_only_files_without_an_extension_are_read_for_a_shebang) ... ok
test_pillar_scores_are_percentages_out_of_100 (__main__.AgentReadiness.test_pillar_scores_are_percentages_out_of_100) ... ok
test_plain_js_with_checkjs_passes_typecheck (__main__.AgentReadiness.test_plain_js_with_checkjs_passes_typecheck)
A JS-only repo is checked through jsconfig.json's checkJs. ... ok
test_plain_js_without_checkjs_fails_typecheck_for_that_reason (__main__.AgentReadiness.test_plain_js_without_checkjs_fails_typecheck_for_that_reason) ... ok
test_pyproject_scripts_declare_a_build_entry (__main__.AgentReadiness.test_pyproject_scripts_declare_a_build_entry) ... ok
test_test_command_is_not_applicable_without_a_language (__main__.AgentReadiness.test_test_command_is_not_applicable_without_a_language) ... ok
test_tests_substantial_is_na_when_there_are_no_source_files (__main__.AgentReadiness.test_tests_substantial_is_na_when_there_are_no_source_files) ... ok
test_tests_substantial_is_na_without_a_language (__main__.AgentReadiness.test_tests_substantial_is_na_without_a_language) ... ok
test_tests_substantial_scores_with_a_single_source_file (__main__.AgentReadiness.test_tests_substantial_scores_with_a_single_source_file) ... ok
test_the_level_gate_is_inclusive_at_exactly_the_threshold (__main__.AgentReadiness.test_the_level_gate_is_inclusive_at_exactly_the_threshold)
Overall exactly 40 with testing above the gate is level 2, not level 1. ... ok
test_the_level_needs_the_testing_pillar_too (__main__.AgentReadiness.test_the_level_needs_the_testing_pillar_too)
Good docs and style, but no tests, no test command and no CI: the overall score clears a gate, the level does not. ... ok
test_top_fixes_drop_tests_substantial_when_tests_exist_fails (__main__.AgentReadiness.test_top_fixes_drop_tests_substantial_when_tests_exist_fails) ... ok
test_typecheck_without_a_language_reports_na_not_an_error (__main__.AgentReadiness.test_typecheck_without_a_language_reports_na_not_an_error)
No code language: the criterion is a real n/a with evidence, not an internal error. ... ok
test_a_byte_order_mark_does_not_hide_the_language_of_a_script (__main__.FalseResults.test_a_byte_order_mark_does_not_hide_the_language_of_a_script) ... ok
test_a_circleci_config_that_goes_on_in_a_folder_below (__main__.FalseResults.test_a_circleci_config_that_goes_on_in_a_folder_below) ... ok
test_a_comment_in_ci_runs_nothing (__main__.FalseResults.test_a_comment_in_ci_runs_nothing) ... ok
test_a_folder_that_ignores_all_its_files_says_nothing_about_keys (__main__.FalseResults.test_a_folder_that_ignores_all_its_files_says_nothing_about_keys) ... ok
test_a_gitignore_pattern_that_matches_dot_env_covers_it (__main__.FalseResults.test_a_gitignore_pattern_that_matches_dot_env_covers_it) ... ok
test_a_gitignore_that_leaves_dot_env_tracked_does_not_cover_it (__main__.FalseResults.test_a_gitignore_that_leaves_dot_env_tracked_does_not_cover_it) ... ok
test_a_hash_inside_quotes_does_not_hide_the_command_after_it (__main__.FalseResults.test_a_hash_inside_quotes_does_not_hide_the_command_after_it) ... ok
test_a_name_env_is_reported_by_its_name_and_the_report_says_so (__main__.FalseResults.test_a_name_env_is_reported_by_its_name_and_the_report_says_so) ... ok
test_a_public_certificate_is_not_a_secret_also_when_it_is_deleted_on_disk (__main__.FalseResults.test_a_public_certificate_is_not_a_secret_also_when_it_is_deleted_on_disk) ... ok
test_a_public_key_in_gitignore_covers_no_secret (__main__.FalseResults.test_a_public_key_in_gitignore_covers_no_secret) ... ok
test_a_strict_tsconfig_with_globs_in_it_is_strict (__main__.FalseResults.test_a_strict_tsconfig_with_globs_in_it_is_strict) ... ok
test_a_sure_secret_is_not_pushed_out_of_the_list (__main__.FalseResults.test_a_sure_secret_is_not_pushed_out_of_the_list) ... ok
test_an_env_file_with_a_name_before_the_dot_is_a_tracked_secret (__main__.FalseResults.test_an_env_file_with_a_name_before_the_dot_is_a_tracked_secret) ... ok
test_an_example_env_file_is_not_a_tracked_secret (__main__.FalseResults.test_an_example_env_file_is_not_a_tracked_secret) ... ok
test_an_odd_package_json_elsewhere_does_not_hide_what_is_declared (__main__.FalseResults.test_an_odd_package_json_elsewhere_does_not_hide_what_is_declared) ... ok
test_h_prints_the_usage (__main__.FalseResults.test_h_prints_the_usage) ... ok
test_only_a_yaml_file_is_a_circleci_config (__main__.FalseResults.test_only_a_yaml_file_is_a_circleci_config) ... ok
test_strict_or_checkjs_in_a_comment_does_not_count (__main__.FalseResults.test_strict_or_checkjs_in_a_comment_does_not_count) ... ok
test_the_config_of_another_language_does_not_pass_lint_or_formatter (__main__.FalseResults.test_the_config_of_another_language_does_not_pass_lint_or_formatter) ... ok
test_the_config_of_one_of_the_languages_passes (__main__.FalseResults.test_the_config_of_one_of_the_languages_passes) ... ok
test_the_size_of_an_agent_doc_is_in_bytes (__main__.FalseResults.test_the_size_of_an_agent_doc_is_in_bytes) ... ok
test_what_could_not_be_checked_counts_and_says_so (__main__.FalseResults.test_what_could_not_be_checked_counts_and_says_so) ... ok
test_formatter_fix_omits_python_hint_for_a_javascript_repo (__main__.LangFix.test_formatter_fix_omits_python_hint_for_a_javascript_repo) ... ok
test_formatter_fix_omits_ts_hint_for_a_python_repo (__main__.LangFix.test_formatter_fix_omits_ts_hint_for_a_python_repo) ... ok
test_lint_fix_omits_go_hint_for_a_python_and_rust_repo (__main__.LangFix.test_lint_fix_omits_go_hint_for_a_python_and_rust_repo) ... ok

----------------------------------------------------------------------
Ran 70 tests in 11.377s

OK
```

To see that the tests can fail, I removed the testing-pillar condition from the level rule in a copy of the
script. One test went red. When I added the shebang tests, the one that expects a language failed on the
script as it was, in all six cases; the ones that expect none passed before and after.

The first version of two tests failed, and the fault was in the tests: I had assumed a README of any length
counts, and that a repository without test files has a testing score of zero. The script asks for 200 bytes
of README, and the testing pillar also counts the test command, CI and coverage.

## Limits

- **The thresholds are choices.** Three test files, 5 % of source files, 200 bytes of README, the level
  gates: I picked them. They are in the script, and you can change them.
- **It reads names and text, not behaviour.** A linter config that nobody runs still passes. Comments in CI
  files are not counted, but a step name that mentions a tool still is.
- **Languages.** It knows Python, TypeScript, JavaScript, Go and Rust. A language counts only with three or
  more files of that kind, or a manifest near the root. A file with no extension counts as code when its first
  line is a shebang for `python`, `python3`, `pythonX.Y` or `node`, directly or through `/usr/bin/env` (with or
  without `-S` and arguments). If that leaves the repository with no language, such a script at the root or
  one directory down (not in `docs/`, `scripts/`, `tools/`, `examples/` or a test directory) gives its
  language, so a tool that is one script is Python. Where a repository already has a language, an
  extensionless script is one more code file and nothing else. Files with an extension are not read for a shebang. A shell script (`#!/bin/bash`) has no
  language here, because the scorer has no shell language: a repository of shell scripts is still seen as
  having none, and its language-specific criteria drop out. One asymmetry: a lone `main.py` with nothing else
  is still not a language, but a lone script with a shebang is.
- **Headings.** The README check looks for setup or usage headings in English and Spanish.
- **Files are read up to 200 000 characters.**
- Tested in two places: my machine (Python 3.12, git 2.43, Ubuntu 24.04) and GitHub's ubuntu-24.04 runner on
  every push.

## Licence

MIT. See [LICENSE](LICENSE).

Fernando Gutiérrez Pardo
