"""Offline integration tests: use HA's real classes, never a running instance."""

import asyncio
import json
from datetime import time, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pytest
from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntityFeature,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util

from custom_components import norish
from custom_components.norish import coordinator as api
from custom_components.norish import imports as jobs
from custom_components.norish import sensor
from custom_components.norish import websocket as ws
from custom_components.norish.calendar import NorishCalendar
from custom_components.norish.recipes import prepare_recipe, quantity
from custom_components.norish.todo import NorishStoreList

SUMMARY = {"id": "a", "version": 2, "updatedAt": "today", "image": "/recipes/a.jpg"}
DETAIL = {
    "id": "a",
    "name": "Soup",
    "systemUsed": "metric",
    "description": " A warming soup. ",
    "steps": [
        {"systemUsed": "metric", "order": 4, "step": "Simmer."},
        {"systemUsed": "us", "order": 1, "step": "Heat up."},
        {"systemUsed": "metric", "order": 1, "step": "Wash peas."},
        {"systemUsed": "metric", "order": 2, "step": "  ## Base  "},
        {"systemUsed": "metric", "order": 3, "step": "Add peas.", "images": ["x"]},
        {"systemUsed": "metric", "order": 5, "step": "# Finish"},
        {"systemUsed": "metric", "order": 6, "step": "Serve."},
        {"systemUsed": "metric", "order": 7, "step": "# Empty"},
    ],
    "recipeIngredients": [
        {
            "systemUsed": "metric",
            "order": 2,
            "ingredientName": "Oil",
            "amount": 1.5,
            "unit": "tablespoon",
        },
        {
            "systemUsed": "us",
            "order": 1,
            "ingredientName": "Peas",
            "amount": 14,
            "unit": "ounce",
        },
        {
            "systemUsed": "metric",
            "order": 1,
            "ingredientName": "Peas",
            "amount": 400,
            "unit": "gram",
        },
        {"systemUsed": "metric", "order": 0, "ingredientName": "# Base"},
    ],
}
GROCERIES = [
    {"id": "b", "version": 5, "name": "Oil", "sortOrder": 7},
    {"id": "x", "version": 7, "name": "Rice", "storeId": "shop", "sortOrder": 0},
    {"id": "c", "version": 1, "name": "Salt", "sortOrder": 8},
    {
        "id": "a",
        "version": 2,
        "name": "Peas",
        "amount": 400,
        "unit": "gram",
        "sortOrder": 3,
    },
]


def result(value):
    return {"result": {"data": {"json": value}}}


def page(*summaries, cursor=None):
    return {"recipes": list(summaries), "nextCursor": cursor}


def core(first=None):
    batch = [result([{"recipeId": "a"}]), result({"groceries": GROCERIES})]
    if first is not None:
        batch.append(result(first))
    return batch


@pytest.fixture
def coordinator(tmp_path, monkeypatch):
    hass = MagicMock()
    hass.config.config_dir = str(tmp_path)
    hass.config.language = "de"
    hass.async_add_executor_job = AsyncMock(side_effect=lambda func, *args: func(*args))
    entry = MagicMock(options={}, entry_id="example")
    obj = api.NorishCoordinator(hass, entry, "https://example.invalid", "")
    hass.data = {"norish": {entry.entry_id: obj}}
    obj._fetch_stores_cached = AsyncMock()
    obj.store_map = {"shop": "Market"}
    obj.data = {"groceries": GROCERIES}
    monkeypatch.setattr(
        api,
        "async_get_clientsession",
        MagicMock(side_effect=AssertionError("Offline only")),
    )
    return obj


@pytest.fixture
def shopping(coordinator):
    return NorishStoreList(coordinator, coordinator.config_entry, None, "Unsorted")


def test_recipe_projection():
    recipe = prepare_recipe(SUMMARY, DETAIL)
    card = recipe.as_card("de")
    assert card["ingredients"] == [
        {"heading": "Base"},
        {"name": "Peas", "quantity": "400 g"},
        {"name": "Oil", "quantity": "1,5 EL"},
    ]
    assert card["img"] is None and "image" not in card
    assert card["description"] == "A warming soup."
    assert card["steps"] == [
        {"text": "Wash peas.", "heading": ""},
        {"text": "Add peas.", "heading": "Base"},
        {"text": "Simmer.", "heading": "Base"},
        {"text": "Serve.", "heading": "Finish"},
    ]
    empty = prepare_recipe(SUMMARY, {**DETAIL, "steps": None, "description": None})
    assert empty.steps == [] and not empty.description
    assert recipe.as_card("en")["ingredients"][2]["quantity"] == "1.5 tbsp"
    us = prepare_recipe(SUMMARY, {**DETAIL, "systemUsed": "us"})
    assert us.as_card("en")["ingredients"] == [{"name": "Peas", "quantity": "14 oz"}]
    assert us.steps == [{"text": "Heat up.", "heading": ""}]
    assert quantity(None, None, "de") == ""
    assert quantity(0.5, "my-unit", "en") == "0.5 my-unit"


@pytest.mark.asyncio
async def test_poll_pagination_deltas_and_deletion(coordinator):
    other = {**SUMMARY, "id": "b", "image": None}
    first = core(page(SUMMARY, cursor=1))
    second = [result(page(other))]
    details = [result(DETAIL), result({**DETAIL, "id": "b"})]
    new = {**SUMMARY, "version": 3}
    newer = {**new, "updatedAt": "tomorrow"}
    fetch = coordinator._fetch_trpc_batch = AsyncMock(
        side_effect=[
            first,
            second,
            details,
            first,
            second,
            core(page(new)),
            [result(DETAIL)],
            core(page(newer)),
            [result(DETAIL)],
            core(page()),
        ]
    )
    image = coordinator._cache_image = AsyncMock(
        return_value="/local/norish_images/a.jpg"
    )
    data = await coordinator._async_update_data()
    assert [name for name, _ in fetch.await_args_list[0].args[0]] == [
        "calendar.listItems",
        "groceries.list",
        "recipes.list",
    ]
    assert fetch.await_args_list[1].args[0][0][1]["cursor"] == 1
    assert fetch.await_args_list[2].args[0] == [
        ("recipes.get", {"id": "a"}),
        ("recipes.get", {"id": "b"}),
    ]
    assert list(coordinator.recipes) == ["a", "b"]
    assert data["calendar"][0]["_local_image"] == "/local/norish_images/a.jpg"
    assert "ingredients" not in repr(data["calendar"]) and "steps" not in repr(data)
    await coordinator._async_update_data()
    assert fetch.await_count == 5 and image.await_count == 1
    await coordinator._async_update_data()
    assert list(coordinator.recipes) == ["a"] and image.await_count == 2
    await coordinator._async_update_data()
    assert image.await_count == 3
    await coordinator._async_update_data()
    assert coordinator.recipes == {}


@pytest.mark.asyncio
async def test_recipe_errors_keep_snapshot_and_core(coordinator):
    old = prepare_recipe(SUMMARY, DETAIL)
    coordinator.recipes = {"a": old}
    error = {"error": {"json": {"message": "not available"}}}
    coordinator._fetch_trpc_batch = AsyncMock(
        side_effect=[
            [*core(), error],
            core(page({**SUMMARY, "id": "b"}, cursor=1)),
            None,
            core(page({**SUMMARY, "version": 3})),
            [error],
            core(page({**SUMMARY, "version": 3})),
            UpdateFailed("429"),
            core({"recipes": [], "nextCursor": None, "total": 8}),
        ]
    )
    for _ in range(5):
        data = await coordinator._async_update_data()
        assert data["groceries"] == GROCERIES
        assert data["calendar"][0]["_recipe"]["name"] == "Soup"
        assert coordinator.recipes == {"a": old}


@pytest.mark.asyncio
async def test_first_and_regular_polls_include_recipes_at_any_hour(coordinator):
    coordinator.data = None
    clock = dt_util.now().replace(hour=3, minute=42)
    fetch = coordinator._fetch_trpc_batch = AsyncMock(
        side_effect=[core(page(SUMMARY)), [result(DETAIL)], core(page(SUMMARY))]
    )
    coordinator._cache_image = AsyncMock(return_value=None)
    with patch.object(dt_util, "now", return_value=clock):
        coordinator.data = await coordinator._async_update_data()
        await coordinator._async_update_data()
    assert [calls.args[0][-1][0] for calls in fetch.await_args_list] == [
        "recipes.list",
        "recipes.get",
        "recipes.list",
    ]
    assert coordinator.recipe_status == "ready"
    coordinator._cache_image.assert_awaited_once()


@pytest.mark.asyncio
async def test_card_status_updates_even_without_recipes(coordinator):
    hass = coordinator.hass
    connection = MagicMock(subscriptions={})
    registry = MagicMock()
    registry.async_get_entity_id.return_value = "todo.renamed"
    registry.async_get.return_value = MagicMock(
        disabled_by=None,
        platform="norish",
        config_entry_id="example",
        unique_id="example_shopping_unsorted",
    )
    error = {"error": {"json": {"message": "offline"}}}
    coordinator._fetch_trpc_batch = AsyncMock(
        side_effect=[
            core(),
            [*core(), error],
            core(page()),
            core(page(SUMMARY)),
            [error],
            core(page(SUMMARY)),
            [result(DETAIL)],
            [*core(), error],
        ]
    )
    coordinator._cache_image = AsyncMock(return_value=None)
    with (
        patch.object(ws.er, "async_get", return_value=registry),
        patch.object(ws, "async_dispatcher_connect") as connect,
    ):
        ws.subscribe(hass, connection, {"id": 1, "language": "en"})
        publish = connect.call_args.args[2]
        # An action refresh without recipes is not evidence of an empty catalog.
        coordinator._force_refresh = True
        await coordinator._async_update_data()
        coordinator._force_refresh = False
        publish()
        for _ in range(5):
            await coordinator._async_update_data()
            publish()
    events = [call.args[1] for call in connection.send_event.call_args_list]
    assert [e["status"] for e in events] == [
        "loading",
        "unavailable",
        "ready",
        "unavailable",
        "ready",
    ]
    assert all(not e["recipes"] for e in events[:-1])
    assert events[-1]["recipes"][0]["id"] == "a"
    assert coordinator.recipe_status == "ready"  # Cached data survives the outage.


@pytest.mark.asyncio
async def test_setup_retry_before_any_coordinator(coordinator):
    hass = coordinator.hass
    hass.data = {}
    connection = MagicMock(subscriptions={})
    entry = MagicMock(domain="norish", state=ConfigEntryState.SETUP_IN_PROGRESS)
    hass.config_entries.async_entries.return_value = [entry]
    with (
        patch.object(ws.er, "async_get"),
        patch.object(ws, "async_dispatcher_connect") as connect,
    ):
        ws.subscribe(hass, connection, {"id": 2, "language": "en"})
        entry_changed = connect.call_args_list[0].args[2]
        entry.state = ConfigEntryState.SETUP_RETRY
        entry_changed(None, entry)
        entry.state = ConfigEntryState.SETUP_IN_PROGRESS
        entry_changed(None, entry)
    assert [
        call.args[1]["status"] for call in connection.send_event.call_args_list
    ] == [
        "loading",
        "unavailable",
        "loading",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        [None, None],
        [core(page(SUMMARY, cursor=1)), None],
        [core(page(SUMMARY)), [result({"id": "a"})]],
        [core({"recipes": [], "nextCursor": None, "total": 2})],
    ],
)
async def test_failed_first_fetch_does_not_confirm_empty(coordinator, failure):
    coordinator._fetch_trpc_batch = AsyncMock(side_effect=failure)
    if failure[0] is None:
        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()
    else:
        await coordinator._async_update_data()
    assert coordinator.recipe_status == "unavailable"
    assert coordinator.recipes == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("header", ["2700", "7", "invalid", "0", "-1", "9" * 100, None])
async def test_retry_after_seconds_and_fallback(coordinator, header):
    session = MagicMock()
    response = session.get.return_value.__aenter__.return_value
    response.status = 429
    response.headers = {"Retry-After": header} if header else {}
    now = dt_util.utcnow()
    with (
        patch.object(api, "async_get_clientsession", return_value=session),
        patch.object(dt_util, "utcnow", return_value=now),
    ):
        with pytest.raises(UpdateFailed, match="429"):
            await coordinator._async_update_data()
        assert coordinator.update_interval == timedelta(
            seconds=2700 if header == "2700" else 60
        )
        assert not coordinator._cooldown_used
        if header in ("2700", "7"):
            assert coordinator._cooldown_active()
            assert await coordinator._async_update_data() is coordinator.data
            with pytest.raises(HomeAssistantError):
                await coordinator.async_create_grocery("Salt", None)
            session.post.assert_not_called()
        else:
            assert not coordinator._cooldown_active()
        session.get.assert_called_once()
    coordinator._fetch_trpc_batch = AsyncMock(return_value=core(page()))
    with patch.object(dt_util, "utcnow", return_value=now + timedelta(hours=1)):
        await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=900)
    assert coordinator.recipe_status == "ready"


@pytest.mark.asyncio
async def test_short_retry_after_never_shortens_repeated_failure_backoff(coordinator):
    session = MagicMock()
    response = session.get.return_value.__aenter__.return_value
    response.status = 429
    response.headers = {"Retry-After": "5"}
    now = dt_util.utcnow()
    with patch.object(api, "async_get_clientsession", return_value=session):
        for delay in (60, 300, 600):
            with (
                patch.object(dt_util, "utcnow", return_value=now),
                pytest.raises(UpdateFailed),
            ):
                await coordinator._async_update_data()
            assert coordinator.update_interval == timedelta(seconds=delay)
            now += timedelta(seconds=delay)


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["post", "photo", "startup"])
async def test_retry_after_is_shared_across_requests(coordinator, operation):
    session = MagicMock()
    method = session.post if operation == "post" else session.get
    response = method.return_value.__aenter__.return_value
    response.status = 429
    response.headers = {"Retry-After": "600"}
    with patch.object(api, "async_get_clientsession", return_value=session):
        if operation == "post":
            with pytest.raises(HomeAssistantError):
                await coordinator.async_create_grocery("Salt", None)
        elif operation == "photo":
            with pytest.raises(UpdateFailed):
                await coordinator._cache_image(prepare_recipe(SUMMARY, DETAIL))
        else:
            coordinator.data = None
            coordinator.async_config_entry_first_refresh = (
                coordinator._async_update_data
            )
            coordinator.async_add_listener = MagicMock()
            coordinator.hass.config_entries.async_forward_entry_setups = AsyncMock()
            coordinator.config_entry.data = {}
            with patch.object(norish, "NorishCoordinator", return_value=coordinator):
                assert await norish.async_setup_entry(
                    coordinator.hass, coordinator.config_entry
                )
            assert coordinator.recipe_status == "unavailable"
        assert coordinator._cooldown_active()
        method.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status, error", [(401, ConfigEntryAuthFailed), (503, ConfigEntryNotReady)]
)
async def test_startup_auth_and_server_failures(coordinator, status, error):
    session = MagicMock()
    session.get.return_value.__aenter__.return_value.status = status
    coordinator.config_entry.data = {}
    with (
        patch.object(api, "async_get_clientsession", return_value=session),
        patch.object(norish, "NorishCoordinator", return_value=coordinator),
        pytest.raises(error),
    ):
        await norish.async_setup_entry(coordinator.hass, coordinator.config_entry)


@pytest.mark.asyncio
async def test_repeated_401_still_cools_down_before_reauth(coordinator):
    coordinator.async_validate_key = AsyncMock(return_value=False)
    for _ in range(3):
        with pytest.raises(UpdateFailed):
            await coordinator._handle_unauthorized("poll")
    assert coordinator._cooldown_active() and coordinator._cooldown_used
    coordinator._cooldown_until = dt_util.utcnow() - timedelta(seconds=1)
    for _ in range(2):
        with pytest.raises(UpdateFailed):
            await coordinator._handle_unauthorized("poll")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._handle_unauthorized("poll")


@pytest.mark.asyncio
async def test_cooldown_and_backoff(coordinator):
    fetch = coordinator._fetch_trpc_batch = AsyncMock(
        side_effect=[UpdateFailed("429"), core()]
    )
    coordinator._cooldown_until = dt_util.utcnow() + timedelta(minutes=5)
    assert await coordinator._async_update_data() is coordinator.data
    with pytest.raises(HomeAssistantError):
        await coordinator.async_create_grocery("Salt", None)
    fetch.assert_not_awaited()
    coordinator._cooldown_until = None
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=60)
    await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=900)


@pytest.mark.asyncio
async def test_images_are_local_authenticated_and_versioned(coordinator):
    recipe = prepare_recipe(SUMMARY, DETAIL)
    session = MagicMock()
    response = session.get.return_value.__aenter__.return_value
    response.status = 302
    response.content_type = "text/html"
    with patch.object(api, "async_get_clientsession", return_value=session):
        assert coordinator.image_url("https://other.invalid/img") is None
        assert coordinator.image_url("//other.invalid/img") is None
        assert await coordinator._cache_image(recipe) is None
        assert session.get.call_args.kwargs["allow_redirects"] is False
        assert "x-api-key" in session.get.call_args.kwargs["headers"]
        response.status = 200
        assert await coordinator._cache_image(recipe) is None
        response.read.assert_not_called()
        response.content_type = "image/jpeg"
        response.read = AsyncMock(return_value=b"image")
        local = await coordinator._cache_image(recipe)
        assert local.startswith("/local/norish_images/")
        assert (
            Path(coordinator._image_cache_path) / Path(local).name
        ).read_bytes() == b"image"
        assert await coordinator._cache_image(recipe) == local
        assert session.get.call_count == 3
        assert (
            await coordinator._cache_image(
                prepare_recipe({**SUMMARY, "version": 4}, DETAIL)
            )
            != local
        )


@pytest.mark.asyncio
async def test_batch_and_single_core_refresh(coordinator):
    post = coordinator._post_trpc = AsyncMock(
        return_value=[result({"ids": ["one", "two"]})]
    )
    coordinator._fetch_trpc_batch = AsyncMock(return_value=core())
    coordinator.async_refresh = AsyncMock(side_effect=coordinator._async_update_data)
    await coordinator.async_create_groceries(
        prepare_recipe(SUMMARY, DETAIL).ingredients[1:], "shop"
    )
    post.assert_awaited_once()
    name, payload = post.await_args.args
    assert name == "groceries.create" and len(payload) == 2
    assert [
        (row["name"], row["amount"], row["unit"], row["storeId"]) for row in payload
    ] == [("Peas", 400, "gram", "shop"), ("Oil", 1.5, "tablespoon", "shop")]
    assert payload[0]["id"] != payload[1]["id"]
    coordinator.async_refresh.assert_awaited_once()
    coordinator._fetch_trpc_batch.assert_awaited_once()
    assert len(coordinator._fetch_trpc_batch.await_args.args[0]) == 2
    assert not coordinator._force_refresh


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["create", "rename", "toggle", "delete", "move"])
@pytest.mark.parametrize(
    "response",
    [
        None,
        [{"error": {"json": {"message": "bad"}}}],
        [result({"success": False})],
        [result({"success": True, "stale": True})],
    ],
)
async def test_errors_reach_ha(coordinator, shopping, action, response):
    coordinator._post_trpc = AsyncMock(return_value=response)
    refresh = coordinator.async_refresh = AsyncMock()
    with pytest.raises(HomeAssistantError):
        if action == "create":
            await shopping.async_create_todo_item(TodoItem(summary="Mint"))
        elif action == "rename":
            await shopping.async_update_todo_item(
                TodoItem(uid="b", summary="Olive oil")
            )
        elif action == "toggle":
            await shopping.async_update_todo_item(
                TodoItem(uid="b", status=TodoItemStatus.COMPLETED)
            )
        elif action == "delete":
            await shopping.async_delete_todo_items(["b"])
        else:
            await shopping.async_move_todo_item("b")
    assert refresh.await_count == int("stale" in str(response))


@pytest.mark.asyncio
async def test_move_scoped_versioned_and_sorted(coordinator, shopping):
    post = coordinator._post_trpc = AsyncMock(
        return_value=[result({"success": True, "stale": False})]
    )
    coordinator.async_refresh = AsyncMock()
    assert shopping.unique_id == "example_shopping_unsorted"
    assert shopping.supported_features & TodoListEntityFeature.MOVE_TODO_ITEM
    assert [t.summary for t in shopping.todo_items] == ["400 g Peas", "Oil", "Salt"]
    await shopping.async_move_todo_item("c", "a")
    post.assert_awaited_once_with(
        "groceries.reorderInStore",
        {
            "updates": [
                {"id": "a", "version": 2, "sortOrder": 0},
                {"id": "c", "version": 1, "sortOrder": 1},
                {"id": "b", "version": 5, "sortOrder": 2},
            ],
            "savePreference": False,
        },
    )
    await shopping.async_move_todo_item("c")
    assert post.await_args.args[1]["updates"][0]["id"] == "c"
    with pytest.raises(HomeAssistantError):
        await shopping.async_move_todo_item("c", "x")
    with pytest.raises(HomeAssistantError):
        await coordinator.async_delete_groceries(["a", "missing"])
    assert post.await_count == 2


@pytest.mark.asyncio
async def test_subscription_and_permissions(coordinator):
    hass = coordinator.hass
    recipe = prepare_recipe(SUMMARY, DETAIL)
    coordinator.recipes = {"a": recipe}
    connection = MagicMock(subscriptions={})
    registry = MagicMock()
    registry.async_get_entity_id.return_value = "todo.renamed"
    registry.async_get.return_value = MagicMock(
        disabled_by=None,
        platform="norish",
        config_entry_id="example",
        unique_id="example_shopping_unsorted",
    )
    coordinator.async_create_groceries = AsyncMock()
    with (
        patch.object(ws.er, "async_get", return_value=registry),
        patch.object(ws, "async_dispatcher_connect") as connect,
    ):
        ws.subscribe(hass, connection, {"id": 4, "language": "de"})
        registry.async_get_entity_id.assert_called_once_with(
            "todo", "norish", "example_shopping_unsorted"
        )
        connection.send_event.assert_called_once_with(
            4,
            {
                "entity_id": "todo.renamed",
                "status": "ready",
                "recipes": [recipe.as_card("de")],
            },
        )
        publish = connect.call_args.args[2]
        publish()
        connection.send_event.assert_called_once()
        coordinator.recipes = {}
        publish()
        assert connection.send_event.call_args.args[1]["recipes"] == []
        connection.subscriptions[4]()
        assert connect.return_value.call_count == 2
        coordinator.recipes = {"a": recipe}
        add = ws.add_ingredients.__wrapped__
        msg = {
            "id": 5,
            "entity_id": "todo.renamed",
            "recipe_id": "a",
            "revision": recipe.revision,
            "indices": [2, 1, 2],
        }
        await add(hass, connection, {**msg, "revision": "old"})
        await add(hass, connection, {**msg, "indices": [0]})
        connection.user.permissions.check_entity.side_effect = lambda _, policy: (
            policy == "read"
        )
        await add(hass, connection, msg)
        assert connection.send_error.call_count == 3
        coordinator.async_create_groceries.assert_not_called()
        connection.user.permissions.check_entity.side_effect = None
        registry.async_get.return_value.unique_id = "example_shopping_market"
        await add(hass, connection, msg)
        coordinator.async_create_groceries.assert_awaited_once_with(
            recipe.ingredients[1:], "shop"
        )
        coordinator.async_create_groceries.side_effect = HomeAssistantError("Rejected")
        await add(hass, connection, msg)
        connection.send_error.assert_called_with(5, "add_failed", "Rejected")


@pytest.mark.asyncio
async def test_trpc_transport_and_calendar_fallback(coordinator):
    """Exercise request encoding and the 207 response used for partial failures."""
    session = MagicMock()
    response = session.get.return_value.__aenter__.return_value
    response.status = 207
    batch = core(page({**SUMMARY, "image": None}))
    batch[0] = result([{"recipeId": "a", "recipeImage": "/photo.jpg"}])
    response.json = AsyncMock(
        side_effect=[
            batch,
            [result(DETAIL)],
            [*core(), {"error": {"json": {"message": "offline"}}}],
        ]
    )
    post = session.post.return_value.__aenter__.return_value
    post.status = 200
    post.json = AsyncMock(return_value=[result({"ids": ["one"]})])
    coordinator._cache_image = AsyncMock(return_value="/local/norish_images/photo.jpg")
    coordinator.async_refresh = AsyncMock()
    with patch.object(api, "async_get_clientsession", return_value=session):
        await coordinator._async_update_data()
        assert coordinator._cache_image.await_args.args[0].image == "/photo.jpg"
        data = await coordinator._async_update_data()
        assert data["calendar"][0]["_local_image"] == "/local/norish_images/photo.jpg"
        url = urlsplit(session.get.call_args_list[0].args[0])
        assert url.path.endswith("calendar.listItems,groceries.list,recipes.list")
        assert json.loads(parse_qs(url.query)["input"][0])["2"]["json"]["cursor"] == 0
        await coordinator.async_create_grocery("Bread", None)
        assert (
            json.loads(session.post.call_args.kwargs["data"])["0"]["json"][0]["name"]
            == "Bread"
        )
        coordinator.async_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_rate_limit_partial_create_and_invalid_cursor(coordinator):
    coordinator._post_trpc = AsyncMock(
        side_effect=[UpdateFailed("429"), [result({"ids": []})]]
    )
    coordinator.async_refresh = AsyncMock()
    for _ in range(2):
        with pytest.raises(HomeAssistantError):
            await coordinator.async_create_grocery("Bread", None)
    coordinator.async_refresh.assert_not_awaited()
    coordinator.recipes = {"a": prepare_recipe(SUMMARY, DETAIL)}
    coordinator._fetch_trpc_batch = AsyncMock(
        return_value=core(page(SUMMARY, cursor=0))
    )
    await coordinator._async_update_data()
    coordinator._fetch_trpc_batch.assert_awaited_once()
    assert "a" in coordinator.recipes


@pytest.mark.asyncio
async def test_paused_images_resume_without_repeating_details(coordinator):
    first = core(page(SUMMARY))
    fetch = coordinator._fetch_trpc_batch = AsyncMock(
        side_effect=[first, [result(DETAIL)], first, first]
    )
    photo = "/local/norish_images/example.jpg"
    image = coordinator._cache_image = AsyncMock(
        side_effect=[UpdateFailed("429"), photo]
    )
    await coordinator._async_update_data()
    assert coordinator.recipes["a"].name == "Soup"
    assert coordinator.recipes["a"].local_image is None
    await coordinator._async_update_data()
    await coordinator._async_update_data()
    assert coordinator.recipes["a"].local_image == photo
    assert fetch.await_count == 4 and image.await_count == 2


@pytest.mark.parametrize(
    ("slot", "cutoff_hour"),
    [("Breakfast", 11), ("Lunch", 15), ("Snack", 18), ("Dinner", 21)],
)
def test_meal_visibility(coordinator, slot, cutoff_hour):
    cutoff = dt_util.now().replace(hour=cutoff_hour, minute=0, second=0, microsecond=0)
    coordinator.data["calendar"] = [
        {
            "slot": slot,
            "date": (cutoff.date() + timedelta(days=day)).isoformat(),
            "recipeId": f"dish-{day}",
        }
        for day in (0, 1)
    ]
    entry = coordinator.config_entry
    meal = sensor.NorishMealSensor(coordinator, entry, slot.lower())
    today = sensor.NorishMealSensor(coordinator, entry)
    week = sensor.NorishWeekPlannerSensor(coordinator, entry)
    for delta, count in ((-1, 1), (0, 0), (1, 0)):
        now = cutoff + timedelta(microseconds=delta)
        with patch.object(dt_util, "now", return_value=now):
            assert meal.extra_state_attributes["meal_count"] == count
            assert today.extra_state_attributes["meal_count"] == count
            days = week.extra_state_attributes["week_data"]
            assert days[0]["meal_count"] == count
            assert days[1]["meal_count"] == 1
            expected = "dish-0" if count else "dish-1"
            assert sensor.next_recipe_id(coordinator) == expected


def test_late_meal_does_not_wrap_to_morning(coordinator, monkeypatch):
    monkeypatch.setitem(sensor.MEAL_SLOT_TIMES, "DINNER", time(22))
    late = dt_util.now().replace(hour=23, minute=59, second=59, microsecond=999999)
    coordinator.data["calendar"] = [{"slot": "Dinner", "date": late.date().isoformat()}]
    entry = coordinator.config_entry
    meal = sensor.NorishMealSensor(coordinator, entry, "dinner")
    week = sensor.NorishWeekPlannerSensor(coordinator, entry)
    # Its cutoff is tomorrow at 01:00, not today at 01:00. At midnight
    # yesterday's entry drops out of both views by date, not by slot.
    for now, count in ((late, 1), (late + timedelta(microseconds=1), 0)):
        with patch.object(dt_util, "now", return_value=now):
            assert meal.extra_state_attributes["meal_count"] == count
            assert week.extra_state_attributes["total_meals"] == count


@pytest.fixture
def plan(coordinator, monkeypatch):
    recipe_id = str(uuid4())
    recipe = prepare_recipe({**SUMMARY, "id": recipe_id}, {**DETAIL, "id": recipe_id})
    coordinator.recipes = {recipe.id: recipe}
    registry = MagicMock()
    registry.async_get.return_value = MagicMock(
        disabled_by=None,
        platform="norish",
        config_entry_id="example",
        unique_id="example_shopping_unsorted",
    )
    monkeypatch.setattr(ws.er, "async_get", lambda _: registry)
    return MagicMock(), {
        "type": "norish/recipes/plan",
        "id": 7,
        "entity_id": "todo.renamed",
        "recipe_id": recipe_id,
        "revision": recipe.revision,
        "date": (dt_util.now().date() + timedelta(days=1)).isoformat(),
        "slot": "Dinner",
    }


def test_subscription_follows_visible_week_without_fetching(coordinator, plan):
    connection, msg = plan
    now = dt_util.now().replace(hour=11, minute=0, second=0, microsecond=0)
    today = now.date().isoformat()
    tomorrow = (now.date() + timedelta(days=1)).isoformat()
    events = coordinator.data["calendar"] = [
        {"date": today, "slot": "Breakfast", "recipeId": "past"},
        {"date": today, "slot": "Lunch", "itemType": "note", "title": "Out"},
        {"date": tomorrow, "slot": "Snack", "recipeId": "snack"},
        {"date": tomorrow, "slot": "Dinner", "recipeId": "first-dinner"},
        {"date": tomorrow, "slot": "Dinner", "recipeId": "second-dinner"},
        {"date": tomorrow, "type": "lunch", "recipeId": "lunch"},
        {"date": tomorrow, "slot": "Breakfast", "recipeId": msg["recipe_id"]},
    ]
    week = sensor.NorishWeekPlannerSensor(coordinator, coordinator.config_entry)
    coordinator._fetch_trpc_batch = AsyncMock()
    with (
        patch.object(dt_util, "now", return_value=now),
        patch.object(ws, "async_dispatcher_connect") as connect,
    ):
        ws.subscribe(
            coordinator.hass,
            connection,
            {"id": 9, "language": "en", "entity_id": msg["entity_id"]},
        )
        publish = connect.call_args.args[2]
        first = connection.send_event.call_args.args[1]
        assert first["next_recipe_id"] == msg["recipe_id"]
        assert "next_recipe_id" not in week.extra_state_attributes
        days = week.extra_state_attributes["week_data"]
        assert days[0]["meals"][0]["note"] == "Out"
        order = [meal["recipe_id"] for meal in days[1]["meals"]]
        assert order == [
            msg["recipe_id"],
            "lunch",
            "first-dinner",
            "second-dinner",
            "snack",
        ]
        for recipe_id in order:
            publish()
            event = connection.send_event.call_args.args[1]
            assert event == {**first, "next_recipe_id": recipe_id}
            events.remove(next(e for e in events if e.get("recipeId") == recipe_id))
        publish()
        assert "next_recipe_id" not in connection.send_event.call_args.args[1]
        assert connection.send_event.call_count == len(order) + 1
        events.append({"date": today, "slot": "Dinner", "recipeId": "private"})
        connection.user.permissions.check_entity.return_value = False
        publish()
        assert "next_recipe_id" not in connection.send_event.call_args.args[1]
    coordinator._fetch_trpc_batch.assert_not_awaited()


def test_planned_recipe_only_in_next_seven_days(coordinator):
    week = sensor.NorishWeekPlannerSensor(coordinator, coordinator.config_entry)
    now = dt_util.now()
    with patch.object(dt_util, "now", return_value=now):
        assert len(week.extra_state_attributes["week_data"]) == 7
        assert sensor.next_recipe_id(coordinator) is None
        events = coordinator.data["calendar"] = [
            {"date": (now.date() + timedelta(days=i)).isoformat(), "recipeId": str(i)}
            for i in (-1, 7, 6)
        ]
        assert sensor.next_recipe_id(coordinator) == "6"
        assert week.extra_state_attributes["week_data"][-1]["meal_count"] == 1
        events.pop()
        assert sensor.next_recipe_id(coordinator) is None
        assert week.extra_state_attributes["total_meals"] == 0


async def schedule(coordinator, connection, msg):
    valid = ws.plan_recipe._ws_schema(msg)
    await ws.plan_recipe.__wrapped__(coordinator.hass, connection, valid)


@pytest.mark.asyncio
@pytest.mark.parametrize("slot", ["Breakfast", "Lunch", "Dinner", "Snack"])
async def test_plan_and_single_core_refresh(coordinator, plan, slot):
    connection, msg = plan
    session = MagicMock()
    response = session.post.return_value.__aenter__.return_value
    response.status = 200

    def reply():
        body = json.loads(session.post.call_args.kwargs["data"])["0"]["json"]
        assert UUID(body["id"]).version == 4
        assert body == {
            "id": body["id"],
            "date": msg["date"],
            "slot": slot,
            "itemType": "recipe",
            "recipeId": msg["recipe_id"],
        }
        item = {**body, "version": 1}
        batch[0] = result([item.copy()])
        return [result({"id": body["id"], "item": item})]

    async def refresh_core():
        coordinator.data = await coordinator._async_update_data()

    response.json = AsyncMock(side_effect=reply)
    batch = core()
    fetch = coordinator._fetch_trpc_batch = AsyncMock(return_value=batch)
    refresh = coordinator.async_refresh = AsyncMock(side_effect=refresh_core)
    with patch.object(api, "async_get_clientsession", return_value=session):
        await schedule(coordinator, connection, {**msg, "slot": slot})
    session.post.assert_called_once()
    assert session.post.call_args.args[0].endswith(
        "/api/trpc/calendar.createItem?batch=1"
    )
    assert session.post.call_args.kwargs["allow_redirects"] is False
    refresh.assert_awaited_once()
    fetch.assert_awaited_once()
    assert [name for name, _ in fetch.await_args.args[0]] == [
        "calendar.listItems",
        "groceries.list",
    ]
    connection.send_error.assert_not_called()
    connection.send_result.assert_called_once_with(7, {"refreshed": True})

    week = sensor.NorishWeekPlannerSensor(coordinator, coordinator.config_entry)
    tomorrow = week.extra_state_attributes["week_data"][1]
    assert tomorrow["meals"][0]["recipe_id"] == msg["recipe_id"]
    assert tomorrow["meals"][0]["type"] == slot.upper()
    calendar = NorishCalendar(coordinator, coordinator.config_entry)
    calendar.hass = coordinator.hass
    calendar.hass.config.time_zone = "UTC"
    now = dt_util.now()
    events = await calendar.async_get_events(
        calendar.hass, now, now + timedelta(days=2)
    )
    assert [event.summary for event in events] == [f"{slot}: Soup"]


@pytest.mark.asyncio
async def test_plan_checks_access_recipe_date_and_slot(coordinator, plan):
    connection, msg = plan
    post = coordinator._post_trpc = AsyncMock()
    for change in (
        {"slot": "Lunch "},
        {"slot": "dinner"},
        {"date": None},
        {"title": "not a recipe"},
        {"id_override": str(uuid4())},
    ):
        with pytest.raises(ws.vol.Invalid):
            await schedule(coordinator, connection, {**msg, **change})
    for key in ("entity_id", "recipe_id", "revision", "date", "slot"):
        with pytest.raises(ws.vol.Invalid):
            await schedule(
                coordinator, connection, {k: v for k, v in msg.items() if k != key}
            )
    yesterday = (dt_util.now().date() - timedelta(days=1)).isoformat()
    for day in ("2099-02-29", "20991224", "2099-W06-1", "2099-01-01Z", yesterday):
        await schedule(coordinator, connection, {**msg, "date": day})
        assert connection.send_error.call_args.args[1] == "invalid_plan"
    for change in ({"revision": "old"}, {"recipe_id": str(uuid4())}):
        await schedule(coordinator, connection, {**msg, **change})
        assert connection.send_error.call_args.args[1] == "stale_recipe"
    for policy in ("read", "control"):
        connection.user.permissions.check_entity.side_effect = (
            lambda _, p, allowed=policy: p == allowed
        )
        await schedule(coordinator, connection, msg)
        assert connection.send_error.call_args.args[1] == "invalid_target"
    connection.send_result.assert_not_called()
    post.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reply",
    [
        None,
        [{"error": {"json": {"message": "forbidden"}}}],
        [result({"success": True})],
        [result({"id": "wrong", "item": {}})],
        TimeoutError(),
        UpdateFailed("429"),
        ValueError("Malformed JSON"),
    ],
)
async def test_plan_does_not_repeat_uncertain_writes(coordinator, plan, reply):
    connection, msg = plan
    post = coordinator._post_trpc = AsyncMock(side_effect=[reply])
    refresh = coordinator.async_refresh = AsyncMock()
    await schedule(coordinator, connection, msg)
    post.assert_awaited_once()
    refresh.assert_not_awaited()
    connection.send_result.assert_not_called()
    assert connection.send_error.call_args.args[1] == "plan_failed"
    assert not coordinator._planning


@pytest.mark.asyncio
async def test_plan_in_flight_and_failed_refresh(coordinator, plan):
    connection, msg = plan
    release = asyncio.Event()
    started = asyncio.Event()

    async def create(procedure, payload):
        started.set()
        await release.wait()
        return [result({"id": payload["id"], "item": payload})]

    post = coordinator._post_trpc = AsyncMock(side_effect=create)
    refresh = coordinator.async_refresh = AsyncMock(side_effect=UpdateFailed("offline"))
    first = asyncio.create_task(schedule(coordinator, connection, msg))
    await asyncio.wait_for(started.wait(), timeout=1)
    await schedule(coordinator, connection, {**msg, "id": 8})
    assert connection.send_error.call_args.args[:2] == (8, "plan_failed")
    release.set()
    await first
    post.assert_awaited_once()
    refresh.assert_awaited_once()
    connection.send_result.assert_called_once_with(7, {"refreshed": False})
    assert not coordinator._force_refresh and not coordinator._planning


@pytest.mark.asyncio
async def test_module_registration(coordinator):
    hass = coordinator.hass
    hass.http.async_register_static_paths = AsyncMock()
    with patch.object(norish.frontend, "add_extra_js_url") as register:
        assert await norish.async_setup(hass, {})
        static = hass.http.async_register_static_paths.await_args.args[0][0]
        assert Path(static.path).is_file()
        assert register.call_args.args[1].startswith(
            "/norish/norish-recipes-card.js?v="
        )
        assert set(hass.data["websocket_api"]) == {
            "norish/recipes/add",
            "norish/recipes/plan",
            "norish/recipes/subscribe",
            "norish/recipes/import",
            "norish/recipes/import_retry",
            "norish/recipes/import_discard",
        }


@pytest.fixture
def imports(coordinator, monkeypatch):
    """Use the real queue and tRPC encoding but no network or live HA."""
    monkeypatch.setattr(jobs, "MIN_POLL_INTERVAL", 0)
    monkeypatch.setattr(jobs, "async_dispatcher_send", MagicMock())
    coordinator.config_entry.async_create_background_task.side_effect = (
        lambda hass, coro, name, **kwargs: asyncio.create_task(coro)
    )
    session = MagicMock()
    monkeypatch.setattr(jobs, "async_get_clientsession", lambda _: session)
    replies = []

    def request(method, url, **kwargs):
        reply = replies.pop(0)
        context = MagicMock()
        if isinstance(reply, BaseException):
            context.__aenter__.side_effect = reply
        else:
            response = context.__aenter__.return_value
            response.status, batch = (
                reply if isinstance(reply, tuple) else (200, [result(reply)])
            )
            response.headers = {"Retry-After": "120"}
            response.json = AsyncMock(return_value=batch)
        return context

    session.request.side_effect = request
    return coordinator.imports, session.request, replies


LINK = "https://www.example.invalid/dinner?private=never-echo"
QUEUED = {"status": "queued", "recipeId": "job"}
DONE = {"status": "completed", "recipe": {"id": "a"}}


@pytest.mark.parametrize(
    "bad",
    [
        "file:///etc",
        "javascript:alert(1)",
        "data:,hi",
        "ftp://site.invalid",
        "https:///",
        "https://name:password@site.invalid",
        "https://[",
        "http://x:70000",
        "https://x/\n",
        "https://x\\@site.invalid",
        "https://x/" + "a" * 2048,
    ],
)
def test_invalid_import_url(imports, bad):
    queue, request, _ = imports
    assert queue.start([bad], False) == "invalid_url"
    assert queue.snapshot() == []
    request.assert_not_called()


@pytest.mark.asyncio
async def test_import_commands_and_subscription(coordinator, plan, imports):
    queue, request, replies = imports
    connection, msg = plan
    hass = coordinator.hass
    command = {
        "id": 12,
        "entity_id": msg["entity_id"],
        "urls": [LINK, LINK],
        "force_ai": True,
    }
    replies.extend([QUEUED, {"status": "waiting"}, {"status": "active"}, DONE, DETAIL])
    subscribers = []
    jobs.async_dispatcher_send.side_effect = lambda *_: [fn() for fn in subscribers]
    with patch.object(ws, "async_dispatcher_connect") as connect:
        for lang in ("en", "de"):
            ws.subscribe(
                hass,
                connection,
                {
                    "id": len(subscribers) + 1,
                    "language": lang,
                    "entity_id": msg["entity_id"],
                },
            )
            subscribers.append(connect.call_args.args[2])
        connection.user.permissions.check_entity.side_effect = lambda _, policy: (
            policy == "read"
        )
        for action in (ws.import_recipes, ws.retry_import, ws.discard_import):
            action(hass, connection, command)
            connection.send_error.assert_called_with(
                12, "invalid_target", "No accessible Norish shopping list."
            )
        assert queue.snapshot() == []
        connection.user.permissions.check_entity.side_effect = None
        ws.import_recipes(hass, connection, command)
        connection.send_result.assert_called_with(12)
        (job,) = queue.snapshot()
        assert job["site"] == "example.invalid" and not job["error"]
        assert connection.send_event.call_args.args[1]["imports"] == [job]
        assert queue.start([LINK], False) == "import_duplicate"
        assert not queue.change(job["id"], retry=False)
        assert (
            api.NorishCoordinator(
                hass, coordinator.config_entry, "https://example.invalid", ""
            ).imports.snapshot()
            == []
        )
        await queue._task
        assert not replies and not queue.snapshot()
        assert coordinator.recipes["a"].name == "Soup"
        assert "imports" not in coordinator.data
        assert "never-echo" not in str(connection.send_event.call_args_list)
        assert connection.send_event.call_count == 6
        for call in connection.send_event.call_args_list[-2:]:
            event = call.args[1]
            assert event["import_result"] == {
                "recipe_id": "a",
                "id": job["id"],
                "exists": False,
            }
            assert event["recipes"][0]["id"] == "a"
        subscribers[0]()
        assert connection.send_event.call_count == 6
        ws.subscribe(
            hass, connection, {"id": 3, "language": "en", "entity_id": msg["entity_id"]}
        )
        assert "import_result" not in connection.send_event.call_args.args[1]
    assert [c.args[0] for c in request.call_args_list] == [
        "POST",
        "GET",
        "GET",
        "GET",
        "GET",
    ]
    first, status, *_, detail = request.call_args_list
    assert first.kwargs["json"] == {"0": {"json": {"url": LINK, "forceAI": True}}}
    assert first.args[1].endswith("recipes.importFromUrl?batch=1")
    assert status.args[1].endswith("recipes.importStatus?batch=1")
    assert json.loads(status.kwargs["params"]["input"])["0"]["json"] == {
        "recipeId": "job",
        "wait": jobs.STATUS_WAIT,
    }
    assert 0 < jobs.STATUS_WAIT < status.kwargs["timeout"].total
    assert detail.args[1].endswith("recipes.get?batch=1")
    assert json.loads(detail.kwargs["params"]["input"])["0"]["json"] == {"id": "a"}
    assert all(c.kwargs["allow_redirects"] is False for c in request.call_args_list)


@pytest.mark.asyncio
async def test_import_serial_errors_and_retry(coordinator, plan, imports, caplog):
    queue, request, replies = imports
    connection, msg = plan

    def rpc_error(code, message):
        return [
            {"error": {"json": {"data": {"code": code}, "message": message + LINK}}}
        ]

    replies.extend(
        [
            (200, rpc_error("CONFLICT", "duplicate")),
            (412, rpc_error("PRECONDITION_FAILED", "Video import is disabled")),
            (200, rpc_error("PRECONDITION_FAILED", "AI is not configured")),
            QUEUED,
            {"status": "failed", "error": "No recipe found " + LINK},
            QUEUED,
            {"status": "failed", "error": "Failed to fetch " + LINK},
            QUEUED,
            {"status": "failed", "error": "timed out " + LINK},
            QUEUED,
            {"status": "failed", "error": LINK},
            {"status": "exists", "recipeId": msg["recipe_id"]},
        ]
    )
    assert queue.start([LINK] * 11, False) == "import_limit"
    assert queue.start(["bad link", *[LINK + str(i) for i in range(8)]], False) is None
    assert queue.start([LINK, LINK + "x"], False) == "import_limit"
    await queue._task
    assert not replies
    assert [j["error"] for j in queue.snapshot()] == [
        "invalid_url",
        "conflict",
        "video_disabled",
        "ai_disabled",
        "no_recipe",
        "unreachable",
        "timeout",
        "failed",
    ]
    assert (
        queue.last_result["exists"]
        and queue.last_result["recipe_id"] == msg["recipe_id"]
    )
    assert "never-echo" not in caplog.text + str(queue.snapshot())
    job = queue.snapshot()[-1]
    command = {"id": 10, "entity_id": msg["entity_id"], "job_id": job["id"]}
    replies.extend([QUEUED, {"status": "failed", "error": "No recipe"}])
    ws.retry_import(coordinator.hass, connection, command)
    assert not queue.change(job["id"], retry=True)
    await queue._task
    assert request.call_args_list[-2].kwargs["json"]["0"]["json"] == {
        "url": LINK + "6",
        "forceAI": False,
    }
    assert queue.snapshot()[-1]["error"] == "no_recipe"
    ws.discard_import(coordinator.hass, connection, command)
    assert len(queue.snapshot()) == 7
    ws.retry_import(coordinator.hass, connection, command)
    assert connection.send_error.call_args.args[1] == "invalid_job"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reply",
    [
        TimeoutError(),
        (502, []),
        (200, []),
        {"status": "queued"},
        {"recipeId": "bad", "status": "maybe"},
    ],
)
async def test_ambiguous_import_never_resubmitted(imports, reply):
    queue, request, replies = imports
    replies.append(reply)
    queue.start([LINK], False)
    await queue._task
    (job,) = queue.snapshot()
    assert job["error"] == "uncertain" and not job["retryable"]
    assert not queue.change(job["id"], retry=True)
    assert queue.change(job["id"], retry=False)
    request.assert_called_once()


@pytest.mark.asyncio
async def test_import_cooldown_and_read_only_retries(coordinator, imports):
    queue, request, replies = imports
    replies.extend([QUEUED, (429, []), (404, []), DONE, (500, []), DETAIL])
    queue.start([LINK, LINK + "b"], False)
    await queue._task
    first, other = queue.snapshot()
    assert first["error"] == other["error"] == "rate_limit"
    assert coordinator._cooldown_active() and request.call_count == 2
    coordinator._cooldown_until = None
    for error in ("not_found", "refresh_failed", None):
        assert queue.change(first["id"], retry=True)
        await queue._task
        if error:
            assert queue.snapshot()[0]["error"] == error
    assert queue.snapshot() == [other]
    assert [c.args[0] for c in request.call_args_list] == [
        "POST",
        "GET",
        "GET",
        "GET",
        "GET",
        "GET",
    ]
    assert "a" in coordinator.recipes


@pytest.mark.asyncio
async def test_full_import_detail_survives_older_poll(coordinator, imports):
    """An in-flight empty recipes.list must not remove the just-imported recipe."""
    queue, request, replies = imports
    entered, finish = asyncio.Event(), asyncio.Event()

    async def poll(_calls):
        entered.set()
        await finish.wait()
        return core(page())

    coordinator._fetch_trpc_batch = poll
    coordinator._cache_image = AsyncMock(side_effect=TimeoutError())
    ongoing = asyncio.create_task(coordinator._async_update_data())
    await entered.wait()
    replies.extend([QUEUED, {"status": "completed", "recipe": {**DETAIL, **SUMMARY}}])
    queue.start([LINK], False)
    await asyncio.sleep(0)
    finish.set()
    await asyncio.gather(ongoing, queue._task)
    assert request.call_count == 2  # no redundant recipes.get or full poll
    assert queue.snapshot() == []
    assert coordinator.recipes["a"].name == "Soup"
    assert coordinator._pending_images == {"a"}


@pytest.mark.asyncio
async def test_import_respects_existing_cooldown(coordinator, imports):
    queue, request, _ = imports
    coordinator._cooldown_until = dt_util.utcnow() + timedelta(minutes=5)
    queue.start([LINK], False)
    await queue._task
    request.assert_not_called()
    assert queue.snapshot()[0]["error"] == "rate_limit"


@pytest.mark.asyncio
async def test_import_deadline_and_unload(coordinator, imports, monkeypatch):
    queue, request, replies = imports
    monkeypatch.setattr(jobs, "IMPORT_TIMEOUT", 0.05)
    monkeypatch.setattr(jobs, "MIN_POLL_INTERVAL", 10)
    replies.extend([QUEUED, {"status": "active"}, {"status": "waiting"}])
    queue.start([LINK], False)
    await queue._task
    (job,) = queue.snapshot()
    assert job["error"] == "timeout"
    monkeypatch.setattr(jobs, "IMPORT_TIMEOUT", 300)
    assert queue.change(job["id"], retry=True)
    await asyncio.sleep(0)
    assert not replies and request.call_args.args[0] == "GET"
    hass = coordinator.hass
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    with patch.object(norish, "notify_cards"):
        assert await norish.async_unload_entry(hass, coordinator.config_entry)
    assert queue._task.cancelled() and queue.snapshot() == []
    assert not hass.data["norish"]
