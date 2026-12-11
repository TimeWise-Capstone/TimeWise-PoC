# ADR-002 — TimeWise digital-paper visual language

## Elaboration status clarification - December 7, 2026

This ADR records the original Digital Paper visual design
direction established during Inception and M0.

The frontend has subsequently evolved from static prototype
screens into an integrated application with authenticated
academic intake, study planning, revision history, recovery,
analytics and resource recommendation workflows.

The original design principles remain useful guidance.
The M0 source-preservation statement below applies to its
historical development checkpoint; it does not imply that
the current frontend source remains unchanged.

Current UI changes must respect shared navigation,
accessibility, explanatory feedback and student control.

The reconciled FA2 wireframes are documented in the
[FA2 wireframe inventory](../inception-reference/wireframes/FA2_WIREFRAMES.md).

Wireframes are design references, not proof that every
illustrated feature is implemented or formally accepted.

This clarification does not record new team approval of the
visual design or replace functional-area owner review.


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
