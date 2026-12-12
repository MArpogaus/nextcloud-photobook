# Contributing guidelines

## Set up

Install the package in editable mode with its development dependencies,
then install the pre-commit hooks for all three stages:

```
uv sync --extra develop
pre-commit install --install-hooks -t pre-commit -t commit-msg -t pre-push
```

Plain `pre-commit install` wires up only the `pre-commit` stage. The
commit message checks (`commitizen`, `commitizen-branch`) then stay off.

## Test

The tests are in `test/` and use [pytest](https://docs.pytest.org):

```
uv run --no-sync pytest
uv run --no-sync pytest -m "not slow"
```

The tests use synthetic data only (`src/photobook/simulations.py`). The
host script and app tests need a Nextcloud stack with the app enabled and
run with `PHOTOBOOK_DEVSTACK=1`; the docstrings of `test/test_host.py` and
`test/test_app.py` list their variables. CI runs the fast tests on Python
3.12, 3.13 (the image) and 3.14 for each push, and all tests on a
schedule. Its lint job runs `php -l` on the app and checks that
`info.xml` is well-formed.

## Code conventions

[Ruff](https://github.com/astral-sh/ruff) lints and formats the Python
code. Docstrings follow the numpy convention. The pre-commit hooks guard
these rules:

- `ruff-check`, `ruff-format`: lint rules, format, McCabe complexity at
  most 12.
- `complexipy`: cognitive complexity at most 15 in `src/`, `scripts/`
  and `tools/`, at most 10 in `test/`.
- `pylint-size`: no duplicate code of 8 lines or more, no module over
  1250 lines.
- `codespell`: spelling in files and commit messages.
- `shellcheck`: the shell scripts in `host/` and `entrypoint.sh`.
- `actionlint`: the GitHub workflows.
- `uv-lock`: `uv.lock` matches `pyproject.toml`.
- `no-python-comments`, `no-config-comments`: no comments in Python and
  config files. Tool directives and pin tags stay.
- `error-message-style`: error messages start in lowercase and end
  without a period.
- `vale`: Simplified Technical English in the docs and commit messages.
- `no-agent-attribution`: no agent attribution in commit messages.

```
ruff check .
ruff format --check .
pre-commit run --all-files
```

## Branches and commits

- Work happens on `dev`. `main` holds the root commit and the merge
  commits of releases.
- Commit messages follow
  [Conventional Commits](https://www.conventionalcommits.org/). Keep the
  subject under 68 characters and body lines under 80 characters.
- A release is `cz bump` on `dev` (annotated tag `v<version>`), then
  `git merge --no-ff dev` on `main`. Commitizen writes the changelog.
