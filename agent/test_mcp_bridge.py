"""
Test du pont MCP (agent/mcp_bridge.py) avec un petit serveur MCP de test, sans base de données :
on vérifie qu'une vraie session stdio s'ouvre, appelle un outil, remonte une erreur métier
et signale un serveur qui ne démarre pas.

Lancement depuis la racine du dépôt :
    python -m unittest agent.test_mcp_bridge -v
"""
import tempfile
import textwrap
import unittest
from pathlib import Path

from agent.mcp_bridge import McpSession, McpToolError, McpUnavailable

FAKE_SERVER = textwrap.dedent('''
    from typing import Any
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    mcp = MCPServer("FakeSolarGrid")

    @mcp.tool()
    def forecast_peak_load(feeder_id: int, horizon_hours: int = 24) -> dict[str, Any]:
        return {"feeder_id": feeder_id, "horizon_hours": horizon_hours, "hourly": [], "peak_pct": 98.3}

    @mcp.tool()
    def prove_green_origin(node_code: str, period_start: str, period_end: str,
                           green_kwh: float, quota_kwh: float) -> dict[str, Any]:
        if green_kwh > quota_kwh:
            raise ToolError("green_kwh dépasse quota_kwh")
        return {"commitment_hash": "0x" + "a" * 64, "public_inputs": {"node_code": node_code}}

    if __name__ == "__main__":
        mcp.run()
''')


class McpBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = Path(cls.tmp.name) / "fake_server.py"
        cls.server.write_text(FAKE_SERVER, encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_real_stdio_session_calls_tools(self):
        with McpSession(self.server) as mcp:
            self.assertEqual(set(mcp.tool_names), {"forecast_peak_load", "prove_green_origin"})
            result = mcp.call("forecast_peak_load", {"feeder_id": 1, "horizon_hours": 36})
            self.assertEqual(result["horizon_hours"], 36)
            with self.assertRaises(McpToolError):
                mcp.call("prove_green_origin", {"node_code": "TOZ-001", "period_start": "a", "period_end": "b",
                                                "green_kwh": 500.0, "quota_kwh": 400.0})

    def test_missing_server_is_reported_as_unavailable(self):
        with self.assertRaises(McpUnavailable):
            with McpSession(Path(self.tmp.name) / "absent.py"):
                pass


if __name__ == "__main__":
    unittest.main()
