# Notes for coding agents

A read-only scorecard: can a coding agent check its own work in this repository?

## Layout

- `agent-readiness`: the script; each criterion is one short function
- `test_agent_readiness.py`: tests on throwaway git repositories
- `README.md`: every command block in it is the real output of a real run.
- `.github/workflows/ci.yml`: runs the lint and the tests below on every push.

## Check your work

Run these before you say a change is done. CI runs the same commands.

```
ruff check --select E9,F63,F7,F82 agent-readiness test_agent_readiness.py
python3 test_agent_readiness.py
```

## Rules

- Keep it small: no new dependencies, no new files unless the change needs them.
- A change in behaviour needs a test that fails without it.
- Never write an output into the README by hand. Run the command and paste what it printed. If a number in the
  README changes, run it again.
- Say what you did not test.
- Do not change `LICENSE`.
