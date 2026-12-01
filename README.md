# Assignment 03 · Gmail and Google Calendar MCP

A local Model Context Protocol (MCP) server exposes six Gmail and Google Calendar tools to an LLM client. The default server validates requests and returns `disconnected`. An explicit staging mode prepares an unsent Gmail draft or a primary-calendar event for review. A human operator runs a separate Terminal command to approve and execute each write.

## Quick Start

You can discover all six tools and run the offline tests without a Google account or credentials.

1. Install Python 3.11 or later and uv if they are not already available. The optional macOS approval window and native tests also require the Swift compiler from the macOS Command Line Tools.
2. Clone the project and install the locked dependencies.

   ```sh
   git clone https://github.com/estherguedalia2-crypto/Gmail-Calendar-MCP.git
   cd Gmail-Calendar-MCP
   uv sync --locked
   ```

   If all locked dependencies and build requirements are already cached, `uv sync --locked --offline` avoids network access. If the build backend is absent from the cache but the runtime packages are present, run `uv sync --locked --offline --no-install-project` and run the commands from the repository root. For this source-only setup, configure the clone as the MCP server process’s working directory.

3. In a local MCP-capable LLM client, add a **stdio** server. Set the command to the absolute path to this clone’s `.venv/bin/python` and the arguments to `-m gmail_calendar.server`. Use the clone as the working directory if the client exposes that setting. If you prefer to inspect the server’s command-line options first, run `.venv/bin/python -m gmail_calendar.server --help`.
4. Check tool discovery in the client, then call `list_events` with `{"days_ahead": 5}`. Expect `{"status":"disconnected"}`. This confirms that the request reached the default MCP server. Use the tests below to exercise successful fictional results.

### Run the offline tests

From the clone on macOS:

```sh
sh macos/test-broker.sh
.venv/bin/python -m unittest discover -s tests -v
```

The first command builds the native broker and checks its approval policy. Run the Python command by itself for the Python suite, with native integration checks skipped when the broker binary is absent. Tests use fictional data, mock Google responses, and exercise real MCP stdio exchanges. To try the native approval window, build it with `sh macos/build-broker.sh`, add `--offline-broker` to the MCP server arguments, and call the same five-day fixture from a logged-in macOS desktop. Restore the default arguments after the exercise.

### Reproducibility record

The final candidate was tested in a temporary local clone of the published baseline with the uncommitted candidate files applied. A fresh Python 3.14 environment installed the project and its locked runtime dependencies with `uv sync --locked`. All 47 Python tests and the native Swift policy checks passed. The installed `gmail-calendar` entry point also exposed all six closed schemas over stdio from outside the clone and returned the expected disconnected result. No Google operation was used for this verification.

## Tool contracts

| Tool | Behavior | Candidate execution |
| --- | --- | --- |
| `search_emails(query, max_results)` | Find matching message IDs. | Offline fixtures |
| `read_email(message_id)` | Show selected headers and bounded inline plain text. | Offline fixtures |
| `create_draft(to, subject, body)` | Save an unsent draft for one recipient. | Offline and supervised live staging |
| `list_events(days_ahead)` | List primary-calendar events. | Offline fixtures |
| `find_free_slots(date, duration_minutes)` | Find free windows on a Jerusalem date. | Offline fixtures |
| `create_event(title, start, end, description)` | Create a primary-calendar event with no attendees or notifications. | Offline and supervised live staging |

Draft subjects and event titles accept up to 300 characters. Draft bodies and event descriptions accept up to 16,000 characters, including Unicode. Event timestamps need seconds and the correct Jerusalem UTC offset. Live staging returns `operator_review_required`, an opaque UUID, and a JSON handoff. The four reads remain disconnected in staging mode.

## Assignment 03 live demonstration

Use a trusted local client and fictional inputs. The documented live run used an existing Lesson 06 desktop OAuth client and grant. Its scopes are Gmail compose and Calendar owned events. The Google scopes permit more than this project exposes, so the operator command independently checks the method, destination, and exact request body. A dedicated test account is preferred. The original Lesson 06 personal account is a project-policy exception for this supervised demo.

1. Add `--stage-demo-writes` to the arguments of the local MCP server. Ask the LLM to stage the desired `create_draft` or `create_event` request.
2. Save the decoded `handoff` string as a private JSON file outside the repository. Treat it as data. Give each operation its own handoff and use the same private replay state directory for both.
3. From your controlling Terminal, substitute the verified account and absolute handoff path in the following command. Confirm that credential and state paths are operator-owned and have no sharing ACLs. The existing Lesson 06 grant is read in place.

   ```sh
   mkdir -p -m 700 "$HOME/.assignment03-demo-state"
   .venv/bin/python -B -m gmail_calendar.supervised_demo \
     --reuse-lesson06-oauth \
     --test-account 'ORIGINAL_LESSON06_ACCOUNT' \
     --state "$HOME/.assignment03-demo-state" \
     < /absolute/private/path/handoff.json
   ```

4. If refresh is needed, review and approve it separately. Review the account, request ID, destination, parameters, and expected effect of the write, then enter the displayed challenge if you approve. The command prints a fixed outcome. A claimed request ID cannot be reused. If the outcome is uncertain, verify the prior result before staging or approving any retry.

The alternate dedicated-account mode uses `--confirm-dedicated-test-account --token-file /absolute/private/path/token.json` in place of `--reuse-lesson06-oauth`. It accepts a private file with exactly `access_token` and the two `scopes`, and has no refresh flow. Credential directories and regular single-link files must have modes 0700 and 0600 respectively.

### Renew the existing Lesson 06 grant

If an approved refresh returns `oauth_refresh_grant_rejected`, the operator can renew the existing grant with the same desktop OAuth client. Approve the browser operation, select and verify the intended account in the browser, then separately approve code exchange in Terminal. The callback uses only a temporary loopback listener during consent, and the renewed grant is written atomically outside this repository. Obtain fresh approval before any retry.

```sh
.venv/bin/python -B -m gmail_calendar.renew_oauth \
  --account 'ORIGINAL_LESSON06_ACCOUNT' \
  --state "$HOME/.assignment03-demo-state"
```

## Live results and submission evidence

The rows below reproduce sanitized staging facts from the existing local MCP audit. The operator separately reported that both live writes succeeded on December 1, 2026. The screenshots corroborate the visible results. The private operator execution ledger was outside the evidence used for this review, so the table does not present the staging audit as proof of live authorization or execution timestamps.

| Tool | Observed staging time (UTC) | Staged request ID | Operator-reported outcome |
| --- | --- | --- | --- |
| `create_draft` | 2026-12-01 18:59:35 | `8ea93eb5-c7f8-48b1-8ab0-07a092d32cb9` | Unsent **Assignment 03 - Gmail MCP Demo** draft saved for `assignment03@example.invalid`. |
| `create_event` | 2026-12-01 19:01:52 | `7f778b9e-c89f-4492-be7d-98a8b51e8fdb` | **Assignment 03 - MCP Calendar Demo** created for December 10, 2026, 10:00–10:30 Asia/Jerusalem, without attendees or notifications. |

**Gmail draft**

![Gmail showing the unsent Assignment 03 demo draft](evidence/screenshots/gmail-draft-submission.png)

**Calendar event**

![Google Calendar day view showing the Assignment 03 event at 10:00 GMT+2](evidence/screenshots/calendar-event-submission.png)

The Calendar day view shows the full event title and start time. The staged inputs record the complete date and end time. See the [screenshot guide](evidence/screenshots/README.md#required-live-submission-evidence).

## Design and security

- **Manual handoff.** MCP validates intent and issues a data envelope. A separate operator command revalidates it and owns the live transport. The model has no credential or approval channel through MCP.
- **Single-use execution.** The operator claims the request UUID before preview. A short-lived approval binds the exact action and a durable audit record precedes execution. An uncertain result stops with no automatic retry.
- **Two approval models.** The supervised live demo uses a controlling Terminal. The native offline broker adds macOS device-owner authentication, validates fixed fictional inputs, and projects only the permitted result fields in its window.
- **Trust limits.** The supervised path runs under one macOS identity and relies on the operator’s independent account verification. It cannot isolate another process running as that user. The separate-account operator mode exists, but its deployment boundary has not been independently verified.
- **Narrow live capability.** Only draft and primary-calendar event creation can reach Google. Credentials and logs stay out of Git. Requests use certificate and hostname verification, a fixed endpoint, and no automatic redirects or retries.

See the [PRD](PRD.md) for the implemented architecture and the requirements traceability matrix, and [SECURITY.md](SECURITY.md) for the complete policy.
