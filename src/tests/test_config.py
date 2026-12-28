from httpx import Response
import pytest
import onepasswordconnectsdk
from onepasswordconnectsdk import client
from onepasswordconnectsdk.config import UnknownSectionAndFieldTag

VAULT_ID = "abcdefghijklmnopqrstuvwxyz"
ITEM_NAME1 = "TEST USER"
ITEM_ID1 = "wepiqdxdzncjtnvmv5fegud4q1"
ITEM_NAME2 = "Another User"
ITEM_ID2 = "wepiqdxdzncjtnvmv5fegud4q2"
HOST = "https://mock_host"
TOKEN = "jwt_token"
SS_CLIENT = client.new_client(HOST, TOKEN)

USERNAME_VALUE = "new_user"
PASSWORD_VALUE = "password"
HOST_VALUE = "http://somehost"


class Config:
    username: f'opitem:"{ITEM_NAME1}" opfield:.username opvault:{VAULT_ID}' = None
    password: f'opitem:"{ITEM_NAME1}" opfield:section1.password opvault:{VAULT_ID}' = None
    host: f'opitem:"{ITEM_NAME2}" opfield:.host opvault:{VAULT_ID}' = None


CONFIG_CLASS = Config()


@pytest.mark.parametrize("section", ["", "section1"])
@pytest.mark.parametrize("use_object", [False, True])
def test_load_dotted_field_labels(respx_mock, section, use_object):
    field = {"id": "email", "label": "test.name@example.com", "value": "secret"}
    if section:
        field["section"] = {"id": section}
    payload = dict(item, fields=[field])
    respx_mock.get(f"v1/vaults/{VAULT_ID}/items/{ITEM_ID1}").mock(
        return_value=Response(200, json=payload)
    )
    field_path = f"{section}.test.name@example.com"
    if use_object:
        class DottedConfig:
            password: f'opitem:{ITEM_ID1} opfield:{field_path} opvault:{VAULT_ID}'

        result = onepasswordconnectsdk.load(SS_CLIENT, DottedConfig())
        assert result.password == "secret"
    else:
        result = onepasswordconnectsdk.load_dict(SS_CLIENT, {
            "password": {"opitem": ITEM_ID1, "opfield": field_path, "opvault": VAULT_ID}
        })
        assert result == {"password": "secret"}


@pytest.mark.parametrize("use_object", [False, True])
@pytest.mark.parametrize("label", ["password", "test.name@example.com"])
@pytest.mark.parametrize("section, root_first, expected", [
    ("Main Login", True, "target"),
    ("Main Login", False, "target"),
    ("sec2", False, "target"),
    ("Missing", True, None),
    ("", False, "root"),
])
def test_load_duplicate_field_labels(respx_mock, use_object, label, section, root_first, expected):
    root = {"id": "root", "label": label, "value": "root"}
    other = {"id": "other", "label": label, "value": "other", "section": {"id": "sec1"}}
    target = {"id": "target", "label": label, "value": "target", "section": {"id": "sec2"}}
    payload = dict(item, sections=[
        {"id": "sec1", "label": "Other"},
        {"id": "sec2", "label": "Main Login"},
    ], fields=[root, target, other] if root_first else [other, target, root])
    respx_mock.get(f"v1/vaults/{VAULT_ID}/items/{ITEM_ID1}").mock(
        return_value=Response(200, json=payload)
    )
    field_path = f"{section}.{label}"

    def lookup():
        if use_object:
            class ConfigWithSection:
                password: f'opitem:{ITEM_ID1} opfield:"{field_path}" opvault:{VAULT_ID}'

            return onepasswordconnectsdk.load(SS_CLIENT, ConfigWithSection()).password
        return onepasswordconnectsdk.load_dict(SS_CLIENT, {
            "password": {"opitem": ITEM_ID1, "opfield": field_path, "opvault": VAULT_ID}
        })["password"]

    if expected is None:
        with pytest.raises(UnknownSectionAndFieldTag):
            lookup()
    else:
        assert lookup() == expected


def test_load(respx_mock):
    mock_items_list1 = respx_mock.get(f"v1/vaults/{VAULT_ID}/items?filter=title eq \"{ITEM_NAME1}\"").mock(
        return_value=Response(200, json=[item])
    )
    mock_item1 = respx_mock.get(f"v1/vaults/{VAULT_ID}/items/{ITEM_ID1}").mock(return_value=Response(200, json=item))
    mock_items_list2 = respx_mock.get(f"v1/vaults/{VAULT_ID}/items?filter=title eq \"{ITEM_NAME2}\"").mock(
        return_value=Response(200, json=[item2])
    )
    mock_item2 = respx_mock.get(f"v1/vaults/{VAULT_ID}/items/{ITEM_ID2}").mock(return_value=Response(200, json=item2))

    config_with_values = onepasswordconnectsdk.load(SS_CLIENT, CONFIG_CLASS)

    assert mock_items_list1.called
    assert mock_item1.called
    assert mock_items_list2.called
    assert mock_item2.called

    assert config_with_values.username == USERNAME_VALUE
    assert config_with_values.password == PASSWORD_VALUE
    assert config_with_values.host == HOST_VALUE


def test_load_dict(respx_mock):
    config_dict = {
        "username": {
            "opitem": ITEM_NAME1,
            "opfield": ".username",
            "opvault": VAULT_ID
        },
        "password": {
            "opitem": ITEM_NAME1,
            "opfield": "section1.password",
            "opvault": VAULT_ID
        }
    }

    mock_item_list = respx_mock.get(f"v1/vaults/{VAULT_ID}/items?filter=title eq \"{ITEM_NAME1}\"").mock(
        return_value=Response(200, json=[item]))
    mock_item = respx_mock.get(f"v1/vaults/{VAULT_ID}/items/{ITEM_ID1}").mock(return_value=Response(200, json=item))

    config_with_values = onepasswordconnectsdk.load_dict(SS_CLIENT, config_dict)

    assert mock_item_list.called
    assert mock_item.called
    assert config_with_values['username'] == USERNAME_VALUE
    assert config_with_values['password'] == PASSWORD_VALUE


@pytest.mark.parametrize("default", ["fallback", "", None])
def test_load_dict_missing_field_uses_default(respx_mock, default):
    respx_mock.get(f"v1/vaults/{VAULT_ID}/items/{ITEM_ID1}").mock(
        return_value=Response(200, json=item)
    )
    config = {
        "missing": {"opitem": ITEM_ID1, "opfield": ".missing", "opvault": VAULT_ID, "default": default},
        "username": {"opitem": ITEM_ID1, "opfield": ".username", "opvault": VAULT_ID, "default": "fallback"},
    }

    assert onepasswordconnectsdk.load_dict(SS_CLIENT, config) == {
        "missing": default,
        "username": USERNAME_VALUE,
    }


def test_load_dict_empty_field_returns_none(respx_mock):
    config_dict = {
        "username": {
            "opitem": ITEM_NAME1,
            "opfield": ".username",
            "opvault": VAULT_ID
        },
        "empty": {
            "opitem": ITEM_NAME1,
            "opfield": ".empty_field",
            "opvault": VAULT_ID
        }
    }

    respx_mock.get(f"v1/vaults/{VAULT_ID}/items?filter=title eq \"{ITEM_NAME1}\"").mock(
        return_value=Response(200, json=[item_with_empty_field]))
    respx_mock.get(f"v1/vaults/{VAULT_ID}/items/{ITEM_ID1}").mock(
        return_value=Response(200, json=item_with_empty_field))

    config_with_values = onepasswordconnectsdk.load_dict(SS_CLIENT, config_dict)

    assert config_with_values['username'] == USERNAME_VALUE
    assert config_with_values['empty'] is None


item = {
    "id": ITEM_ID1,
    "title": ITEM_NAME1,
    "vault": {
        "id": VAULT_ID
    },
    "category": "LOGIN",
    "sections": [
        {
            "id": "section1",
            "label": "section1"
        }
    ],
    "fields": [
        {
            "id": "password",
            "label": "password",
            "value": PASSWORD_VALUE,
            "section": {
                "id": "section1"
            }
        },
        {
            "id": "username",
            "label": "username",
            "value": USERNAME_VALUE
        }
    ]
}

item_with_empty_field = {
    "id": ITEM_ID1,
    "title": ITEM_NAME1,
    "vault": {
        "id": VAULT_ID
    },
    "category": "LOGIN",
    "fields": [
        {
            "id": "username",
            "label": "username",
            "value": USERNAME_VALUE
        },
        {
            "id": "empty_field",
            "label": "empty_field"
        }
    ]
}

item2 = {
    "id": ITEM_ID2,
    "title": ITEM_NAME2,
    "vault": {
        "id": VAULT_ID
    },
    "category": "LOGIN",
    "fields": [
        {
            "id": "716C5B0E95A84092B2FE2CC402E0DDDF",
            "label": "host",
            "value": HOST_VALUE
        }
    ]
}
