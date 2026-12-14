"""Blocking client for the Systemair SAVE IAM local HTTP interface."""

import json
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from ipaddress import ip_address
from time import sleep
from urllib.parse import quote

# IAM addresses start at zero, one below the published SAVE register numbers.
READ_FIELDS = {1160: 1, 1130: 1, 1103: 1, 1163: 1, 1110: 1}
LEVELS = {"low": 2, "normal": 3, "high": 4}
MANUAL = 1
REFRESH = 3
MAX_RESPONSE = 4096


@dataclass(frozen=True, slots=True)
class Status:
    """One snapshot. The low timer word covers the full Refresh duration."""

    mode: int
    level: int
    minutes: int
    fallback: int
    seconds: int

    @property
    def can_set_level(self) -> bool:
        """Only change an already running manual speed."""
        return self.mode == MANUAL and self.level in LEVELS.values()

    @property
    def can_refresh(self) -> bool:
        """Require a manual return path before starting Refresh."""
        return self.can_set_level and self.fallback == MANUAL

    @property
    def can_resume(self) -> bool:
        """Only cancel Refresh when the saved speed and return mode are safe."""
        return (
            self.mode == REFRESH
            and self.level in LEVELS.values()
            and self.fallback == MANUAL
        )


class IAMError(Exception):
    """Base error for local IAM operations."""


class CommunicationError(IAMError):
    """The device did not return a valid response."""


class LockedError(IAMError):
    """The requested operation was rejected before writing."""

    def __init__(self, status: Status | None = None) -> None:
        super().__init__("Action unavailable in the current state")
        self.status = status


class UnconfirmedError(IAMError):
    """A command was attempted but its effect could not be verified."""

    def __init__(self, status: Status | None = None) -> None:
        super().__init__("Could not confirm the requested state")
        self.status = status


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject conflicting register values before making a control decision."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate register")
    return fields


class Client:
    """Access one IAM by IP address. The caller serializes all operations."""

    def __init__(self, host: str) -> None:
        self.host = str(ip_address(host))

    def _request(self, endpoint: str, fields: dict[int, int]) -> bytes:
        # IAM expects a bare JSON object with percent-encoded double quotes.
        query = quote(json.dumps(fields, separators=(",", ":")), safe="{}:,")
        connection = HTTPConnection(self.host, port=80, timeout=4)
        try:
            connection.request("GET", f"/{endpoint}?{query}")
            response = connection.getresponse()
            body = response.read(MAX_RESPONSE + 1)
            if (
                response.status != 200
                or len(body) > MAX_RESPONSE
                or b"MB DISCONNECTED" in body
            ):
                raise CommunicationError("Invalid IAM response")
            return body
        except (OSError, HTTPException) as exc:
            raise CommunicationError("IAM request failed") from exc
        finally:
            connection.close()

    def read(self) -> Status:
        """Fetch all decision inputs in one read-only request."""
        body = self._request("mread", READ_FIELDS)
        try:
            fields = json.loads(body, object_pairs_hook=_unique_fields)
            mode, level, minutes, fallback, seconds = (
                fields[str(address)] for address in READ_FIELDS
            )
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            raise CommunicationError("Malformed IAM data") from exc

        values = (mode, level, minutes, fallback, seconds)
        if not (
            all(type(value) is int for value in values)
            and 0 <= mode <= 12
            and 0 <= level <= 4
            and 1 <= minutes <= 240
            and fallback in (0, 1)
            and 0 <= seconds <= 65535
        ):
            raise CommunicationError("Invalid IAM register values")
        return Status(mode, level, minutes, fallback, seconds)

    def apply(self, action: str) -> Status:
        """Check live interlocks and send at most one fixed command."""
        if action not in (*LEVELS, "refresh", "resume"):
            raise LockedError()

        before = self.read()
        level = LEVELS.get(action)
        if level is not None and before.can_set_level:
            if before.level == level:
                return before
            command = {1130: level}
        elif action == "refresh" and before.can_refresh:
            command = {1161: 4}  # Request codes differ from active mode values.
        elif action == "resume" and before.can_resume:
            command = {1161: 2}
        else:
            raise LockedError(before)

        try:
            self._request("mwrite", command)
        except CommunicationError:
            # A lost acknowledgement can still mean the device applied the write.
            pass

        expected_mode = REFRESH if action == "refresh" else MANUAL
        latest = None
        for delay in (1, 2, 3):
            sleep(delay)
            try:
                latest = self.read()
            except CommunicationError:
                continue
            if latest.mode == expected_mode and (
                level is None or latest.level == level
            ):
                return latest
        raise UnconfirmedError(latest)
