"""Bridge tests against a fake Remote Control server (no Unreal needed)."""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bridge"))
import bimja_unreal_bridge as bridge  # noqa: E402


class FakeRC(BaseHTTPRequestHandler):
    calls = []

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeRC.calls.append(body)
        code = body["parameters"]["PythonCommand"]
        req = json.loads(eval(code.split("json.loads(", 1)[1].split(")\n", 1)[0]))
        if req["name"] == "boom":
            out = {"ok": False, "error": "it broke"}
        else:
            out = {"ok": True, "result": {"tool": req["name"], "args": req["args"]}}
        resp = {"ReturnValue": True, "LogOutput": [{"Type": "Info", "Output": "noise"},
                                                    {"Type": "Info", "Output": bridge.MARK + json.dumps(out)}]}
        data = json.dumps(resp).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), FakeRC)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        bridge.RC = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_call_roundtrip(self):
        r = bridge.call("archviz_from_datasmith", {"datasmith_path": r"D:\x\it's.udatasmith"})
        self.assertEqual(r["tool"], "archviz_from_datasmith")
        self.assertEqual(r["args"]["datasmith_path"], r"D:\x\it's.udatasmith")
        body = FakeRC.calls[-1]
        self.assertEqual(body["functionName"], "ExecutePythonCommandEx")
        self.assertEqual(body["parameters"]["ExecutionMode"], "ExecuteFile")
        compile(body["parameters"]["PythonCommand"], "<rc>", "exec")

    def test_tool_error(self):
        with self.assertRaises(bridge.BridgeError):
            bridge.call("boom")

    def test_refuses_remote_hosts(self):
        old = bridge.RC
        bridge.RC = "http://10.0.0.5:30010"
        try:
            with self.assertRaises(bridge.BridgeError):
                bridge.call("status")
        finally:
            bridge.RC = old

    def test_editor_down(self):
        old = bridge.RC
        bridge.RC = "http://127.0.0.1:9"
        try:
            with self.assertRaises(bridge.BridgeError):
                bridge.call("status")
        finally:
            bridge.RC = old


if __name__ == "__main__":
    unittest.main()
