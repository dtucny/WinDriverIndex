# Accessibility

WinDriverIndex has two parts: static JSON at
`https://windriverindex.tucny.com/v1/`, and two dashboard pages built on it
(the landing page and the per-machine page). We want both to be usable by
everyone, and this file is an honest account of where they stand.

## Where things stand

The pages have **not been audited** against WCAG, and they have not been
tested with a screen reader. Treat what follows as a description, not a
conformance claim.

What the pages do today:

- Declare their language, and are laid out to fit a phone-width screen:
  wide tables scroll inside their own container.
- Follow the system light or dark theme, with a labelled toggle to override
  it.
- Present data in real tables with header cells.
- Label the controls that have no visible text: the theme toggle, the
  refresh picker, and the search box and vendor filter on the per-machine
  page.
- Show every figure as text. Colour marks how far behind a vendor is, but
  the number is always printed beside or inside the coloured mark.

## Known limitations

- **JavaScript is required.** Both pages are rendered in the browser from the
  JSON; without scripts they show nothing. The JSON itself is the primary
  interface and needs no browser.
- **Some detail is only in hover tooltips** (`title` attributes): the pairing
  counts behind the cells in the vendor-by-silicon matrix, for example. These
  are not reachable by keyboard or touch.
- **Faded cells have reduced contrast.** Cells built on thin data are drawn
  at 40% opacity to mark them as less reliable, which also lowers their
  contrast against the background.
- **Table header cells carry no `scope`**, and the matrix tables have no
  captions, so their structure may be harder to follow in a screen reader.
- **Keyboard use is untested** on the per-machine page's device picker.

## Supported environments

Current versions of Chrome, Edge, Firefox and Safari. The JSON endpoints work
with any HTTP client and send CORS headers.

## Reporting a barrier

If something on the site is hard or impossible for you to use, please
[open an issue](https://github.com/dtucny/WinDriverIndex/issues/new) and add
the `accessibility` label. Say which page, what you were trying to do, and
the browser and assistive technology you use. If the data you need is behind
the barrier, say so: the same figures are usually available in one of the
JSON files, and we can point you at it while the page is fixed.
