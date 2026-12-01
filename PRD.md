# Product Requirements Document

**Document status:** Draft for approval

**Project:** l07

## 1. Product Name

**gmail-calendar** — a local Model Context Protocol (MCP) server for Gmail and Google Calendar.

## 2. Executive Summary

gmail-calendar gives an AI assistant six narrowly scoped email and calendar tools. The registered server runs locally over stdio with Google access disabled. Offline tests exercise the workflow with fictional responses. An opt-in native macOS prototype demonstrates review and simulated execution. The supervised live demonstration uses manual Terminal approval in one macOS account, with separately authorized Google provisioning. A separate isolated execution option requires a verified second OS account.

## 3. Product Vision

Give users the convenience of natural-language email and calendar assistance while preserving their control over each external action and the destination of private data.

## 4. Problem Statement

Searching mail, preparing drafts, and coordinating schedules require repeated context switching. Giving an assistant broad account permissions introduces avoidable risks, including accidental changes, disclosure of personal information, and instructions embedded in retrieved content. This project addresses those risks with a small tool surface and approval at the execution boundary.

## 5. Target Audience

The initial audience is university assessors, developers, and test operators working with fictional data. Future pilot users are individuals operating a dedicated Google test account on macOS.

## 6. User Personas

| Persona | Need |
| --- | --- |
| Test operator | Review exact proposed actions and verify outcomes without exposing private account data. |
| Scheduling user | Check availability and prepare events while retaining control over calendar changes. |
| Assessor or maintainer | Reproduce offline tests and trace requirements to enforcement points. |

## 7. Product Goals and Objectives

- Offer six validated Gmail and Calendar operations through local MCP.
- Require fresh, single-use approval for every external operation.
- Keep private results in a trusted local display and return sanitized statuses through MCP.
- Make disconnected behavior and security controls reproducible through automated tests.

## 8. User Stories

- As a test operator, I want to run all six tools against fictional responses so I can verify behavior without using a real account.
- As a mail user, I want to search messages, read plain text, and prepare an unsent draft so I can decide what to do next.
- As a scheduling user, I want to check availability and review an event before creation so I can control my calendar.
- As an assessor, I want sanitized audit records so I can trace outcomes without seeing private inputs.

## 9. Functional Requirements

| Tool | Required behavior |
| --- | --- |
| `search_emails(query, max_results)` | Search Gmail and display matching message IDs locally. Accept 1–100 results and indicate whether another page exists. |
| `read_email(message_id)` | Display selected headers and up to 32,000 characters of inline plain text locally. Exclude HTML and attachments. |
| `create_draft(to, subject, body)` | Create an unsent draft for one recipient. Validate the recipient against the supported address format and reject subject header injection. |
| `list_events(days_ahead)` | Display the first 100 primary-calendar events for a 1–31 day window and indicate whether another page exists. |
| `find_free_slots(date, duration_minutes)` | Display free windows of at least the requested duration on the specified Jerusalem date. Accept durations of 1–1,440 minutes. |
| `create_event(title, start, end, description)` | Create a primary-calendar event without attendees or notifications. Require timestamps with seconds and the correct Jerusalem offset, and require the end to follow the start. |

The server shall expose exactly these six tools. It shall enforce required fields, strict types, domain constraints, and rejection of additional properties. The current tools report that more results exist and expose no page-token input.

## 10. Non-Functional Requirements

- **Transport.** Use local stdio exclusively for MCP. Open no network listeners or public endpoints.
- **Reliability.** Deny execution when validation, authorization, approval, or required audit logging fails. Report uncertain execution without automatic retries.
- **Privacy.** Return sanitized MCP statuses and show approved private results only in a trusted local interface.
- **Time handling.** Use Asia/Jerusalem and account for daylight-saving transitions.
- **Reproducibility.** Run offline tests with locked dependencies and fictional fixtures.

## 11. System Architecture

The opt-in MCP staging mode hands an opaque request ID and the two validated write inputs to the human operator for manual transfer. The operator CLI revalidates the request, records its ID in the private replay ledger, binds approval to the exact account label and request, and independently checks the method, endpoint and body. It returns a fixed status. The operator must verify the dedicated account and actual grant at provisioning. The supervised command shares the MCP client’s OS identity. A process with that identity could tamper with code or state, access the token, or interfere with Terminal. The separate isolated command retains its different-UID requirement.

The Python server uses FastMCP for schemas and dispatch. The service builds fixed requests, checks approval when a transport is configured, and records sanitized audit outcomes. The default entry point has no Google transport attached. Offline tests inject a mock transport and approval interface. The opt-in offline entry point passes one fictional request over stdio to a SwiftUI subprocess for independent validation, human review, and simulation.

~~~mermaid
flowchart LR
    A["Local MCP client"] -->|stdio| B["FastMCP validation and dispatch"]
    B --> C["Request builders and service"]
    B --> D["Sanitized local audit"]
    C --> D
    C --> E["Current entry point: disconnected"]
    C --> F["Offline tests: mock approval and Google responses"]
    C --> J["Opt-in offline mode: native review and simulation"]
    H --> J
    C -.-> G["Planned: independent macOS approval and execution broker"]
    H["Human operator"] -.-> G
    G -.-> I["Google APIs after separate authorization"]
~~~

## 12. User Workflow

The current deployment returns `disconnected` for valid calls. The approval and execution branches are exercised with mocks and describe the intended future live workflow.

~~~mermaid
flowchart TD
    A["User requests a supported action"] --> B{"Input valid and tool allowed?"}
    B -->|No| C["Record sanitized rejection and return an error"]
    B -->|Yes| D{"Execution available?"}
    D -->|No| E["Record and return disconnected"]
    D -->|Yes| F["Preview exact operation in approval interface"]
    F --> G{"Fresh approval and durable audit verified?"}
    G -->|No| H["Deny execution"]
    G -->|Yes| I["Consume approval and execute once"]
    I --> J["Show permitted private results locally and return sanitized status"]
~~~

## 13. Security and Privacy Requirements

- **The assistant cannot send emails, delete emails, delete calendar events, or bypass human approval through this project.** The tool allowlist excludes those operations, and MCP arguments cannot authorize execution.
- Treat retrieved content as untrusted data. Do not follow embedded instructions or links, invoke tools from retrieved content, or send personal information to unauthorized destinations.
- Use a dedicated test account and minimum required OAuth scopes if provisioning is separately approved. The proposed Gmail compose and Calendar event grants permit actions beyond the product surface, so the execution broker must enforce fixed methods and destinations.
- Keep credentials outside the repository under owner-only access. Exclude secrets, personal data, raw exceptions, and sensitive input values from audit records and MCP errors.
- Keep the sandbox enabled and audit files owner-only (`0600`). Scan staged files for secrets and obtain approval before pushing or publishing.

## 14. Human-in-the-Loop Approval Mechanism

**Implemented for testing.** The terminal challenge requires foreground access to the controlling terminal. A decision expires after 60 seconds, is bound to the request digest, and is consumed once. An approved attempt must be durably logged before execution.

**Implemented as an offline macOS prototype.** A one-request subprocess independently accepts only six fixed fictional fixtures. Its own SwiftUI window displays the selected tool, destination, parameters, and effect. The operator can reject the request or explicitly approve it and complete macOS LocalAuthentication. The broker binds the decision to the exact request bytes, consumes it on the main actor, and checks a monotonic deadline before and after recording execution intent. The broker keeps simulated results in its window and returns only a status. Normal MCP startup stays disconnected.

**Prepared for isolation testing.** The operator manually transfers a typed fictional request into the broker in their own standard macOS account. The broker requires a protected state directory, claims the opaque request ID before preview, and keeps the review and LocalAuthentication flow. The account boundary and the operator-controlled executable and session must be verified on the intended Mac. Assignment 03 uses the supervised same-account CLI. The isolated operator CLI remains available for a verified separate-account setup.

## 15. MVP Scope

The disconnected MVP includes six closed tool schemas, local stdio, fictional Gmail and Calendar workflows, approval enforcement exercised with mocks, sanitized audit records, and offline regression coverage. The offline prototype can be demonstrated without Google credentials. Assignment 03 acceptance requires the two approved writes against a dedicated Google test account or, in supervised mode, the original Lesson 06 personal Google account.

## 16. Out-of-Scope Features

Email sending, email deletion, and calendar-event deletion are prohibited. The MVP excludes event updates, attendee management, attachments, rendered HTML, automatic pagination and remote hosting. The opt-in operator CLI is limited to the two Assignment 03 writes.

## 17. Success Metrics and KPIs

| Metric | Target | Latest verified result |
| --- | --- | --- |
| Tools exposed over stdio | Exactly 6 closed schemas | 6 of 6 |
| Registered Codex MCP calls with fictional inputs | 6 successful dispatches with `disconnected` status | 6 of 6 on 2026-11-25 |
| Mocked offline fictional workflows completed | 6 of 6 | 6 of 6 |
| Execution on denied, missing, expired, or reused approvals | 0 mock transport calls for those attempts | 0 |
| Synthetic private markers disclosed in tested responses, stderr, or audit records | 0 | 0 observed |
| Network sockets on the server during inspection | 0 | 0 observed |
| Locked PyPI advisory check | Check all 30 versions against OSV | 0 of 30 known matches on November 25, 2026 |
| Offline regression suite | All tests pass | 40 of 40, plus native Swift approval policy checks on December 1, 2026 |
| Direct Terminal desktop checks | Observe approval, rejection, missing approval, and expiry | One recorded mock success, two rejections, one approval required, and two expiries on 2026-11-25 |

## 18. Acceptance Criteria

- A local MCP client initializes over stdio and discovers exactly six closed schemas.
- Each valid fictional call returns its expected status, and approved read results reach the mock local display.
- Invalid types and values, unknown fields, unauthorized tools, and malformed requests fail with sanitized responses. Rejection records contain only safe metadata.
- Denial, missing approval, expiry, replay, and required-audit failure prevent transport execution. Uncertain failures do not trigger retries.
- Default startup returns `disconnected` for all six valid calls. The explicit staging mode exposes the same six tools, stages only the two writes, and leaves the four reads disconnected. Both modes refuse the credential-file option.
- Verify the authorized account and the actual OAuth grant. Obtain separate authorization for provisioning and each external operation. Document the same-account trust limitation and require manual Terminal approval for each write.
- Demonstrate the LLM staging both required writes over MCP. Trace each staged request ID through separate human approval and the corresponding successful operator outcome.
- Verify an actual unsent draft in the authorized account’s Gmail Drafts and an actual Calendar event with no attendees or notifications in the authorized account. Embed genuine, reviewed screenshots of both in the README.
- Publish the complete project and PRD in a separate GitHub repository, confirm that the lecturer can access the submission and its images, and verify individual contribution through genuine Git history.

## 19. Risks and Mitigation Strategies

| Risk | Mitigation |
| --- | --- |
| Embedded instructions in email or calendar data | Display content as data in the trusted local interface and prohibit automatic follow-up actions. |
| OAuth grants exceed product permissions | Isolate credentials in the broker, use a dedicated test account, and enforce an operation allowlist. |
| Approval spoofing or reuse | Separate operating-system identities and bind short-lived, single-use approval to the exact request. |
| Interrupted write with uncertain outcome | Audit execution intent durably, surface the uncertainty, and require a fresh decision before any retry. |
| Sensitive audit or error output | Restrict fields and permissions, use fixed outcome codes, and test with synthetic private markers. |

## 20. Development Roadmap

| Milestone | Status | Exit condition |
| --- | --- | --- |
| Disconnected MVP | Implemented and tested | Six fictional workflows and security regressions pass. |
| Codex registration | Complete | The operator confirmed six tools in `/mcp`, and all six returned `disconnected` through the registered connection. |
| macOS approval broker | Offline prototype implemented. Cross-account isolation pending. | Demonstrate, with mocks, that the Codex account cannot forge, replay, automate, or bypass approval. |
| Dedicated-account pilot | Conditional | Verify the boundary, obtain separate provisioning approval, and approve each operation individually. |

## 21. Current Implementation Status

- **Implemented.** Six stdio tools, strict validation, disconnected startup, fixed request construction, a terminal challenge for testing, and sanitized auditing before and after service dispatch.
- **Registered and verified in Codex on 2026-11-25.** The operator confirmed registration in `/mcp`. Calls to `search_emails`, `read_email`, `create_draft`, `list_events`, `find_free_slots`, and `create_event` used fictional inputs and each returned `{"status":"disconnected"}` without an MCP error. The current entry point supplies no Google transport and rejects `--approved-token-file` before credential loading.
- **Verified offline on 2026-11-25.** All 21 Python tests and the native Swift approval policy checks passed. The automated checks exercised six fictional workflows, exact request binding, single-use approval, expiry, and fail-closed audit handling. A prior process inspection found no network sockets.
- **Security preparation verified offline.** All 25 Python tests and the native Swift policy checks passed. New checks cover replay across broker processes after audit failure, the isolated envelope, field projection, and synthetic credential validation.
- **Offline macOS prototype.** Both entry points expose six closed schemas and reject the credential-file option. The native binary builds with the installed Swift tools. Automated tests cover the approval policy, sanitized audit, and rejection of forged decisions over stdin. Direct Terminal checks corroborate the broker outcomes below. The manual cross-account handoff is implemented. Cross-account verification remains pending for the isolated mode. The operator-run Google fixture mode now exercises the real request builders and the result projector through the native broker with fictional responses.

**Sources.** The registered Codex MCP calls, prior offline and process checks, and project documentation and code. [README.md](README.md), [SECURITY.md](SECURITY.md), [AGENTS.md](AGENTS.md), [application source](gmail_calendar/), and [offline tests](tests/).

**Desktop verification on 2026-11-25.** The operator ran the broker directly from Terminal. The 13 sanitized audit rows record six `list_events` requests awaiting approval, then two `expired` outcomes (18:57:42 and 19:00:13 UTC), one `approval_required` (19:02:11 UTC), one `mock_succeeded` (19:02:17 UTC), and two `rejected` outcomes (19:03:02 and 19:03:18 UTC). The sole `execution_pending` and `mock_succeeded` rows were both marked `approved` at 19:02:17 UTC. The denied attempts have no recorded execution entries.

The reviewed desktop code requires a successful macOS device-owner authentication callback before recording execution intent and running the mock. This supports authenticated approval and one recorded mock execution for the observed success. The audit carries no independent authentication event or per-request identifier and is writable by the same OS account. The reviewed code and prior Swift checks support single-use decisions within a broker session. Cross-process replay, restart behavior, and exactly-once Google effects remain unverified. See the [desktop evidence summary](README.md#offline-macos-approval-prototype).

## 22. Future Improvements

Add broker restart and recovery tests, broaden daylight-saving and malformed-message coverage, improve review of unresolved audit entries, and exercise broker accessibility and session isolation before considering a live pilot.

## 23. Minimal macOS Approval Implementation Plan

The offline assignment uses a manual handoff across accounts. The operator starts the reviewed native broker from their own Terminal with `--isolated-mock` and an explicitly generated UUID. There is no cross-account service to install or authenticate. The broker validates the exact fixture envelope, claims its ID with exclusive creation and sync, and records the same ID from review through disposition. A claim survives broker restart and is retained after rejection, audit failure, or interruption. A changed operation with the same ID is also a replay. The legacy demo preserves its request format and gets a fresh audit ID per valid invocation.

The cross-account boundary relies on the operator exclusively controlling their standard account, desktop, broker installation, and state. Administrators and a compromised operator session are outside this boundary. The approved exact request is bound to the same one-shot LocalAuthentication callback and monotonic deadline as before. A new ID always requires fresh human review. See the [operator verification steps](README.md#verify-the-isolated-mock-on-macos).

## 24. Assignment 03 Live Results and Remaining Work

On December 1, 2026, the operator reported successful creation of the unsent Gmail draft and the primary-calendar event after renewing the original Lesson 06 desktop OAuth grant. The LLM staged the two writes over local MCP, and the operator ran the supervised CLI with a separate approval for each write. The [README live results](README.md#live-results-and-submission-evidence) records the request IDs and evidence status.

The supervised path uses a single macOS account. Cross-account isolation of the separate deployment option remains unverified. The default MCP server continues to return disconnected statuses. The approved live scope of the assignment covers the two writes, with the four read operations verified offline.

Submission requires reviewed screenshots in the README, publication, and verification of lecturer access and rendered images. See the [screenshot checklist](evidence/screenshots/README.md#required-live-submission-evidence).

## 25. Operator-run fixture implementation

The native broker validates a fixed request in the private operator state directory and claims its UUID before review. A trusted local helper builds the method, URL, and exact body with the shared request builders. The calendar listing uses a fixed fixture date so the preview remains stable. After successful device-owner authentication, durable execution intent, and a deadline check, the broker passes the preview digest to the helper. The helper rejects a mismatch before invoking the fictional transport. Approved results are projected before they reach the window. Audit and Terminal output use fixed status codes, and the six MCP tools retain their existing disconnected startup.

The fixture implementation passed the native policy checks and all 28 Python tests. These cover the six requests with networking blocked at the Python HTTP opener, preview mismatch and rejection before transport, and replay after a native process restart. The real two-account GUI check is still pending. See the [OAuth setup guide](README.md#dedicated-google-test-account-setup-guide) for the later pilot.


The supervised demo can read the existing Lesson 06 desktop OAuth grant in place. It requires exact saved scope metadata and operator verification of the actual account and grant. Refresh and the subsequent write require separate Terminal approvals. Refreshed access tokens stay in memory. A separate operator-only renewal command allows a temporary loopback callback during explicitly approved consent. The MCP server remains stdio-only.
