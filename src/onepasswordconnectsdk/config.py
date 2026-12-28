import os
import shlex
from typing import List, Dict, Optional, TYPE_CHECKING
import httpx

if TYPE_CHECKING:
    from onepasswordconnectsdk.client import Client
from onepasswordconnectsdk.models import (
    Item,
    ParsedField,
    ParsedItem,
    Section,
)
from onepasswordconnectsdk.models.constants import (
    ITEM_TAG,
    FIELD_TAG,
    VAULT_TAG,
    VAULT_ID_ENV_VARIABLE,
)


class ClientConfig:
    """Configuration class for 1Password Connect client.
    Inherits from httpx.BaseClient to support all httpx client options.
    """
    def __init__(self, ca_file: Optional[str] = None, **kwargs):
        """Initialize client configuration

        Args:
            ca_file (Optional[str]): Path to CA certificate file for SSL verification
            **kwargs: Additional httpx client options
        """
        self.ca_file = ca_file
        self.httpx_options = kwargs

    def get_client_args(self, base_url: str, headers: Dict[str, str], timeout: float) -> Dict:
        """Get arguments for httpx client initialization

        Args:
            base_url (str): Base URL for the client
            headers (Dict[str, str]): Headers to include in requests
            timeout (float): Request timeout in seconds

        Returns:
            Dict: Arguments for httpx client initialization
        """
        args = {
            'base_url': base_url,
            'headers': headers,
            'timeout': timeout,
        }

        # Set verify from ca_file first
        if self.ca_file:
            args['verify'] = self.ca_file

        # Allow httpx_options (including verify) to override
        args.update(self.httpx_options)

        return args


def load_dict(client: "Client", config: dict):
    """Load: Takes a dictionary with keys specifiying the user
    desired naming scheme of the values to return. Each key's
    value is a dictionary that includes information on where
    to find the item field value in 1Password.

    Example dictionary
    {
        "foo": {
            "opitem": "Name of item in 1Password",  # noqa: RST301
            "opfield": "section_name.field_name"
        },  # noqa: RST203
        "bar": {
            "opitem": "Name of another item in 1Password",  # noqa: RST301
            "opfield": ".field_name",
            "opvault" "some_vault_id"
        }  # noqa: RST201
    }  # noqa: RST201

    opitem (required): describes the name of the item to access from 1Password

    opfield (required): the section and field label, separated by the first
    period. Additional periods are part of the field label. Use an empty
    section for fields outside a section, for example .test.name@example.com.

    opvault: Only required if OP_VAULT is not set. Used to decribe the
    vault in which to fetch the item

    default (optional): value to return when the field is missing.
    Without a default, a missing field raises UnknownSectionAndFieldTag.

    Args:
        client (Client): An instantied 1Password Connect client.

        config (dict): A dict with user specfied names for keys. Each key's
        value is a dictionary that includes information on where to find
        the item field value in 1Password.

    Returns:
        dict: A dictionary of user specified keys with values retrieved
        from 1Password
    """

    items: dict = {}
    config_values: Dict[str, Optional[str]] = {}
    defaults = {name: tags["default"] for name, tags in config.items() if "default" in tags}

    for field, tags in config.items():
        item_tag = tags.get(ITEM_TAG)
        field_tag = tags.get(FIELD_TAG)
        vault_tag = tags.get(VAULT_TAG)
        item_vault = _vault_uuid_for_field(field=field, vault_tag=vault_tag)
        key = f"{item_vault}/{item_tag}"
        item: ParsedItem = items.get(key)  # type: ignore

        if item:
            item.fields.append(ParsedField(field, field_tag))
        else:
            item = ParsedItem(
                vault_uuid=item_vault,
                item_title=item_tag,
                fields=[ParsedField(field, field_tag)],
            )
        items[key] = item
    for item_key, item in items.items():
        _set_values_for_item(client=client,
                             parsed_item=item,
                             config_dict=config_values,
                             defaults=defaults)

    return config_values


def load(client: "Client", config: object):
    """Load: Takes a an object with class attributes annotated with tags
    describing where to find desired fields in 1Password. Manipulates given object
    and fills attributes in with 1Password item field values.

    Example class object
    class Foo():
        foo: 'opitem:"Name of Item" opfield:section_name.field_name' # noqa: E501, RST301
        bar: 'opitem:"Name of another item" opfield:.field_name opvault:vault_id' # noqa: E501

    opitem (required): describes the name of the item to access from 1Password

    opfield (required): describes the name of the field to access
    within the specified item. The first period separates the section from
    the field label; additional periods are part of the field label.

    opvault: Only required if OP_VAULT is not set. Used to decribe
    the vault in which to fetch the item

    Args:
        client (Client): An instantied 1Password Connect client.
        config (object): An object of a custom annoted class.
    """
    items: dict = {}
    annotations = config.__class__.__annotations__

    for field, tags in annotations.items():
        parsed_tags = _parse_tags(tags)
        item_tag = parsed_tags.get(ITEM_TAG)
        field_tag = parsed_tags.get(FIELD_TAG)
        vault_tag = parsed_tags.get(VAULT_TAG)
        item_vault = _vault_uuid_for_field(field=field, vault_tag=vault_tag)
        key = f"{item_vault}/{item_tag}"
        item: ParsedItem = items.get(key)  # type: ignore

        if item:
            item.fields.append(ParsedField(field, field_tag))
        else:
            item = ParsedItem(
                vault_uuid=item_vault,
                item_title=item_tag,
                fields=[ParsedField(field, field_tag)],
            )
        items[key] = item

    for item_key, item in items.items():
        _set_values_for_item(client=client,
                             parsed_item=item,
                             config_object=config)

    return config


def _parse_tags(tags: str):
    """Takes a string of whitespace seperated tags
    and assigns them to a dict. Expects each tag to
    be of the format 'tag_name:tag_value'

    Args:
        tags (str): The tags to parse

    Returns:
        dict: The parsed tags
    """
    return dict(item.split(":") for item in shlex.split(tags))  # type: ignore


def _vault_uuid_for_field(field: str, vault_tag: dict):
    env_vault_uuid = os.environ.get(VAULT_ID_ENV_VARIABLE)
    if vault_tag:
        return vault_tag
    elif env_vault_uuid:
        return env_vault_uuid
    raise NoVaultSetForFieldException(
        f"There \
        is no vault for {field} field"
    )


def _set_values_for_item(
    client: "Client",
    parsed_item: ParsedItem,
    config_dict={},
    config_object: object = None,
    defaults: Optional[dict] = None,
):
    # Fetching the full item
    item: Item = client.get_item(parsed_item.item_title, parsed_item.vault_uuid)

    sections = _convert_sections_to_dict(item.sections)

    for parsed_field in parsed_item.fields:
        if parsed_field.tag is None:
            raise NoFieldTagSetForFieldException(
                f"There is no {FIELD_TAG} specified \
                for {parsed_field.name}"
            )

        path_parts = parsed_field.tag.split(".", 1)
        if len(path_parts) != 2:
            raise InvalidFieldPathException(
                f"Invalid field path format for \
                {parsed_field.name}"
            )

        section, label = path_parts
        expected_section_id = (sections.get(section) or section) if section else None
        value_found = False
        for field in item.fields:
            try:
                section_id = field.section.id
            except AttributeError:
                section_id = None

            if field.label != label or section_id != expected_section_id:
                continue

            value_found = True
            if config_object:
                setattr(config_object, parsed_field.name, field.value)
            else:
                config_dict[parsed_field.name] = field.value
            break
        if not value_found:
            if defaults is not None and parsed_field.name in defaults:
                config_dict[parsed_field.name] = defaults[parsed_field.name]
                continue
            raise UnknownSectionAndFieldTag(
                f"There is no section {section} \
                for field {label}"
            )


def _convert_sections_to_dict(sections: List[Section]):
    if not sections:
        return {}

    section_dict = {section.label: section.id for section in sections}
    return section_dict


class ConfigurationError(RuntimeError):
    pass


class NoVaultSetForFieldException(ConfigurationError):
    pass


class NoFieldTagSetForFieldException(ConfigurationError):
    pass


class InvalidFieldPathException(ConfigurationError):
    pass


class UnknownSectionAndFieldTag(ConfigurationError):
    pass
