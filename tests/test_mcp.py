"""The MCP surface: a client's handshake, the tool list, and errors that a model can act on."""
import unittest

from upstate import mcp


class HandshakeTest(unittest.TestCase):
    def test_initialize_announces_tools_and_a_version(self):
        response = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": mcp.PROTOCOL_VERSION, "capabilities": {}}})
        result = response["result"]
        self.assertEqual(response["id"], 1)
        self.assertEqual(result["protocolVersion"], mcp.PROTOCOL_VERSION)
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(result["serverInfo"]["name"], "upstate")

    def test_initialized_notification_gets_no_reply(self):
        self.assertIsNone(mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_every_tool_has_a_name_description_and_object_schema(self):
        tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertEqual({t["name"] for t in tools},
                         {"monthly_picks", "search_stays", "request_booking", "pending_requests"})
        for tool in tools:
            self.assertTrue(tool["description"].strip())
            self.assertEqual(tool["inputSchema"]["type"], "object")
            for required in tool["inputSchema"].get("required", []):
                self.assertIn(required, tool["inputSchema"]["properties"])

    def test_request_booking_is_documented_as_not_a_booking(self):
        tool = next(t for t in mcp.TOOLS if t["name"] == "request_booking")
        self.assertIn("does not book", tool["description"])


class ErrorTest(unittest.TestCase):
    def test_unknown_method_is_a_jsonrpc_error(self):
        response = mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
        self.assertEqual(response["error"]["code"], -32601)

    def test_unknown_tool_is_an_invalid_params_error(self):
        response = mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                               "params": {"name": "book_now", "arguments": {}}})
        self.assertEqual(response["error"]["code"], -32602)

    def test_a_bad_argument_comes_back_as_a_tool_error_not_a_crash(self):
        response = mcp.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                               "params": {"name": "monthly_picks", "arguments": {}}})
        result = response["result"]
        self.assertTrue(result["isError"])
        self.assertIn("user is required", result["content"][0]["text"])


class DispatchTest(unittest.TestCase):
    def test_a_handler_result_is_returned_as_text_content(self):
        original = mcp.HANDLERS["search_stays"]
        mcp.HANDLERS["search_stays"] = lambda args: {"count": 0, "stays": []}
        self.addCleanup(lambda: mcp.HANDLERS.__setitem__("search_stays", original))
        response = mcp.handle({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                               "params": {"name": "search_stays", "arguments": {"max_price": 200}}})
        self.assertFalse(response["result"]["isError"])
        self.assertIn('"count": 0', response["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
