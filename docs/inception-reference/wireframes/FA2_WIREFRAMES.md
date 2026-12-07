# TimeWise FA2 — Elaboration wireframe references

Owner: Nawaf Raheem.

This shared wireframe directory contains the current FA2 Elaboration UI design references alongside the existing Team, FA3 and FA4 wireframes. The original directory path has been retained to avoid competing wireframe collections.

These static references do not replace Visual Paradigm diagrams or establish implementation/test acceptance. All screens use illustrative data.

Naming: `timewise_fa2_<screen> - Nawaf.html`; retain wireflow stage labels inside the original HTML where present.

The nine Elaboration HTML screens are based on the supplied individual wireframes archive, except Study Plan History, which uses the newer TIM-311 replacement. Three inherited references are carried forward byte-for-byte from the verified source snapshot. The two revised FA2 screens supersede their original Inception versions in the current directory. Historical versions remain available through Git history. Original source paths in the provenance table refer to their historical locations.

Reference baseline: source manifest develop `5964cf550beec659a7e9b617f048e2134f32e5e7`; Visual Paradigm export `TimeWise-Capstone-Rev127(2).vpp` (before the user's reported final History image replacement).

## Inventory

| HTML source | Visual Paradigm diagram | Scope / status |
| --- | --- | --- |
| [timewise_fa2_priority_study_plan - Nawaf.html](timewise_fa2_priority_study_plan%20-%20Nawaf.html) | Priority / Study Plan | Revised Elaboration design target; initial acceptance and manual adjustment remain outstanding. |
| [timewise_fa2_saved_study_plan - Nawaf.html](timewise_fa2_saved_study_plan%20-%20Nawaf.html) | Priority / Study Plan - Saved | Elaboration; illustrative saved recovery result. |
| [timewise_fa2_insufficient_study_capacity - Nawaf.html](timewise_fa2_insufficient_study_capacity%20-%20Nawaf.html) | Priority / Study Plan - Insufficient Capacity | Elaboration; partial allocation; initial acceptance remains a design target. |
| [timewise_fa2_no_feasible_study_window - Nawaf.html](timewise_fa2_no_feasible_study_window%20-%20Nawaf.html) | Priority / Study Plan - No Feasible Window | Revised Elaboration; zero feasible capacity; initial acceptance remains a design target. |
| [timewise_fa2_study_plan_history - Nawaf.html](timewise_fa2_study_plan_history%20-%20Nawaf.html) | Study Plan History | TIM-311 replacement; historical evidence and legacy state; illustrative data. |
| [timewise_fa2_study_session_progress - Nawaf.html](timewise_fa2_study_session_progress%20-%20Nawaf.html) | Study Session Progress | Elaboration; ended session reporting; TIM-312 server-side temporal validation is specified in UC47 and design. |
| [timewise_fa2_recovery_preview_ready - Nawaf.html](timewise_fa2_recovery_preview_ready%20-%20Nawaf.html) | Recovery Preview - Ready | Elaboration; explicit acceptance, read-only preview. |
| [timewise_fa2_recovery_preview_partial - Nawaf.html](timewise_fa2_recovery_preview_partial%20-%20Nawaf.html) | Recovery Preview - Partial | Elaboration; outstanding unallocated effort retained. |
| [timewise_fa2_recovery_preview_review_required - Nawaf.html](timewise_fa2_recovery_preview_review_required%20-%20Nawaf.html) | Recovery Preview Review Required | Elaboration; review required, acceptance unavailable. |
| [timewise_fa2_why_this_explanation - Nawaf.html](timewise_fa2_why_this_explanation%20-%20Nawaf.html) | Why This? Explanation | Inherited Inception design reference; not an exact rendering of current scoring UI. |
| [timewise_fa2_adjust_study_block - Nawaf.html](timewise_fa2_adjust_study_block%20-%20Nawaf.html) | Adjust Study Block | Inherited design target; TIM-28 outstanding. |
| [timewise_fa2_adjust_study_block_conflict - Nawaf.html](timewise_fa2_adjust_study_block_conflict%20-%20Nawaf.html) | Adjust Study Block - Conflict | Inherited design target; TIM-28 outstanding. |

The Study Plan History PNG is the rendered reference for the replacement image. TIM-313 is server-side error-response protection, not a new screen. The other wireframe diagrams need no new source assets for these three corrections. Initial plan acceptance (UC40) and manual block adjustment (TIM-28) remain outstanding; see the design-target annotations and inherited references.

## Source provenance

| File | Source | SHA-256 |
| --- | --- | --- |
| `timewise_fa2_priority_study_plan - Nawaf.html` | `Uploaded ZIP: S1_Priority_Study_Plan.html` | `f1a916905bee92131fc384b8a59e76a5a17f4c0ba7cbdff070d1967027ea4503` |
| `timewise_fa2_saved_study_plan - Nawaf.html` | `Uploaded ZIP: S1_Saved_Study_Plan.html` | `49fcf36d78baeb444588692d42d2c773ac44c771450a74d3a27f5e74a5981dda` |
| `timewise_fa2_insufficient_study_capacity - Nawaf.html` | `Uploaded ZIP: S5_Insufficient_Study_Capacity.html` | `e8ba59a34b06d51563f220981d31e11482302f367323a24236137fd8fa1d3cd4` |
| `timewise_fa2_no_feasible_study_window - Nawaf.html` | `Uploaded ZIP: S5_No_Feasible_Study_Window.html` | `cc6adc22699c4753d8388023d56b2ba33a63ac6107ce1493c16f6c38266ed749` |
| `timewise_fa2_study_plan_history - Nawaf.html` | `TIM-311 updated HTML (supersedes S6 archive version)` | `70ec6fffe4e8fefcd956ce6cf6c5b41d11b65d898d31131fceeb4ada3b25036c` |
| `timewise_fa2_study_session_progress - Nawaf.html` | `Uploaded ZIP: S7_Study_Session_Progress.html` | `6bfb53184137eb7ca9d41c7a4e7592bd1115f3a93c80e0cd6388ec5009609688` |
| `timewise_fa2_recovery_preview_ready - Nawaf.html` | `Uploaded ZIP: S8_Recovery_Preview_Ready.html` | `6f273b2f99d81060e87f9eacb0924daf5246ae5b62f14099e294175f6da68819` |
| `timewise_fa2_recovery_preview_partial - Nawaf.html` | `Uploaded ZIP: S8_Recovery_Preview_Partial.html` | `68853667073067f3f564bc7ac697fd6d061bca065a3a7b3397ddc251aef8bea3` |
| `timewise_fa2_recovery_preview_review_required - Nawaf.html` | `Uploaded ZIP: S8_Recovery_Preview_Review_Required.html` | `80243f0df37f90ab98a3cfba94a339128c71821601cf9bcca205e6012ff2e569` |
| `timewise_fa2_why_this_explanation - Nawaf.html` | `docs/inception-reference/wireframes/timewise_fa2_why_this_explanation - Nawaf.html (SHA-256 verified against manifest)` | `46d56d6f94f20cc940c81e970cb75425df5fc89da201588920fc00b2a555c38b` |
| `timewise_fa2_adjust_study_block - Nawaf.html` | `docs/inception-reference/wireframes/timewise_fa2_adjust_study_block-Nawaf.html (SHA-256 verified against manifest)` | `fe344503709955c179ebd74ec24777f436ae9f6830ab67cf77569d32fb24f499` |
| `timewise_fa2_adjust_study_block_conflict - Nawaf.html` | `docs/inception-reference/wireframes/timewise_fa2_adjust_study_block_conflict - Nawaf.html (SHA-256 verified against manifest)` | `0950e97480f2ad67386e4e822add36b53ec2c73ab063de980b46f8984492ce9e` |
| `timewise_fa2_study_plan_history - Nawaf.png` | TIM-311 rendered replacement | `ec2f672f7037bf3b74e4e15b695ce5d086d536fba27cce992d937d4c88377347` |


## Directory consolidation

The original shared wireframe directory is the authoritative location for this collection. Team, FA3 and FA4 assets were preserved byte-for-byte.

Pre-consolidation Git baseline: `772b42ea990cf97880f3c0d6969bbcdf5b9c0394`.
