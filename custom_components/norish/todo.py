"""Todo platform for Norish shopping list.

Creates one TodoListEntity per store (+ one for unsorted items).
Add, rename, check/uncheck, reorder and delete are synced back to the Norish API.
"""
from __future__ import annotations

import re

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NorishCoordinator
from .recipes import quantity

_UNSORTED_NAME = "Unsorted"


def shopping_unique_id(entry_id: str, store_name: str | None = None) -> str:
    """Preserve the original registry identities, including renamed entities."""
    slug = (
        "unsorted"
        if store_name is None
        else re.sub(r"[^a-z0-9]+", "_", store_name.lower()).strip("_")
    )
    return f"{entry_id}_shopping_{slug}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Norish todo lists — one per store + one for unsorted items."""
    coordinator: NorishCoordinator = hass.data[DOMAIN][entry.entry_id]

    # Build the initial set of entities from coordinator data
    entities = _build_entities(coordinator, entry)
    async_add_entities(entities)

    # When coordinator data updates (new stores added), add new entities
    known_store_ids: set[str | None] = {e.store_id for e in entities}

    def _on_coordinator_update() -> None:
        """Add new store entities discovered after initial setup."""
        new_entities = [
            e
            for e in _build_entities(coordinator, entry)
            if e.store_id not in known_store_ids
        ]
        if new_entities:
            for e in new_entities:
                known_store_ids.add(e.store_id)
            async_add_entities(new_entities)

    entry.async_on_unload(
        coordinator.async_add_listener(_on_coordinator_update)
    )


def _build_entities(
    coordinator: NorishCoordinator,
    entry: ConfigEntry,
) -> list[NorishStoreList]:
    """Build one entity per store from current coordinator data."""
    stores: dict[str, str] = coordinator.data.get("stores", {}) if coordinator.data else {}

    entities: list[NorishStoreList] = []

    # Always include the "Unsorted" list (items with storeId = None)
    entities.append(NorishStoreList(coordinator, entry, store_id=None, store_name=_UNSORTED_NAME))

    # One entity per known store
    for store_id, store_name in stores.items():
        entities.append(NorishStoreList(coordinator, entry, store_id=store_id, store_name=store_name))

    return entities


def _grocery_to_todo_item(grocery: dict, language: str) -> TodoItem:
    """Convert a Norish grocery dict to a HA TodoItem."""
    item_id: str = grocery.get("id", "")
    name: str = grocery.get("name") or grocery.get("ingredient") or "Unknown"
    is_done: bool = (
        grocery.get("isDone", False)
        or grocery.get("checked", False)
        or grocery.get("completed", False)
    )
    amount = quantity(grocery.get("amount"), grocery.get("unit"), language)
    summary = f"{amount} {name}".strip()

    return TodoItem(
        uid=item_id,
        summary=summary,
        status=TodoItemStatus.COMPLETED if is_done else TodoItemStatus.NEEDS_ACTION,
    )


class NorishStoreList(CoordinatorEntity, TodoListEntity):
    """One Norish shopping list per store.

    store_id=None  → "Unsorted" (items with no store assigned)
    store_id=<id>  → items assigned to that store
    """

    def __init__(
        self,
        coordinator: NorishCoordinator,
        entry: ConfigEntry,
        store_id: str | None,
        store_name: str,
    ) -> None:
        """Initialize the store list entity."""
        super().__init__(coordinator)
        self._entry = entry
        self.store_id = store_id
        self._store_name = store_name

        self._attr_name = f"Norish {store_name}"
        self._attr_unique_id = shopping_unique_id(
            entry.entry_id, None if store_id is None else store_name
        )

        self._attr_supported_features = (
            TodoListEntityFeature.CREATE_TODO_ITEM
            | TodoListEntityFeature.UPDATE_TODO_ITEM
            | TodoListEntityFeature.DELETE_TODO_ITEM
            | TodoListEntityFeature.MOVE_TODO_ITEM
        )

    @property
    def todo_items(self) -> list[TodoItem]:
        """Return items for this store (or unsorted items if store_id is None)."""
        if not self.coordinator.data:
            return []

        groceries: list[dict] = self.coordinator.data.get("groceries", [])

        if self.store_id is None:
            # Unsorted: items with no store assigned
            filtered = [g for g in groceries if not g.get("storeId")]
        else:
            filtered = [g for g in groceries if g.get("storeId") == self.store_id]

        filtered.sort(key=lambda item: item.get("sortOrder", 0))
        language = self.coordinator.hass.config.language
        return [_grocery_to_todo_item(g, language) for g in filtered]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Create an item; the coordinator raises HomeAssistantError on rejection."""
        if not item.summary:
            raise HomeAssistantError("A grocery name is required.")
        await self.coordinator.async_create_grocery(item.summary, self.store_id)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Rename and/or toggle an item in this store."""
        current = next((t for t in self.todo_items if t.uid == item.uid), None)
        if current is None or not item.uid:
            raise HomeAssistantError("Grocery not found in this list.")
        if item.summary is not None and item.summary != current.summary:
            if not item.summary.strip():
                raise HomeAssistantError("A grocery name is required.")
            await self.coordinator.async_rename_grocery(item.uid, item.summary)
        if item.status is not None and item.status != current.status:
            await self.coordinator.async_toggle_grocery(
                item.uid, item.status == TodoItemStatus.COMPLETED
            )

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Delete only items present in this store."""
        if not set(uids).issubset({item.uid for item in self.todo_items}):
            raise HomeAssistantError("Grocery not found in this list.")
        if uids:
            await self.coordinator.async_delete_groceries(uids)

    async def async_move_todo_item(
        self, uid: str, previous_uid: str | None = None
    ) -> None:
        """Place uid after previous_uid, or at the front when it is omitted."""
        ids = [item.uid for item in self.todo_items if item.uid]
        if uid not in ids or (previous_uid is not None and previous_uid not in ids):
            raise HomeAssistantError("Grocery not found in this list.")
        if previous_uid == uid:
            return
        ids.remove(uid)
        index = 0 if previous_uid is None else ids.index(previous_uid) + 1
        ids.insert(index, uid)
        await self.coordinator.async_reorder_groceries(ids)
