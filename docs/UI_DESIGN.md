# RelayGate Portal — UI Design

## Design direction

A construction supply-chain control tower with a deep navy navigation rail, restrained teal accents, clear project-level operating metrics, and actionable package records. The information architecture takes cues from Kaya AI’s public product positioning around a connected OFCI control tower and linked procurement workflows; RelayGate retains its own name, copy, colors and interaction design, and does not reuse Kaya branding or assets. Light and dark appearances are both supported.

## Navigation

- **Overview** — project-level assurance metrics, recent package analyses, and issues requiring attention.
- **Packages** — latest analysis per equipment package, reference, equipment type, last analysis, finding count, and gate decision.
- **Evidence Review** — selected analysis, finding status, confidence, rationale, source excerpts, source-span IDs, and extractor provenance.
- **Knowledge Review** — memory cards, scope, category, attribution, lifecycle state, and approve/reject actions.
- **SOP Checkpoints** — SOP checkpoint summaries and each mandatory criterion, explicitly labelled as requiring evidence.

## Visual system

- Navigation: deep navy with teal active states.
- Light appearance: cool neutral background, white cards and deep blue-charcoal text. Dark appearance: deep navy canvas, elevated blue-grey cards and high-contrast text.
- Primary action: teal. Status colors are reserved for meaning: green for ready/covered, amber for review, red for hold/non-compliance.
- Compact typography, generous whitespace, thin borders, restrained shadows, and responsive sidebar navigation.
- Tables are used for dense operational data; details open in contextual evidence panels.

## Interaction principles

- Always show the current workspace and selected analysis context.
- Keep the release decision visible but do not hide the underlying findings.
- Display evidence and source provenance adjacent to the finding it supports.
- Distinguish missing evidence, conflict, unowned scope, and unverified obligations.
- Require explicit user action for knowledge approval/rejection.
- Provide a two-button light/dark appearance control in the top bar. Hover previews the alternate appearance; click selects and persists the preference. Keyboard focus and reduced-motion preferences are supported.
- Keep the portal local-first. Do not imply multi-user collaboration or authentication until those capabilities exist.

## Current limitations

The portal is a read/review interface for existing local workspace data. It does not yet upload/import documents, create packages, send RFIs, manage vendor logins, assign workflow tasks, or provide live delivery tracking. Those are roadmap items, not implemented controls.

## Captured walkthrough screenshots

These images were captured from the current portal against the deterministic demo workspace:

- [Overview — light](screenshots/overview.png)
- [Overview — dark](screenshots/overview-dark.png)
- [Evidence review](screenshots/evidence-review.png)
- [SOP checkpoints](screenshots/sop-checkpoints.png)

The screenshots document the current read/review experience; they are not mockups of planned upload, RFI, scheduling, or collaboration features.
