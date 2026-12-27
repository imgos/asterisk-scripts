from unittest import mock

import pytest

import googlecontacts


@pytest.fixture
def asterisk(monkeypatch):
    """Capture the commands that would be sent to asterisk."""
    run = mock.Mock()
    monkeypatch.setattr(googlecontacts.subprocess, "run", run)
    return run


@pytest.fixture
def credentials(monkeypatch):
    get_credentials = mock.Mock()
    monkeypatch.setattr(googlecontacts, "get_credentials", get_credentials)
    return get_credentials


@pytest.fixture
def run_cli(monkeypatch):
    def _run_cli(*args):
        monkeypatch.setattr("sys.argv", ["googlecontacts.py", *args])
        return googlecontacts.main()

    return _run_cli


@pytest.fixture
def oauth(monkeypatch, tmp_path):
    """Fake the token storage and the interactive OAuth flow."""
    token_file = str(tmp_path / "tokens.json")
    monkeypatch.setattr(googlecontacts, "OAUTH_TOKEN_FILE", token_file)
    fake = mock.Mock()
    monkeypatch.setattr(googlecontacts.oauth2client.file, "Storage", fake.storage)
    monkeypatch.setattr(
        googlecontacts.oauth2client.client, "flow_from_clientsecrets", fake.make_flow
    )
    monkeypatch.setattr(googlecontacts.oauth2client.tools, "run_flow", fake.run_flow)
    return fake


def sent_commands(run):
    return [call.args[0] for call in run.call_args_list]


# main


def test_each_number_is_stored_in_asterisk(
    run_cli, credentials, asterisk, fake_people_api, make_contact
):
    fake_people_api(
        {
            "connections": [
                make_contact("Ada Example", "+12125550100", "+442079460000"),
                make_contact("Zoë", "+12125550101"),
            ]
        }
    )

    run_cli()

    assert sent_commands(asterisk) == [
        ["asterisk", "-rx", 'database put cidname +12125550100 "Ada Example"'],
        ["asterisk", "-rx", 'database put cidname +442079460000 "Ada Example"'],
        ["asterisk", "-rx", 'database put cidname +12125550101 "Zoe"'],
    ]


@pytest.mark.parametrize(
    "contact",
    [
        pytest.param({"names": [{"displayName": "Ada"}]}, id="no-phone-numbers"),
        pytest.param(
            {"names": [{"displayName": "Ada"}], "phoneNumbers": [{"value": "555"}]},
            id="no-canonical-form",
        ),
    ],
)
def test_contact_without_usable_number_is_skipped(
    run_cli, credentials, asterisk, fake_people_api, contact
):
    fake_people_api({"connections": [contact]})

    run_cli()

    assert sent_commands(asterisk) == []


def test_empty_names_list_becomes_unknown(
    run_cli, credentials, asterisk, fake_people_api
):
    contact = {"names": [], "phoneNumbers": [{"canonicalForm": "+12125550100"}]}
    fake_people_api({"connections": [contact]})

    run_cli()

    assert sent_commands(asterisk) == [
        ["asterisk", "-rx", 'database put cidname +12125550100 "Unknown"']
    ]


@pytest.mark.xfail(
    strict=True, raises=KeyError, reason="bug: crashes if a contact has no names key"
)
def test_missing_names_key_becomes_unknown(
    run_cli, credentials, asterisk, fake_people_api
):
    contact = {"phoneNumbers": [{"canonicalForm": "+12125550100"}]}
    fake_people_api({"connections": [contact]})

    run_cli()

    assert sent_commands(asterisk) == [
        ["asterisk", "-rx", 'database put cidname +12125550100 "Unknown"']
    ]


def test_noauth_flag_only_authorizes(run_cli, credentials, asterisk, fake_people_api):
    build = fake_people_api({"connections": []})

    run_cli("--noauth_local_webserver")

    flags = credentials.call_args.args[0]
    assert flags.noauth_local_webserver is True
    build.assert_not_called()
    asterisk.assert_not_called()


def test_help_prints_usage_and_exits_zero(run_cli, credentials, capsys):
    with pytest.raises(SystemExit) as excinfo:
        run_cli("--help")

    assert excinfo.value.code in (None, 0)
    assert "Usage:" in capsys.readouterr().out
    credentials.assert_not_called()


def test_unknown_flag_exits_with_usage_error(run_cli, credentials):
    with pytest.raises(SystemExit) as excinfo:
        run_cli("--bogus")

    # a string status is printed to stderr and makes the process exit 1
    assert "Usage:" in excinfo.value.code
    credentials.assert_not_called()


# get_credentials


def test_valid_stored_credentials_are_reused(oauth):
    stored = mock.Mock(invalid=False)
    oauth.storage.return_value.get.return_value = stored

    result = googlecontacts.get_credentials(mock.sentinel.flags)

    assert result is stored
    oauth.run_flow.assert_not_called()


@pytest.mark.parametrize(
    "stored",
    [
        pytest.param(None, id="nothing-stored"),
        pytest.param(mock.Mock(invalid=True), id="invalid"),
    ],
)
def test_unusable_stored_credentials_start_oauth_flow(oauth, stored):
    oauth.storage.return_value.get.return_value = stored

    result = googlecontacts.get_credentials(mock.sentinel.flags)

    assert result is oauth.run_flow.return_value
    oauth.run_flow.assert_called_once_with(
        oauth.make_flow.return_value, oauth.storage.return_value, mock.sentinel.flags
    )
