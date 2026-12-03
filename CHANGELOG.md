# Changelog

## 2026-11-23 — Portal appearance and Kaya-aligned design refinement

- Refined the portal into a construction supply-chain control-tower layout with a navy navigation rail, teal interaction accents, and clearer project-level metrics, informed by Kaya AI’s public OFCI/control-tower positioning.
- Added light and dark appearances with a top-bar selector. Hover previews the selected theme; click persists the preference. Added keyboard/focus and reduced-motion support.
- Added light/dark overview screenshots and updated the README and UI design guide.
- Smoke-tested theme selection, hover preview, restoration, and click persistence in Chromium.

## 2026-11-23 — Documentation, walkthrough and CI refresh

- Rechecked the updated source archive and reran the available test suite.
- Reworked the README into a product-first guide with navigation, architecture, decision model, setup, CLI reference and security notes.
- Added end-to-end package review, finding investigation, SOP review and knowledge governance walkthroughs.
- Captured portal screenshots from the deterministic demo workspace for Overview, Evidence Review and SOP Checkpoints.
- Added a GitHub Actions CI workflow for Python 3.11 and 3.12, including the optional MCP dependency, pytest and Ruff.
- Kept roadmap-only capabilities explicitly labelled as not yet implemented.

### Validation environment

The local environment had no network access to the Python package index. Installing `.[dev,mcp]` therefore failed while resolving the build dependency `hatchling`; `mcp` and `ruff` were unavailable. With the source directory on `PYTHONPATH`, 56 tests passed and 3 MCP contract tests failed because the optional `mcp` package could not be installed. Python bytecode compilation completed successfully. CI is configured to install the full extras in a network-enabled runner and execute the complete test and lint checks.
