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
agent-readiness: L1  overall 46% (6/13)  style=n/a  build=n/a  testing=n/a  docs=80%  devenv=n/a  security=40%  tasks=0%
   FAIL arch_doc             no docs/ or ARCHITECTURE.md
        fix: add docs/ARCHITECTURE.md (module map + data flow) so agents can navigate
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
| agent-readiness | L1 | 46% | n/a | n/a | n/a | 80% | n/a | 40% | 0% | - | 1 |
| ci-fast | L1 | 46% | n/a | n/a | n/a | 80% | n/a | 40% | 0% | - | 1 |
| heavy | L1 | 46% | n/a | n/a | n/a | 80% | n/a | 40% | 0% | - | 0 |
| proof-profile | L1 | 27% | 17% | 0% | 17% | 80% | 0% | 40% | 0% | py | 0 |
| cc-guard | L1 | 13% | 0% | 0% | 0% | 40% | 33% | 20% | 0% | py | 1 |
```

These are low scores, and I publish the table as it came out. The first version of this table had them between
13 % and 23 %. For four of the five, adding CI that runs the tests and a guide for agents raised the documentation
score; cc-guard has not had that change. The level stays
at 1 for the single-script tools because the script sees no language in them, so their tests and CI are not
counted (see Limits). That is a blind spot of this tool, shown here on my own repositories.

## How it scores

- 31 yes-or-no criteria in 7 pillars. Each criterion counts the same.
- A criterion that does not apply leaves the count. A repository with no Python has no mypy check to fail.
- Pillar score = passed / applicable, inside the pillar. Overall = passed / applicable, over everything.
- Level 1 to 5. A level needs the overall score **and** the testing pillar to reach its gate:
  40 % for level 2, 60 % for level 3, 75 % for level 4, 90 % for level 5. Good documentation cannot buy a
  level that the tests have not earned.
- The plain report lists every failed criterion. `--json` also ranks the three fixes that help an agent most.

| Pillar | Criterion | What it looks for |
|---|---|---|
| style | `lint` | linter configured |
| style | `formatter` | formatter configured |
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
| security | `gitignore_secrets` | .gitignore covers .env/keys |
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
test_a_prepared_repository_scores_higher_and_passes_testing (__main__.AgentReadiness.test_a_prepared_repository_scores_higher_and_passes_testing) ... ok
test_a_tracked_env_file_fails_the_secret_check (__main__.AgentReadiness.test_a_tracked_env_file_fails_the_secret_check) ... ok
test_every_failed_criterion_comes_with_a_fix (__main__.AgentReadiness.test_every_failed_criterion_comes_with_a_fix) ... ok
test_it_never_runs_the_repository (__main__.AgentReadiness.test_it_never_runs_the_repository) ... ok
test_markdown_table_has_one_row_per_repository (__main__.AgentReadiness.test_markdown_table_has_one_row_per_repository) ... ok
test_the_level_needs_the_testing_pillar_too (__main__.AgentReadiness.test_the_level_needs_the_testing_pillar_too)
Good docs and style, but no tests, no test command and no CI: the overall score clears a gate, the level does not. ... ok

----------------------------------------------------------------------
Ran 9 tests in 1.926s

OK
```

To see that the tests can fail, I removed the testing-pillar condition from the level rule in a copy of the
script. One test went red.

The first version of two tests failed, and the fault was in the tests: I had assumed a README of any length
counts, and that a repository without test files has a testing score of zero. The script asks for 200 bytes
of README, and the testing pillar also counts the test command, CI and coverage.

## Limits

- **The thresholds are choices.** Three test files, 5 % of source files, 200 bytes of README, the level
  gates: I picked them. They are in the script, and you can change them.
- **It reads names and text, not behaviour.** A linter config that nobody runs still passes.
- **Languages.** It knows Python, TypeScript, JavaScript, Go and Rust. A language counts only with three or
  more files of that kind, or a manifest near the root. A tool that is one script without an extension, like
  this one, is seen as having no language, and the language-specific criteria drop out.
- **Headings.** The README check looks for setup or usage headings in English and Spanish.
- **Files are read up to 200 000 characters.**
- Tested in two places: my machine (Python 3.12, git 2.43, Ubuntu 24.04) and GitHub's ubuntu-24.04 runner on
  every push.

## Licence

MIT. See [LICENSE](LICENSE).

Fernando Gutiérrez Pardo
