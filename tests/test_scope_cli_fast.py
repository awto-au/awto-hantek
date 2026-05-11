import unittest
from unittest import mock

import scope_cli


class TestScopeCliFast(unittest.TestCase):
    def test_format_json_sorted_compact(self) -> None:
        payload = {"b": 2, "a": 1}
        self.assertEqual(scope_cli.format_json(payload), '{"a":1,"b":2}')

    def test_build_parser_parses_ping(self) -> None:
        parser = scope_cli.build_parser()
        args = parser.parse_args(["ping"])
        self.assertEqual(args.command, "ping")
        self.assertEqual(args.host, "localhost")
        self.assertEqual(args.port, 8765)

    def test_build_parser_parses_stream_options(self) -> None:
        parser = scope_cli.build_parser()
        args = parser.parse_args(["--host", "127.0.0.1", "--port", "9999", "stream", "--rate", "220", "--count", "3"])
        self.assertEqual(args.command, "stream")
        self.assertEqual(args.rate, 220)
        self.assertEqual(args.count, 3)
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 9999)

    def test_main_dispatch_ping(self) -> None:
        with mock.patch("scope_cli.cmd_ping", new_callable=mock.AsyncMock, return_value=0) as cmd_ping:
            with mock.patch("sys.argv", ["scope_cli.py", "ping"]):
                rc = scope_cli.main()
        self.assertEqual(rc, 0)
        self.assertTrue(cmd_ping.called)


if __name__ == "__main__":
    unittest.main()
