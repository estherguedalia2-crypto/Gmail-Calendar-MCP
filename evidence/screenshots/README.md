# Offline demonstration screenshots

Place the following captures here if available. Use cropped screenshots from the actual demonstration. Keep personal account names, home paths, unrelated windows, and authentication prompts outside the frame. The fictional request ID may be visible so approval and replay can be correlated.

| Filename | What to capture |
| --- | --- |
| `01-mcp-six-tools.png` | Terminal showing discovery of exactly six MCP tools and all six `disconnected` statuses. |
| `02-calendar-approval-preview.png` | The broker window before approval showing `list_events`, the request ID, `days_ahead: 5`, the fictional Google request preview, and the approval controls. |
| `03-approval-and-replay.png` | Terminal showing the first `mock_succeeded` followed by `request_replayed` for the same request ID. Include the printed ID or resubmission command if visible in the same crop. |
| `04-selective-disclosure.png` | The fresh request’s simulation result with the fictional event summary and times alongside the Terminal line showing `mock_succeeded`. |

Use the test summary in the project README as automated evidence. If an existing test-run screenshot is already available, you can add it as `05-offline-test-results.png`. A missing screenshot can be left out. Keep the operator-reported outcome in the README.

Screenshot files are kept local by default. Review any image before including it in an approved submission.

## Required live submission evidence

The reviewed files are `gmail-draft-submission.png` and `calendar-event-submission.png`. Both source captures stay local. The Calendar day view shows the full event title and 10:00 start in GMT+2. The [live results](../../README.md#live-results-and-submission-evidence) record both operator-reported outcomes and the full scheduled interval.
