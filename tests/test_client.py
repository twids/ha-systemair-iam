"""Offline tests for the standalone IAM protocol client."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import call, patch

# Exercise the wire protocol without importing Home Assistant or its adapter.
COMPONENT = (
    Path(__file__).resolve().parents[1] / "custom_components" / "systemair_iam_local"
)
with patch.object(sys, "path", [str(COMPONENT), *sys.path]), patch.dict(sys.modules):
    sys.modules.pop("client", None)
    import client

HOST = "192.0.2.1"  # Reserved for documentation.
READ = call(
    "GET", "/mread?{%221160%22:1,%221130%22:1,%221103%22:1,%221163%22:1,%221110%22:1}"
)
START = call("GET", "/mwrite?{%221161%22:4}")
RESUME = call("GET", "/mwrite?{%221161%22:2}")
NORMAL = client.Status(1, 3, 30, 1, 0)


def snapshot(mode=1, level=3, minutes=30, fallback=1, seconds=0):
    """Construct a synthetic IAM response."""
    return json.dumps(
        {1160: mode, 1130: level, 1103: minutes, 1163: fallback, 1110: seconds}
    ).encode()


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.connect = self.enterContext(patch.object(client, "HTTPConnection"))
        self.sleep = self.enterContext(patch.object(client, "sleep"))
        self.http = self.connect.return_value
        self.response = self.http.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = snapshot()
        self.iam = client.Client(HOST)

    def test_address_cannot_include_url_or_port(self):
        for value in (f"http://{HOST}", f"{HOST}:8080", f"{HOST}/mwrite", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                client.Client(value)
        self.connect.assert_not_called()

    def test_status_is_one_read(self):
        self.assertEqual(self.iam.read(), NORMAL)
        self.connect.assert_called_once_with(HOST, port=80, timeout=4)
        self.assertEqual(self.http.request.call_args_list, [READ])
        self.http.close.assert_called_once()

    def test_unchanged_speed_does_not_write(self):
        self.assertEqual(self.iam.apply("normal"), NORMAL)
        self.assertEqual(self.http.request.call_args_list, [READ])
        self.sleep.assert_not_called()

    def test_allowed_speeds(self):
        for action, target in (("low", 2), ("normal", 3), ("high", 4)):
            with self.subTest(action=action):
                self.http.reset_mock()
                self.response.read.side_effect = [
                    snapshot(level=2 if target == 3 else 3),
                    b"OK",
                    snapshot(level=target),
                ]
                self.assertEqual(self.iam.apply(action).level, target)
                self.assertEqual(
                    self.http.request.call_args_list,
                    [READ, call("GET", f"/mwrite?{{%221130%22:{target}}}"), READ],
                )

    def test_refresh_and_resume(self):
        active = snapshot(mode=3, seconds=1799)
        self.response.read.side_effect = [
            snapshot(),
            b"OK",
            active,
            active,
            b"OK",
            snapshot(),
        ]
        result = self.iam.apply("refresh")
        self.assertEqual(result, client.Status(3, 3, 30, 1, 1799))
        self.assertTrue(result.can_resume)
        self.assertFalse(result.can_refresh)
        self.assertFalse(result.can_set_level)
        self.assertEqual(self.iam.apply("resume"), NORMAL)
        self.assertEqual(
            self.http.request.call_args_list, [READ, START, READ, READ, RESUME, READ]
        )

    def test_unknown_actions_cannot_reach_the_network(self):
        for action in ("", "off", "auto", "status", "mwrite", "high?"):
            with self.subTest(action=action), self.assertRaises(client.LockedError):
                self.iam.apply(action)
        self.connect.assert_not_called()

    def test_interlocks_cover_every_mode_level_and_fallback(self):
        for mode in range(13):
            for level in range(5):
                for fallback in (0, 1):
                    with self.subTest(mode=mode, level=level, fallback=fallback):
                        state = client.Status(mode, level, 30, fallback, 0)
                        running = level in (2, 3, 4)
                        self.assertEqual(state.can_set_level, mode == 1 and running)
                        self.assertEqual(
                            state.can_refresh, mode == 1 and running and fallback == 1
                        )
                        self.assertEqual(
                            state.can_resume, mode == 3 and running and fallback == 1
                        )

    def test_live_preconditions_override_earlier_status(self):
        for body, action in (
            (snapshot(mode=0), "low"),
            (snapshot(mode=3), "normal"),
            (snapshot(mode=3), "refresh"),
            (snapshot(mode=7), "high"),
            (snapshot(mode=12), "resume"),
            (snapshot(level=0), "high"),
            (snapshot(level=1), "refresh"),
            (snapshot(fallback=0), "refresh"),
            (snapshot(mode=3, fallback=0), "resume"),
        ):
            with self.subTest(body=body, action=action):
                self.http.reset_mock()
                self.response.read.side_effect = [snapshot(), body]
                self.assertEqual(self.iam.read(), NORMAL)
                with self.assertRaises(client.LockedError) as error:
                    self.iam.apply(action)
                self.assertIsNotNone(error.exception.status)
                self.assertEqual(self.http.request.call_args_list, [READ, READ])

    def test_redirect_is_never_followed(self):
        self.response.status = 302
        with self.assertRaises(client.CommunicationError):
            self.iam.apply("high")
        self.assertEqual(self.http.request.call_args_list, [READ])
        self.http.close.assert_called_once()

    def test_unreliable_inputs_block_control(self):
        for body in (
            b"OK",
            b"MB DISCONNECTED",
            b"null",
            b"{}",
            b"[]",
            b"\xff",
            b" " * 4097,
            b'{"1160":3,' + snapshot()[1:],
            snapshot(mode=True),
            snapshot(mode=13),
            snapshot(level=5),
            snapshot(level=-1),
            snapshot(minutes=241),
            snapshot(minutes=0),
            snapshot(seconds=65536),
            snapshot(level="3"),
            snapshot(minutes=30.0),
            snapshot(fallback=2),
            TimeoutError(),
            client.HTTPException(),
        ):
            with self.subTest(body=body):
                self.http.reset_mock()
                self.response.read.side_effect = [body]
                with self.assertRaises(client.CommunicationError):
                    self.iam.apply("high")
                self.assertEqual(self.http.request.call_args_list, [READ])
                self.http.close.assert_called_once()

    def test_lost_ack_and_failed_first_read_never_resend(self):
        self.response.read.side_effect = [
            snapshot(),
            TimeoutError(),
            b"MB DISCONNECTED",
            snapshot(mode=3),
        ]
        self.assertEqual(self.iam.apply("refresh").mode, 3)
        self.assertEqual(self.http.request.call_args_list, [READ, START, READ, READ])
        self.assertEqual(self.sleep.call_args_list, [call(1), call(2)])

    def test_unconfirmed_keeps_last_valid_readback(self):
        self.response.read.side_effect = [
            snapshot(),
            b"OK",
            snapshot(),
            snapshot(mode=7),
            TimeoutError(),
        ]
        with self.assertRaises(client.UnconfirmedError) as error:
            self.iam.apply("refresh")
        self.assertEqual(error.exception.status, client.Status(7, 3, 30, 1, 0))
        self.assertEqual(
            self.http.request.call_args_list, [READ, START, READ, READ, READ]
        )
        self.assertEqual(self.sleep.call_args_list, [call(1), call(2), call(3)])

    def test_unconfirmed_with_no_valid_readback(self):
        self.response.read.side_effect = [
            snapshot(mode=3),
            b"OK",
            b"{}",
            b"null",
            TimeoutError(),
        ]
        with self.assertRaises(client.UnconfirmedError) as error:
            self.iam.apply("resume")
        self.assertIsNone(error.exception.status)
        self.assertEqual(
            self.http.request.call_args_list, [READ, RESUME, READ, READ, READ]
        )


if __name__ == "__main__":
    unittest.main()
