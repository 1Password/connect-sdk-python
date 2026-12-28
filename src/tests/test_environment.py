from unittest.mock import patch

import pytest

from onepasswordconnectsdk import client


@pytest.fixture
def factory(monkeypatch):
    monkeypatch.setenv("OP_CONNECT_HOST", "https://default.example")
    monkeypatch.setenv("OP_CONNECT_TOKEN", "default-token")
    monkeypatch.delenv("OP_CONNECT_CLIENT_ASYNC", raising=False)
    with patch.object(client, "new_client") as create:
        yield create


def test_environment_defaults(factory):
    client.new_client_from_environment()
    factory.assert_called_once_with("https://default.example", "default-token", False)


def test_custom_environment(factory, monkeypatch):
    monkeypatch.setenv("APP_HOST", "https://app.example")
    monkeypatch.setenv("APP_TOKEN", "app-token")
    monkeypatch.setenv("OP_CONNECT_CLIENT_ASYNC", "True")
    client.new_client_from_environment(host_env="APP_HOST", token_env="APP_TOKEN")
    factory.assert_called_once_with("https://app.example", "app-token", True)


def test_custom_token_only(factory, monkeypatch):
    monkeypatch.setenv("APP_TOKEN", "app-token")
    client.new_client_from_environment(token_env="APP_TOKEN")
    factory.assert_called_once_with("https://default.example", "app-token", False)


def test_explicit_values_take_precedence(factory):
    client.new_client_from_environment(
        "https://explicit.example", "explicit-token", host_env="APP_HOST", token_env="APP_TOKEN"
    )
    factory.assert_called_once_with("https://explicit.example", "explicit-token", False)


@pytest.mark.parametrize("keyword, error", [
    ("host_env", client.EnvironmentHostNotSetException),
    ("token_env", client.EnvironmentTokenNotSetException),
])
def test_missing_custom_variable_does_not_use_default(factory, monkeypatch, keyword, error):
    monkeypatch.delenv("APP_MISSING", raising=False)
    with pytest.raises(error, match="APP_MISSING"):
        client.new_client_from_environment(**{keyword: "APP_MISSING"})
    factory.assert_not_called()
