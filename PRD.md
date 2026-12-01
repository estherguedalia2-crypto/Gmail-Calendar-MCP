# Product Requirements Document · Assignment 03

## Purpose and audience

Provide a small, inspectable MCP integration for a Generative AI course. An assessor should be able to discover six tool contracts and exercise fictional workflows without provisioning Google. A human operator can separately demonstrate the two supervised live writes with narrowly scoped authorization. The design prioritizes knowing exactly what an LLM requested, what the operator approved, and what left the machine.

## Scope and functional behavior

The default server exposes six tools over local stdio with strict inputs and no Google transport. The offline broker offers fixed fictional requests with macOS device-owner approval. Explicit staging mode prepares only `create_draft` and `create_event` for a human operator. Google search, email read, event list, and free/busy are implemented and tested with fictional responses. They are disconnected in both MCP modes that expose the ordinary tool schemas.

The operator CLI can save an unsent Gmail draft and create an event on the primary calendar with no attendees or notifications. Sending or deleting email, deleting or updating events, attendee management, automatic pagination, and remote MCP hosting are outside the candidate’s live capabilities. Gmail message display is limited to selected headers and inline plain text in offline fixtures. Time calculations use Asia/Jerusalem.

## Implemented architecture

~~~mermaid
flowchart LR
    L["LLM in a local MCP client"] -->|stdio| M["FastMCP: six strict tool schemas"]
    M --> V["Validate arguments and build requests"]
    V -->|Default or live-mode read| D["Disconnected status"]
    V -->|Offline broker mode| F["Native macOS review and fictional result"]
    V -->|Staging mode: draft or event| H["UUID and validated JSON handoff"]
    H -->|Structured result| L
    H -->|Manual transfer| O["Operator CLI: revalidate and claim UUID"]
    O --> Q["Human review in controlling Terminal"]
    Q -->|If needed, separate refresh approval| R["OAuth token endpoint"]
    R --> Q
    Q -->|Write approval and durable audit| G["Gmail draft or primary Calendar API"]
    G --> T["Fixed outcome in operator Terminal"]
    G --> U["Drafts or Calendar UI evidence"]
~~~

~~~mermaid
flowchart TD
    A["LLM calls a tool over MCP stdio"] --> B{"Schema and arguments valid?"}
    B -->|No| C["Sanitized error or invalid input"]
    B -->|Yes| D{"Staging mode and permitted write?"}
    D -->|No| E["Disconnected status or offline fixture result"]
    D -->|Yes| F["Audit staging and return handoff to client"]
    F --> G["Human transfers handoff to operator CLI"]
    G --> H{"Revalidation and durable replay claim pass?"}
    H -->|No| I["Fixed failure outcome in Terminal"]
    H -->|Yes| J{"Refresh needed?"}
    J -->|Yes| K{"Separate human refresh approval?"}
    K -->|No| I
    K -->|Yes| L["Refresh at fixed OAuth endpoint"]
    L -->|Failure| I
    L -->|Success| M["Preview exact write in Terminal"]
    J -->|No| M
    M --> N{"Fresh single-use write approval and audit?"}
    N -->|No| I
    N -->|Yes| O["Call permitted Google API once"]
    O --> P["Report success or uncertain outcome to operator"]
~~~

Browser renewal is a separate operator command. It requests consent for the existing client and scopes using PKCE, temporarily accepts a state-bound callback on `127.0.0.1`, closes the listener, then requests separate human approval for token exchange. A verified grant is saved in private storage. The MCP server owns no OAuth callback or credential access.

## Requirements traceability matrix

The original lecturer brief and Lesson 05–07 handouts are not available in the repository. No course item below is represented as independently verified official wording. “Assignment target” means the deliverable documented for this submission, with repository verification shown separately. Project decisions describe the implementation or local security policy.

| ID | Basis | Requirement or decision | Implementation and verification |
| --- | --- | --- | --- |
| A1 | Assignment target, official wording unavailable | Publish the project and PRD with accessible evidence. | The baseline commit and its 37 files were verified anonymously on GitHub. This candidate is local pending publication approval. [README](README.md) |
| A2 | Assignment target, official wording unavailable | Integrate an LLM client with the six documented Gmail and Calendar MCP tools. | Six closed schemas and real stdio protocol exchanges are covered by [MCP tests](tests/test_mcp_integration.py). The [tool contracts](README.md#tool-contracts) identify which functions reach Google. |
| A3 | Assignment target, official wording unavailable | Demonstrate Gmail draft and Calendar event creation. | Local staging audit IDs, operator-reported successes, and public application screenshots are documented in [live results](README.md#live-results-and-submission-evidence). |
| A4 | Coursework continuity, handouts unavailable | Reuse the Lesson 06 desktop OAuth grant and use Lesson 07 MCP integration. | The [supervised CLI](gmail_calendar/supervised_demo.py) reads the saved grant in place. The [renewal command](gmail_calendar/renew_oauth.py) supports consent and exchange. Lesson 05 compliance and any official Python file length rule remain unverified. |
| D1 | Project decision | Default MCP disconnected, writes opt-in, reads offline. | [Server modes](gmail_calendar/server.py), [staging tests](tests/test_staging_response.py), and [offline MCP tests](tests/test_mcp_integration.py). |
| D2 | Project decision | Separate human approval, durable intent and replay protection. | [Approval](gmail_calendar/approval.py), [operator CLI](gmail_calendar/live_demo.py), and [operator tests](tests/test_live_demo.py). |
| D3 | Project decision | Keep two live scopes, verified TLS, and fixed endpoints. | [Handoff allowlist and scope set](gmail_calendar/demo_handoff.py), [HTTPS transport](gmail_calendar/google.py), [refresh tests](tests/test_desktop_oauth.py), and [callback tests](tests/test_oauth_callback.py). |
| D4 | Project decision | Bound input sizes consistently and preserve legitimate ASCII and Unicode. | [Request validation](gmail_calendar/requests.py), [handoff bound](gmail_calendar/demo_handoff.py), and [boundary tests](tests/test_handoff_limits.py). |
| D5 | Project decision | Keep the credential-free, device-owner approval prototype. | [Native broker](macos/ApprovalBroker/), [policy tests](macos/ApprovalBrokerTests/), and [fixture integration](tests/test_operator_fixture.py). |

## Human approval, privacy, and risk

| Risk or constraint | Control and residual limitation |
| --- | --- |
| A model or untrusted external message requests execution | MCP input can stage data only. Approval comes from the operator’s controlling Terminal and applies to a digest of the reviewed request. External content is treated as data. |
| Replayed or uncertain operation | A durable UUID claim survives rejection and interruption. An uncertain outcome requires operator reconciliation and a new approval for any retry. The ledger cannot guarantee exactly-once effects on Google. |
| OAuth scope or identity | The two-write allowlist is narrower than the Google grant. The operator verifies the selected account and actual grant. A saved account label is not independent identity proof. |
| Same-user process interference | The supervised demo uses one macOS identity. File modes and local approval do not isolate same-UID processes. Verification of the separate-account deployment remains open. |
| Secrets in logs or repository | Audit records contain timestamps, opaque IDs, tools, and fixed statuses. Credentials, source screenshots, raw audit logs, and replay state are excluded. Approved submission copies contain only demonstration content. |
| Installation or external dependency drift | The Python dependency lock supports repeatable installation. The optional Swift build requires macOS. Live execution requires independent provisioning, Google connectivity, and a controlling Terminal. |

## Acceptance and open questions

Verify six discovered tool schemas, disconnected default behavior, fictional reads, two structured write handoffs, rejection of invalid input and replays, and expected approval failures before transport. Publish the reviewed evidence with the README and source when approved. The existing screenshots show the unsent draft and the Calendar title and start time. They do not independently show the Terminal approval or the Calendar end time.

The course owner must resolve whether all six tools need live Google execution, whether any specific Lesson 05–07 deliverables are missing, and whether file length carries a grading rule. A requirement for four live reads would require a new separately approved scope and design decision. See [SECURITY.md](SECURITY.md) for the operational policy.
