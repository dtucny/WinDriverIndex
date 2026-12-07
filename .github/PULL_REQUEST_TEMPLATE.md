## What this changes

<!-- One topic per pull request. Link the issue it addresses, if there is one. -->

## How it was checked

<!-- The commands you ran and what they showed. For a change to matching,
     say which families or machines move, and by how much. -->

## Checklist

- [ ] `uv run pytest -q tests` passes, with a test that fails without this change
- [ ] `CHANGELOG.md` has an entry under Unreleased
- [ ] `doc/findings.md` records any vendor quirk behind the change
- [ ] `schema_version` is bumped if a published file changes shape
- [ ] `tools/check_index_page.sh` passes, if the landing page changed
