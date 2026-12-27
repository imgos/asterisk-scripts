import pytest

import asteriskhelp


def test_read_config_returns_parsed_json(tmp_path):
    config_file = tmp_path / "config.json"
    config_file.write_text('{"country_code": "1", "users": {}}')

    config = asteriskhelp.read_config(str(config_file))

    assert config == {"country_code": "1", "users": {}}


@pytest.mark.parametrize("content", ["", "{not json"])
def test_malformed_config_exits_and_names_the_file(tmp_path, capsys, content):
    config_file = tmp_path / "config.json"
    config_file.write_text(content)

    with pytest.raises(SystemExit):
        asteriskhelp.read_config(str(config_file))

    output = capsys.readouterr().out
    assert "Parse Error" in output
    assert str(config_file) in output


def test_missing_config_exits_and_names_the_file(tmp_path, capsys):
    config_file = tmp_path / "missing.json"

    with pytest.raises(SystemExit):
        asteriskhelp.read_config(str(config_file))

    output = capsys.readouterr().out
    assert "Error reading configuration" in output
    assert str(config_file) in output


@pytest.mark.xfail(
    strict=True, reason="bug: read_config calls sys.exit() with no status, so exits 0"
)
def test_missing_config_exits_nonzero(tmp_path):
    with pytest.raises(SystemExit) as excinfo:
        asteriskhelp.read_config(str(tmp_path / "missing.json"))

    assert excinfo.value.code not in (None, 0)
