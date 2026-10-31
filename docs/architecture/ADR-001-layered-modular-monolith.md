# ADR-001 — Layered modular monolith for TimeWise

**Date:** 2026-10-31  
**Status:** Proposed for team/Visual Paradigm review; **not yet approved**.  
**Related work:** TIM-37; TIM-176–179.

## Context

The Architectural Release requires a logical software architecture, detailed design/interaction models, deployment model, and a working integrated PSPI. The Inception source is React/Vite with static data; the project proposal selected FastAPI/PostgreSQL/AWS as working technical candidates. Integration risk and limited capstone time favour a modular monolith rather than four independent services.

**Specific Jira constraint (TIM-37):** classify the system, evaluate reference architectures including **Resource Allocation** and **Information Management**, assess candidate UI/Application Logic/Domain/Infrastructure layering, and create a Visual Paradigm **class diagram named exactly `Software System Architecture`**. Each major subsystem also needs a structural overview class diagram with high-level interfaces and dependencies. The option is explicitly a *working candidate*, not an approved decision.

## Proposed decision

One deployable FastAPI backend containing FA1–FA4 feature modules, one React/Vite frontend, one PostgreSQL persistence service. Logical layers:

| Layer | Responsibilities | Planned location | Not allowed |
| --- | --- | --- | --- |
| UI | Views, forms, display states, API invocation | `frontend/src/` | Direct SQL/database access, authoritative scheduling scores |
| Application Logic | Thin FastAPI controllers, authentication/authorization, validation, orchestration, transaction boundaries | `backend/app/api/` and `backend/app/modules/*/service.py` | Hidden hard-coded academic decisions in routers |
| Domain | Assessment rules, deterministic priority policy, scheduling/recovery constraints, ranking policy | `backend/app/domain/` and pure feature engines | Importing FastAPI, SQLAlchemy, network clients or AWS SDKs |
| Infrastructure | SQLAlchemy repositories, DB sessions, migrations, resource catalogue adapters, future S3/Cognito adapters | `backend/app/infrastructure/` | Owning business priority rules |

**API boundary:** Routes and Pydantic request/response schemas belong to Application Logic. They are separated as code packages, **not a fifth top-level UML layer**. Storage adapters implement interfaces required by application/domain services; actual source dependencies can point inward even where runtime calls go outward.

**FA modules:** FA1 intake/confirmation, FA2 scheduling/prioritization/recovery, FA3 workload/analytics, FA4 learning resources/personalization. The four FA modules are **logical subsystems** sharing an API and database process; do not deploy a microservice per area at the PoC stage.

**System classification:** Academic information management + decision support; reference architecture evaluation should explain data-management properties (validated records, ownership, persistence) and resource allocation properties (assigning limited study time among tasks). This is a recommendation for TIM-37 review, not a professor-approved taxonomy.

## Architectural constraints / cross-cutting decisions

- Only **student-confirmed** assessments are eligible for FA2; manual entry remains first-class and extraction is optional.
- FA2 deterministic scores must be explainable and testable independently of HTTP/database dependencies.
- Study blocks must respect availability, commitments and academic due dates; report capacity shortfalls instead of silently inventing time.
- User scoping must derive from validated identity (never trust client-supplied user IDs). Dev-auth is never represented as Cognito authentication.
- FA4 lexical retrieval is a valid initial service but does **not** satisfy the longer-term ML/semantic requirement; future embedding evaluation remains planned.
- The UI stays monochrome, paper-like and accessible; backend work should not cause visual redesign.

## Alternatives considered

| Option | Benefit | Disadvantage | Decision |
| --- | --- | --- | --- |
| Layered modular monolith | Easy incremental integration; clear boundaries; manageable local testing | Needs discipline to prevent cross-FA coupling | **Proposed** |
| Four microservices | Independent deployment | Network, auth, operations and deployment overhead | Defer |
| SPA-only/local state | Very fast demo | Fails persistence, integration and authorization goals | Reject for Architectural Release |
| Full cloud-native AWS first | Cloud deployment evidence | Risks core vertical-slice delivery and costs | Model separately; stage later |

## Visual Paradigm requirements to reconcile

1. In the team's **existing shared VPository Design Model**, create or update the **`Software System Architecture` class diagram** exactly as specified in TIM-37.
2. Show the four logical layers, their high-level classes/subsystems and their allowed dependencies (do not submit the `.puml` reference as a replacement for VP).
3. Give FA1–FA4 separate subsystem structural overview **class** diagrams with exposed interfaces and internal responsibilities.
4. Link to accepted domain concepts and use cases; interactions should have matching sequence diagrams, and deployment should remain a separate UML Deployment Model.
5. Require team review and VPository commit before changing status from Proposed to Accepted; reflect real implementation changes in Jira and Capstone Report.

## Verification criteria

- M0: UI imported with unchanged source/assets; documentation identifies correct logical layer responsibilities.
- M1–M5: code review verifies controllers are thin, domain rules pure, data persisted and user scoped, FA APIs connected.
- M6: demonstrate real end-to-end scenario and diagram-to-code consistency.
