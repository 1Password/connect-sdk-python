import pytest
import pytest_asyncio
from httpx import Response

from onepasswordconnectsdk import models, new_client
from onepasswordconnectsdk.errors import FailedToRetrieveItemException

VAULT = "v" * 26
ITEM = "i" * 26
FILE = "f" * 26
ITEMS = f"/v1/vaults/{VAULT}/items"


@pytest_asyncio.fixture(params=[False, True], ids=["sync", "async"])
async def invoke(request):
    is_async = request.param
    sdk = new_client("https://example.invalid", "dummy", is_async=is_async)

    async def call(method, *args):
        result = getattr(sdk, method)(*args)
        return await result if is_async else result

    try:
        yield call
    finally:
        if is_async:
            await sdk.session.aclose()
        else:
            sdk.session.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 503])
@pytest.mark.parametrize("method, verb, suffix, args", [
    ("get_item_by_id", "GET", f"/{ITEM}", (ITEM, VAULT)),
    ("get_item_by_title", "GET", "", ("Login", VAULT)),
    ("get_items", "GET", "", (VAULT,)),
    ("get_items_by_tag", "GET", "", (VAULT, "secret-service")),
    ("get_items_by_tags", "GET", "", (VAULT, "secret-service")),
    ("get_file", "GET", f"/{ITEM}/files/{FILE}", (FILE, ITEM, VAULT)),
    ("get_files", "GET", f"/{ITEM}/files", (ITEM, VAULT)),
    ("get_file_content", "GET", f"/{ITEM}/files/{FILE}/content", (FILE, ITEM, VAULT)),
    ("create_item", "POST", "", (VAULT,)),
    ("update_item", "PUT", f"/{ITEM}", (ITEM, VAULT)),
    ("delete_item", "DELETE", f"/{ITEM}", (ITEM, VAULT)),
])
async def test_http_error_status(respx_mock, invoke, method, verb, suffix, args, status):
    route = respx_mock.request(verb, ITEMS + suffix).mock(
        return_value=Response(status, json={"message": "test failure"})
    )
    if method in ("create_item", "update_item"):
        args = (*args, models.Item(title="Login", vault=models.ItemVault(id=VAULT)))
    with pytest.raises(FailedToRetrieveItemException, match="test failure") as exc:
        await invoke(method, *args)
    assert route.call_count == 1
    assert exc.value.status_code == status


@pytest.mark.asyncio
@pytest.mark.parametrize("matches", [0, 2])
async def test_title_match_count_has_no_http_error(respx_mock, invoke, matches):
    respx_mock.get(ITEMS).mock(return_value=Response(200, json=[{"title": "Login"}] * matches))
    with pytest.raises(FailedToRetrieveItemException, match=f"Found {matches} items") as exc:
        await invoke("get_item_by_title", "Login", VAULT)
    assert exc.value.status_code is None
