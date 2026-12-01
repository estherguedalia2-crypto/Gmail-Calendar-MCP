import json
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import UUID

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from test_live_demo import DRAFT, EVENT


class StagingResponseTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_client_receives_handoff_as_structured_and_text_content(self):
        server_script = """
import logging
import sys
from pathlib import Path
from gmail_calendar.files import Audit
from gmail_calendar.demo_handoff import StagingService
from gmail_calendar.server import build_server

logging.disable(logging.CRITICAL)
build_server(StagingService(None, None, Audit(Path(sys.argv[1])))).run(transport="stdio")
"""
        with tempfile.TemporaryDirectory() as directory:
            audit_path = Path(directory) / "audit.jsonl"
            server = StdioServerParameters(
                command=sys.executable, args=["-c", server_script, str(audit_path)],
            )
            async with stdio_client(server) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    staged_ids = []
                    for tool, arguments in (("create_draft", DRAFT), ("create_event", EVENT)):
                        with self.subTest(tool=tool):
                            response = await client.call_tool(tool, arguments)
                            self.assertFalse(response.isError)
                            staged = response.structuredContent
                            self.assertIsNotNone(staged)
                            self.assertEqual(staged, json.loads(response.content[0].text))
                            self.assertEqual(staged["status"], "operator_review_required")
                            request_id = staged["request_id"]
                            self.assertEqual(str(UUID(request_id)), request_id)
                            self.assertEqual(json.loads(staged["handoff"]), {
                                "tool": tool, "arguments": arguments, "request_id": request_id,
                            })
                            staged_ids.append(request_id)
            audit = [json.loads(line) for line in audit_path.read_text().splitlines()]
            self.assertEqual([row["request_id"] for row in audit], staged_ids)
