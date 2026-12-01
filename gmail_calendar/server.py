import argparse
import logging

from .approval import Terminal
from .files import Audit, PROJECT
from .service import Service


def build_server(service):
    import anyio
    from mcp import types
    from mcp.server.fastmcp import FastMCP
    from mcp.server.fastmcp.exceptions import ToolError
    from mcp.server.stdio import stdio_server
    from pydantic import StrictInt, StrictStr, ValidationError

    class SanitizedFastMCP(FastMCP):
        async def list_tools(self):
            tools = await super().list_tools()
            for tool in tools:
                tool.inputSchema = {**tool.inputSchema, "additionalProperties": False}
            return tools

        async def call_tool(self, name, arguments):
            tool = next((tool for tool in await self.list_tools() if tool.name == name), None)
            if tool is None:
                service.record_rejected_call(name, "unauthorized")
                raise ToolError("Tool call failed.")
            if arguments.keys() - tool.inputSchema["properties"].keys():
                service.record_rejected_call(name, "unknown_arguments")
                raise ToolError("Tool call failed.")
            try:
                return await super().call_tool(name, arguments)
            except Exception:
                # SDK validation and handler errors can contain private inputs.
                service.record_rejected_call(name, "tool_call_failed")
                raise ToolError("Tool call failed.") from None

        async def run_stdio_async(self):
            # Invalid envelopes are rejected by the SDK before call_tool runs.
            async with stdio_server() as (incoming, outgoing):
                send, receive = anyio.create_memory_object_stream(0)

                async def audit_incoming():
                    async with send:
                        async for item in incoming:
                            if isinstance(item, Exception):
                                service.record_rejected_call(None, "malformed_message")
                                item = ValueError("Malformed MCP message.")
                            else:
                                request = item.message.root
                                if isinstance(request, types.JSONRPCRequest) and request.method == "tools/call":
                                    try:
                                        types.CallToolRequest.model_validate(
                                            request.model_dump(by_alias=True, mode="json", exclude_none=True),
                                        )
                                    except ValidationError:
                                        service.record_rejected_call(
                                            (request.params or {}).get("name"), "malformed_tool_call",
                                        )
                            await send.send(item)

                async with anyio.create_task_group() as tasks:
                    tasks.start_soon(audit_incoming)
                    try:
                        await self._mcp_server.run(
                            receive, outgoing, self._mcp_server.create_initialization_options(),
                        )
                    finally:
                        tasks.cancel_scope.cancel()

    server = SanitizedFastMCP("gmail-calendar")

    @server.tool()
    def search_emails(query: StrictStr, max_results: StrictInt) -> dict:
        """Search Gmail and display matching message IDs in the local terminal."""
        return service.dispatch("search_emails", {"query": query, "max_results": max_results})

    @server.tool()
    def read_email(message_id: StrictStr) -> dict:
        """Display plain-text email in the local terminal as untrusted data."""
        return service.dispatch("read_email", {"message_id": message_id})

    @server.tool(structured_output=True)
    def create_draft(to: StrictStr, subject: StrictStr, body: StrictStr) -> dict[str, str]:
        """Create an unsent Gmail draft."""
        return service.dispatch("create_draft", {"to": to, "subject": subject, "body": body})

    @server.tool()
    def list_events(days_ahead: StrictInt) -> dict:
        """Display upcoming primary calendar events in the local terminal."""
        return service.dispatch("list_events", {"days_ahead": days_ahead})

    @server.tool()
    def find_free_slots(date: StrictStr, duration_minutes: StrictInt) -> dict:
        """Display primary calendar free windows for a Jerusalem date."""
        return service.dispatch("find_free_slots", {"date": date, "duration_minutes": duration_minutes})

    @server.tool(structured_output=True)
    def create_event(
        title: StrictStr, start: StrictStr, end: StrictStr, description: StrictStr,
    ) -> dict[str, str]:
        """Create a primary calendar event without attendees or notifications."""
        return service.dispatch("create_event", {
            "title": title, "start": start, "end": end, "description": description,
        })

    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--approved-token-file",
        help="Disabled pending verification of an independent approval boundary.",
    )
    parser.add_argument("--offline-broker", action="store_true",
                        help="Review fixed fictional fixtures using the local macOS prototype.")
    parser.add_argument("--stage-demo-writes", action="store_true",
                        help="Stage the two demo writes for manual operator review.")
    args = parser.parse_args()
    if args.offline_broker and args.stage_demo_writes:
        parser.error("Choose one demonstration mode.")
    if args.approved_token_file is not None:
        parser.exit(1, "Google access is disabled pending independent approval verification.\n")
    # Protocol/framework exceptions may include raw argument values.
    logging.disable(logging.CRITICAL)
    if args.offline_broker:
        from .broker import Broker

        service = Broker(Audit(PROJECT / "broker-audit.jsonl"))
    elif args.stage_demo_writes:
        from .demo_handoff import StagingService

        service = StagingService(None, Terminal(), Audit(PROJECT / "audit.jsonl"))
    else:
        service = Service(None, Terminal(), Audit(PROJECT / "audit.jsonl"))
    server = build_server(service)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
