import socket
from unittest import mock

import apiclient.discovery
import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Fail loudly if a test tries to open a real connection."""

    def refuse(*args, **kwargs):
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def make_contact():
    """Build a People API contact with a display name and canonical numbers."""

    def _make_contact(name, *numbers):
        return {
            "names": [{"displayName": name}],
            "phoneNumbers": [{"canonicalForm": number} for number in numbers],
        }

    return _make_contact


@pytest.fixture
def fake_people_api(monkeypatch):
    """Replace the Google API client; returns a function that sets the response."""
    build = mock.MagicMock()
    monkeypatch.setattr(apiclient.discovery, "build", build)

    def set_response(response):
        connections = build.return_value.people.return_value.connections.return_value
        connections.list.return_value.execute.return_value = response
        return build

    return set_response
