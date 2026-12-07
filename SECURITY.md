# Security policy

## Reporting a vulnerability

Please report security problems privately, through
[Report a vulnerability](https://github.com/dtucny/WinDriverIndex/security/advisories/new)
on this repository's Security tab. Don't open a public issue for them.

Say what is affected, how to reproduce it, and what an attacker gains. This
is a small project maintained in spare time: expect an acknowledgement within
about a week, and a fix or a decision on a timescale that depends on
severity.

## What is in scope

- **The published index** at `https://windriverindex.tucny.com`: anything
  that lets someone alter what it serves, or makes it serve content that
  harms a consumer of the JSON.
- **The pipeline in this repository**: for example, a crafted vendor listing
  or driver package that makes `crawl`, `fetch` or `extract` write outside
  its data directory or run code. The pipeline unpacks archives from vendor
  sites, so archive handling is the part most worth a look.
- **The dashboard pages**, `index.html` and `board.html`: for example,
  vendor-supplied text reaching the page unescaped.
- **Integrity of the data**: a way to make the index name the wrong file or
  hash as a vendor's driver.

## What is not

- Vulnerabilities in the drivers themselves, or in a vendor's website. Those
  belong with the vendor. The index lists driver packages and links to them;
  it never hosts or redistributes them.
- A driver version in the index that is wrong or out of date. That is a data
  problem: open an ordinary issue.

## Supported versions

Only the current `main` branch and the live index are supported. Fixes are
not backported to earlier tagged releases.
