# Contributing to WinDriverIndex

Thanks for helping. The index is only as good as its matches, so the most
useful contribution is usually a report that something in the published data
is wrong.

Everyone taking part is expected to follow the
[Code of Conduct](CODE_OF_CONDUCT.md). Security problems go through the
[security policy](SECURITY.md), not a public issue.

## Reporting a problem with the data

Open an issue with the "Data problem" form. A report is quick to act on when
it has:

- the machine or board, and the hardware ID involved (for example
  `PCI\VEN_10EC&DEV_8125`);
- what the index says: the URL of the `by-hwid`, `by-family` or `by-board`
  file, or the row in `infs.json`;
- what you expected, and where that comes from: the vendor's download page,
  or the INF name and `DriverVer` of the driver you have installed.

Missing hardware IDs, a driver filed under the wrong family, a stale "newest"
version and a wrong download link are all in scope. Scope is Windows 11 x64;
the README's [Principles](README.md#principles) list the platforms covered.

## Working on the code

You need [uv](https://docs.astral.sh/uv/); it provisions Python 3.14.

```sh
uv sync
uv run pytest -q tests
```

The tests run on fixtures and need no network, no crawl and no external
tools. To run the pipeline itself you also need 7-Zip, rclone and a Camoufox
browser, or the Docker image that bundles them
([ops/docker/README.md](ops/docker/README.md)). A full crawl takes hours and
visits every vendor, so please don't run one just to try a change: crawl one
vendor with `--limit`, as in `uv run winidx crawl msi --limit 3`.

`data/` and the generated JSON under `public/` are not tracked. The two
hand-written pages, `public/index.html` and `public/board.html`, are. After
changing the landing page, run `tools/check_index_page.sh` (needs Node),
which executes the page's script against a published `dashboard.json`.

### What a change should come with

- **A test that fails without it.** A fix for a wrong match needs a fixture
  that reproduces the wrong match.
- **A `CHANGELOG.md` entry** under Unreleased, in the
  [Keep a Changelog](https://keepachangelog.com/) sections already there.
- **A note in `doc/findings.md`** when the change exists because of how a
  vendor's site or packages behave. That file is where the next person looks
  before touching a crawler.
- **A `schema_version` bump** when the shape of a published file changes.
  Consumers read these files unattended; removing or renaming a field is a
  major version.

Match the code around you: comment density, naming and idiom.

### Crawling rules

These are not negotiable in a pull request:

- Requests to one host are sequential and at least 1.5 s apart.
- The crawler identifies itself honestly wherever the vendor's edge accepts
  that. Browser impersonation is for hosts that refuse it, and the reason
  goes in `doc/findings.md`.
- The project indexes driver packages. It never redistributes them.

## Pull requests

`main` is protected, so changes arrive as pull requests. Keep each one to a
single topic and say what you ran to check it. A pull request that changes
matching should say which families or machines move, and by how much.

## Licensing

Code contributions are accepted under the [MIT licence](LICENSE). The
published data is [CC BY 4.0](LICENSE-DATA).
