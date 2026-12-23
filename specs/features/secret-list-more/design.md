# Design: More token files on the secret list (SECRET-LIST-MORE)

## Host plan

None.

## Approach

`DENYLIST` in `plugin/cli/src/specone/secrets.py` gets the seven patterns at
its end, in the AC's order. Six are name patterns; `postgresql/pgpass.conf`
is a path pattern, so SECRET-LIST's path rules (last two parts, any case,
`/` or `\`) apply with no new code. The review Action's mirror
(`review/src/specone_review/secrets.py`) gets the same seven, since the
Action never imports the CLI and a test keeps the two lists equal. The
skills' secret-files block, the agent lines that list the patterns and the
`docs/install.md` list name the new patterns; `make skills` regenerates the
portable copies. Hook samples, deny rules and diff filters read `DENYLIST`,
so they follow without change. SECRET-LIST's tests that pinned the list at
27 check its first 27 patterns instead, and `.yarnrc` and
`terraform.tfstate.backup` leave their not-secret samples.

## Tasks

- [ ] 1.1 Write failing tests for the seven patterns, the matcher and the mechanisms on the longer list (covers: SECRET-LIST-MORE-AC01; reuse: ListAC01Test (plugin/cli/tests/test_secret_list.py:108))
- [ ] 2.1 The seven patterns in secrets.py and the Action mirror (covers: SECRET-LIST-MORE-AC01; reuse: DENYLIST (plugin/cli/src/specone/secrets.py:30))
- [ ] 2.2 Skills block, agent lines and the install list (covers: SECRET-LIST-MORE-AC01; new pattern: none, text only)
