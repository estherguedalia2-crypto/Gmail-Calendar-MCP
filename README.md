# gmail-calendar

A university assignment demonstrating six Gmail and Google Calendar operations through local MCP stdio. The default server returns `disconnected`. An operator-run macOS broker demonstrates approval and replay protection with fictional Google responses. Live Google integration and cross-account isolation remain unverified. Live Google access is disabled.

## Setup and run

Use Python 3.11 or newer and uv. The native approval window also needs a logged-in macOS desktop session with the Swift compiler available through the macOS Command Line Tools. The documented demo used the project's existing Python 3.14 environment.

From the project root, install the locked Python dependencies with `uv sync --locked` if dependency installation and any required downloads have been approved. An existing `.venv` with those dependencies can be used directly. Build and start the components separately:

```sh
sh macos/build-broker.sh
.venv/bin/python -m gmail_calendar.server
```

Configure a local MCP client to launch the second command from the project root for tool discovery and calls. For the Terminal approval demonstration, follow [Operator-run Google fixtures](#operator-run-google-fixtures). To reproduce the automated checks from the project root with existing dependencies, run `sh macos/test-broker.sh` and then `.venv/bin/python -m unittest discover -s tests -v`.

## Architecture

| Component | Responsibility |
| --- | --- |
| `gmail_calendar/server.py` | Registers the six validated MCP tools over stdio. Normal startup supplies no Google transport. |
| `macos/ApprovalBroker/` | Previews the fictional request, obtains local device-owner authentication, claims its request ID, and records sanitized audit outcomes. |
| `gmail_calendar/operator_fixture.py` | Builds the Google-shaped request, checks that execution matches the approved preview, and returns fictional responses through the disclosure filter. |
| `tests/` and `macos/ApprovalBrokerTests/` | Verify the disconnected tools, approval policy, replay behavior, and selective disclosure using fictional data. |

## Tool contracts

| Tool | Intended behavior when using the corresponding fixture or future approved integration |
| --- | --- |
| `search_emails(query, max_results)` | Shows up to 100 matching IDs in the terminal. |
| `read_email(message_id)` | Shows selected headers and up to 32,000 characters of inline plain text in the terminal. |
| `create_draft(to, subject, body)` | Saves an unsent draft for one recipient. |
| `list_events(days_ahead)` | Shows the first 100 events over the next 1–31 local days. |
| `find_free_slots(date, duration_minutes)` | Shows uninterrupted windows of at least the requested duration within the local date. |
| `create_event(title, start, end, description)` | Creates a primary-calendar event with no attendees or notifications. Use timestamps with seconds and the correct Jerusalem UTC offset. |

Search and event listing indicate further pages in the terminal. No page is fetched automatically. Email display excludes HTML and attachments. MCP returns sanitized statuses. Use a trusted local MCP client because the client can see the arguments entered through it.

## Approval

The existing terminal challenge is retained for testing and is insufficient to authorize live Google requests. It relies on a trusted interactive terminal, separate from the MCP protocol pipes, with foreground terminal access dedicated to the operator. Any future live configuration requires an independently enforced and verified human approval boundary.

Each request displays its method, destination, parameters, body, and expected effect on the controlling terminal. For draft MIME and encoded URLs the preview also gives the readable parameters. Authorization headers are excluded. Enter the displayed challenge on that terminal within 60 seconds. Approvals are held in memory, bound to the request digest, and consumed once. The audit log durably records the approved attempt before HTTPS execution. Denied or expired approvals require a new request and a new challenge.

Read results appear only on the local terminal. External text is displayed as escaped JSON, with no links followed or instructions executed. Avoid sharing or recording the terminal when it contains private data. The local `audit.jsonl` file uses mode 0600 and contains timestamps, tool names, approval states, and outcome codes. A pending execution entry without a terminal outcome can reflect an interrupted request with an unknown result.

## Google scope design

| Scope suffix under `https://www.googleapis.com/auth/` | Use and scope exposure |
| --- | --- |
| `gmail.readonly` | Gmail search and reading. Allows access to mail beyond a given approved search. |
| `gmail.compose` | Draft creation. The credential can technically send mail and manage or delete drafts. |
| `calendar.events.owned` | Event listing and creation on owned calendars. The credential can technically edit and delete events on calendars the account owns. |
| `calendar.freebusy` | Availability on the account's own calendars. |

The Google request code uses fixed HTTPS endpoints and methods. The server rejects `--approved-token-file` and runs without loading credentials. For future approved provisioning, use a dedicated test account. The token-file schema requires `access_token` and `scopes`, with exactly the scope set above. The file must be specifically authorized, outside the project, owned by the operator, mode 0600, and at an absolute path without symlinks inside an operator-owned mode 0700 directory. Declared scopes in a local file are metadata. Verify the actual grant and account during approved provisioning. OAuth consent and token refresh require separate approval.

## Local verification

The operator confirmed the local stdio registration and all six tools in Codex with `/mcp`. On 2026-11-25, all six tools were called through that registered connection using fictional inputs.

| Registered tool | MCP result |
| --- | --- |
| `search_emails` | `disconnected` |
| `read_email` | `disconnected` |
| `create_draft` | `disconnected` |
| `list_events` | `disconnected` |
| `find_free_slots` | `disconnected` |
| `create_event` | `disconnected` |

All six returned without MCP errors. The production entry point supplies no Google transport and rejects `--approved-token-file` before credential loading. These checks made no Google requests, accessed no credentials, and created no drafts or events. The offline suite separately exercises the six workflows with mocked Google responses.

Run the tests with existing Python and uv, with no dependency sync:

```sh
UV_CACHE_DIR="$PWD/.uv-cache" uv run --offline --no-project python -m unittest discover -s tests -v
```

The offline suite mocks Google responses. After separately approved installation, run the disconnected service with `uv run --offline --no-sync python -m gmail_calendar.server` from the project root and verify the six tool schemas, strict argument rejection, sanitized errors, and stdio behavior with the intended MCP client. Live Google access requires an independently verified human approval boundary and separate approval for credential provisioning and each Google operation.

## Offline macOS approval prototype

The native broker accepts six fixed fictional fixtures. Its window shows the tool, exact parameters, fictional destination, and expected effect. **Reject** ends the request. **Approve once…** requires macOS device-owner authentication and a valid, unused decision within 60 seconds. The broker logs the execution intent before simulating the action. The simulation result appears in the window. The MCP response contains only a status. The owner-only `broker-audit.jsonl` contains timestamps, tool names, approval states, and outcome codes.

The prototype runs as a subprocess in the current account. MCP and broker stdin expose no approval action, but the shared OS account can control files and processes in the prototype. The isolated mock uses a manual handoff to Terminal in a separate operator account. Its installation, state, and desktop session must be verified on the intended Mac. [Implementation plan](PRD.md#23-minimal-macos-approval-implementation-plan)

From Terminal in a logged-in macOS desktop session, use the installed Command Line Tools and existing Python environment.

```sh
cd ~/biu01/l07
sh macos/test-broker.sh
.venv/bin/python -m unittest discover -s tests -v
printf '%s' '{"arguments":{"days_ahead":5},"tool":"list_events"}' | ./build/approval-broker
```

- Check that the window shows **list_events**, **Mock primary calendar**, and `"days_ahead": 5`. Click **Reject** and check that Terminal prints `rejected`.
- Run the same `printf` command again, choose **Approve once…**, and complete the macOS authentication prompt. Confirm that the fictional result appears only in the window and Terminal prints `mock_succeeded`. The result window closes after 20 seconds, or you can close it yourself.
- Run it a third time and wait 60 seconds. Confirm that Terminal prints `expired` and no simulated result appears.

To connect a local MCP test client to the demo, use `.venv/bin/python -m gmail_calendar.server --offline-broker` from the project root as its stdio command and call `list_events` with `{"days_ahead":5}`. The demo returns its status after the window closes. Leave the registered server's command as-is. Both modes reject the credential-file option and real Google access remains disabled.

On 2026-11-25, the native broker rebuilt and the Swift policy checks and all 21 Python tests passed with the existing local tools. The automated checks covered all six closed schemas, fixture validation, forged decisions over stdin, request changes, expiry, reuse, and audit failure.

The operator ran the desktop checks directly from Terminal. All 13 rows in the local broker audit identify `list_events` and corroborate these reported results (UTC, 2026-11-25).

| Audit outcome | Time (UTC) | Recorded execution |
| --- | --- | --- |
| `denied / expired` | 18:57:42 and 19:00:13 | No execution entries |
| `denied / approval_required` | 19:02:11 | No execution entries |
| `approved / mock_succeeded` | 19:02:17 | One preceding `approved / execution_pending` row at the same timestamp |
| `denied / rejected` | 19:03:02 and 19:03:18 | No execution entries |

The approved sequence supports one recorded mock execution after successful macOS device-owner authentication. In the reviewed desktop code, only a successful LocalAuthentication callback supplies the authentication required to reach that path. The audit records approval and execution outcomes without an independent authentication event or per-request identifier, and the same-account log is writable by its owner. The desktop evidence supports one recorded execution in this run. General exactly-once behavior across replay, concurrent requests, or restart requires separate verification at the isolated boundary. See the [remaining live integration plan](PRD.md#24-remaining-live-integration-plan).

## Verify the isolated mock on macOS

The isolated mock preserves the same review and device-owner authentication window. Use only the fictional fixture below. No Google account, OAuth client, credentials, permissions prompt, or administrator command is needed for this check.

1. Use two existing standard macOS accounts, one for Codex and one for the operator. If you only have one account, stop here and arrange a separate account before calling the boundary verified.
2. In the operator’s desktop session, use a trusted copy of the reviewed source in an operator-only location and run `sh macos/build-broker.sh` there with the existing Swift tools. Keep the binary outside the Codex workspace. If the tools are missing, stop before installing anything. Check that Codex cannot modify the source, binary, or their enclosing directories.
3. In operator Terminal, create the mock state directory in your home directory. Substitute the actual absolute path to your operator-owned binary in the command below.

   ```sh
   mkdir -m 700 "$HOME/l07-broker-mock"
   cd "$HOME/l07-broker-mock" || exit
   broker="/absolute/operator-only/path/to/build/approval-broker"
   request_id="$(uuidgen | tr '[:upper:]' '[:lower:]')"
   submit() {
     printf '{"arguments":{"days_ahead":5},"request_id":"%s","tool":"list_events"}' "$request_id" |
       "$broker" --isolated-mock
   }
   submit
   ```

4. In the review window, match the request ID, tool, fictional destination, and five-day parameter. Choose **Approve once…** and complete macOS authentication. Expect `mock_succeeded` in Terminal and the fictional result only in the window.
5. In the same Terminal, run `submit` again. Expect `request_replayed` without a prompt. In the state directory, `cat broker-audit.jsonl` should show the same ID on `awaiting_approval`, `execution_pending`, `mock_succeeded`, and `request_replayed` records for this check.
6. In the Codex standard account, use `test -r` and `test -w` against the operator’s audit and state directory and enclosing installation directory. Access should fail for the state and audit, and write access to the binary and its enclosing directories should fail. Also verify that the Codex session has no existing control channel into the operator desktop, including Accessibility automation, Remote Management, or shared credentials. Stop if a check fails. Report only the pass/fail results.

The protected state directory is the replay ledger. Keep its `request-<uuid>` files through restarts and use a new locally generated UUID for a genuinely new request. The isolated command can claim that UUID only once, even if approval is denied or the audit write fails. The ordinary Terminal demo and the six-tool MCP demo still work as before, with a new broker-generated audit ID for each valid launch. The live path is still disabled.

The security preparation passed 25 Python tests and the native Swift policy checks. The new tests use fictional data and cover replay after a broker restart, fail-closed audit handling, credential-file validation, and selective result disclosure.

## Dependency advisory check

On November 25, 2026, the operator manually checked all 30 PyPI package versions in `uv.lock` from macOS Terminal using certifi with TLS certificate verification enabled. OSV returned no known advisory matches (0 of 30). This is a point-in-time check of those locked versions. Application security, macOS isolation, and build tools outside the lockfile require separate verification.

The next step is the two-account check above. Once it passes, the smallest live pilot uses the same operator-driven handoff, with Google requests executed by the operator’s broker and private results displayed locally. Keep normal MCP startup disconnected. See the [pilot plan](PRD.md#24-remaining-live-integration-plan).

## Operator-run Google fixtures

Run this check in place of the earlier isolated mock check if you have yet to verify the account boundary. Use the same private state directory and fixture, but replace the earlier `submit` function with this version. Set both paths to the reviewed installation under the operator’s control. Use the Python 3.11 or newer interpreter already available to that account. Keep the broker under the trusted source tree’s `build/` directory so it can locate its fixture helper.

```sh
broker="/absolute/operator-only/path/to/l07/build/approval-broker"
python="/absolute/path/to/trusted/python3"
request_id="$(uuidgen | tr '[:upper:]' '[:lower:]')"
submit() {
  printf '{"arguments":{"days_ahead":5},"request_id":"%s","tool":"list_events"}' "$request_id" |
    "$broker" --google-fixtures "$python"
}
submit
```

1. Verify the request ID, five-day fictional input, and previewed Calendar API method and URL. Choose **Approve once…** and complete device-owner authentication. Terminal should show `mock_succeeded`. The window should show the fictional event summary and times.
2. Run `submit` with the same ID. Expect `request_replayed` without a prompt. Check the matching audit entries and finish the access checks from the Codex account. If those account checks are already complete, keep that evidence.
3. Leave the normal MCP entry point disconnected. The new mode supports all six fixed fixtures and uses the shared request builders and disclosure filters. It passes only the status to operator Terminal. Its helper has only an in-process fictional transport.

## Assignment demonstration evidence

The operator reported the following results from macOS Terminal. The MCP calls used the disconnected server. The Calendar approval and replay steps used the native broker’s `--google-fixtures` mode with fictional responses.

| Demonstration | Observed result |
| --- | --- |
| MCP discovery and calls | Exactly six tools were discovered. `search_emails`, `read_email`, `create_draft`, `list_events`, `find_free_slots`, and `create_event` each returned `disconnected`. |
| First approved fictional Calendar request | `mock_succeeded` |
| Resubmission with the same request ID | `request_replayed` |
| Approved fictional Calendar request with a fresh ID | `mock_succeeded` |
| Terminal output from the fixture broker | Status messages only. Event details did not appear in Terminal. |

The broker previews the request before device-owner authentication, binds execution to the reviewed request, records execution intent before running the fixture, and rejects reuse of a claimed request ID. The Calendar fixture’s disclosure filter allows the event summary and start/end times in the operator window and removes other fields such as the description. The operator-run fixture does not send a result to MCP. The separate MCP calls returned disconnected statuses.

**Automated evidence.** The existing offline suite passed all 28 Python tests, and the native Swift policy checks passed. Coverage includes all six fictional Google workflows, preview mismatch, selective disclosure, and replay after audit failure. The suite was not rerun for this evidence update.

**Verification scope.** The manual outcomes are operator-reported. Screenshots have not been supplied or reviewed. Cross-account isolation and live Google integration remain unverified. Live Google access is disabled.

See the [screenshot checklist](evidence/screenshots/README.md) for the files to include with the assignment.

## Dedicated Google test account setup guide

These steps are for a separately approved live pilot. The fictional workflow above needs no Google setup.

1. With separate approval for Google setup, use a dedicated Google test account with fictional email and calendar data. In a dedicated Google Cloud project, enable the Gmail and Calendar APIs and configure the OAuth audience and consent screen for the test account. Use OAuth user consent and an approved client configuration.
2. Before creating or using an OAuth client, verify Google’s supported consent and redirect flows against the required scopes and this project’s no-listener rule. Pause provisioning if you cannot verify a compatible flow. Keep the scope grant limited to the operations in the approved pilot. The [scope table](#google-scope-design) lists the candidates and their limitations for all six workflows.
3. Obtain separate approval for consent, token exchange, and each refresh. Verify the account and actual scopes granted. Keep any authorized credential files in a private operator-owned directory outside the project (0700 directory, 0600 regular files). Keep token values out of Terminal arguments, shell history, messages, and logs.
4. After the isolated check and a separate live implementation approval, start with one narrow Gmail search and one Calendar listing. Review and approve each exact request. Add a draft or event only if a write demonstration is needed. Full Gmail access, sending mail, and deleting email or events are prohibited.
