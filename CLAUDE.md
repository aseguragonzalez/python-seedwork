# CLAUDE.md

`seedwork` (python-seedwork): DDD and Hexagonal Architecture building blocks published to PyPI. Every export is a
public contract for the projects that depend on it.

## Environment and checks

Run `make` and `uv` inside the devcontainer (`devcontainer up --workspace-folder .`, then
`devcontainer exec --workspace-folder . make <target>`): it pins the Python and uv versions CI uses, and other machines
may have no usable host toolchain. `git` and `gh` run on the host.

- `make install` once per container: `postCreateCommand` only runs `uv sync`, so the pre-commit and commit-msg hooks
  aren't installed until then.
- `make check` is not all of CI: CI also runs `ruff format --check src tests docs/examples`. `make all` adds the
  pre-commit-stage hooks (ruff format, markdownlint); the Conventional Commit check runs only at `git commit`.
- Tests also run `docs/examples/bank_account/tests`, and pyright covers `docs/examples`: a change to the example is
  checked like code.

## Architecture and standards

The shipped docs are the source of truth: `docs/best-practices.md`, `docs/coding-standards.md`,
`docs/component-reference.md`, `docs/architecture.md`, and `docs/examples/bank_account/` as the reference
implementation. The `claude-plugin/` skill indexes them for consuming projects. A public API change updates
`docs/component-reference.md`, and the example when it adds a building block.

## Releases

python-semantic-release publishes on every push to `main` and commits the version and `CHANGELOG.md` itself; don't
edit them. `main` only squash-merges with the pull request title as the whole commit message, so the title is what
python-semantic-release reads. Pick its type by what reaches the wheel:

- `fix:` / `feat:`: `src/seedwork/` behaviour changed. A breaking change takes `!` in the title (`feat!:`, `fix!:`);
  a `BREAKING CHANGE:` footer never reaches `main`.
- `fix:`: shipped docs changed (the guides in `pyproject.toml`'s wheel `force-include` and
  `docs/examples/bank_account/`), so they get a patch release.
- `docs:`: `README.md`, `CLAUDE.md`, `docs/index.md` and other unshipped docs.
- `chore:` for `Makefile`, `.claude/` and `claude-plugin/` (not shipped); `ci:`, `test:`, `refactor:` don't release
  either. `perf:` releases a patch.

Bump `claude-plugin/.claude-plugin/plugin.json` `version` whenever the skill changes: installed plugins are cached by
version.
