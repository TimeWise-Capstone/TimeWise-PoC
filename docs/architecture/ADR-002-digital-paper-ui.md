# ADR-002 — TimeWise digital-paper visual language

**Status:** Proposed; preserve Inception UI at M0 and review with Rowan/whole team.

## Decision

Continue the existing minimalist grayscale, distraction-reducing student interface in `frontend/src/styles.css`. Use thin borders, strong readable text, generous whitespace, restrained status colours, consistent navigation and accessible form/keyboard states. Design influence: digital-paper notebooks, **without copying proprietary reMarkable artwork or trade dress**.

## Existing evidence (not new implementation)

The uploaded prototype defines `--bg: #f7f7f7`, `--panel: #ffffff`, `--text: #222`, `--soft: #ececec`, a persistent `.sidebar`, and responsive layout rules. M0 source must remain unchanged. UX improvements occur on separately reviewed branches, with visual regression checks.

## Rules for FA1–FA4

- Share one navigation, typography and spacing system.
- Use labelled empty/loading/error states when API integration begins.
- Every urgent or missed-state indicator needs explanatory text, not colour alone.
- No surprising auto-rescheduling; show consequences and require acceptance.
- Prefer simple charts and progressive disclosure of explanations.
