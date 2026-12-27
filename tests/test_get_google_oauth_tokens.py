import importlib

import pytest


@pytest.mark.xfail(
    strict=True,
    raises=ModuleNotFoundError,
    reason="bug: imports gdata, which is not a declared dependency",
)
def test_script_can_be_imported():
    importlib.import_module("get_google_oauth_tokens")
