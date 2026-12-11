# Patterns from MAKE-RELEASE

## How a release is prepared

- Use: `scripts/release.py` (`plan` checks and builds every new file text in memory, `run` writes them, then runs `scripts/dist.py releases`); `make release VERSION=X.Y.Z`.
- Rule: validate everything before writing the first file, so a refusal changes nothing; never commit, tag or push. New places that name the latest tag go in `DOC_FILES`; history files (CHANGELOG, PROGRESS, ROADMAP, decisions) keep old tags.
- Paths: `scripts/release.py`, `plugin/cli/tests/test_make_release.py`
