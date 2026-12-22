"""Sensor platform for Norish meal planning - Norish v0.16+ API."""
from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import NorishCoordinator

_LOGGER = logging.getLogger(__name__)

# Default meal times used to determine when a slot is "over".
MEAL_SLOT_TIMES: dict[str, time] = {
    "BREAKFAST": time(8, 0),
    "LUNCH": time(12, 0),
    "SNACK": time(15, 0),
    "DINNER": time(18, 0),
}
MEAL_HIDE_AFTER = timedelta(hours=3)
# Display order, not chronological order: dinner precedes snacks.
MEAL_ORDER = {"BREAKFAST": 0, "LUNCH": 1, "DINNER": 2, "SNACK": 3}


def _meal_type(event: dict[str, Any]) -> str:
    slot = event.get("slot") or event.get("type") or "meal"
    return slot.upper() if isinstance(slot, str) else "MEAL"


def _is_meal_past(meal_type: str, now: datetime | None = None) -> bool:
    """Return True at or after today's slot time plus the visibility window.

    Uses now.replace() to stay in the same timezone as HA's current time,
    avoiding any pytz/zoneinfo localization issues.
    """
    try:
        slot_time = MEAL_SLOT_TIMES.get(meal_type.upper())
        if slot_time is None:
            return False  # Unknown slot → always show
        now = now or dt_util.now()
        # Build cutoff in the same timezone as 'now' – replace is safe for all tz backends
        cutoff = now.replace(
            hour=slot_time.hour,
            minute=slot_time.minute,
            second=0,
            microsecond=0,
        ) + MEAL_HIDE_AFTER
        return now >= cutoff
    except Exception:  # noqa: BLE001
        return False  # On any error, default to showing the meal


def _week_days(
    coordinator: NorishCoordinator,
) -> Iterator[tuple[date, list[tuple[str, dict[str, Any]]]]]:
    """Yield the same visible, ordered slots to the planner and recipe card."""
    now = dt_util.now()
    events = (coordinator.data or {}).get("calendar") or []
    for offset in range(7):
        day = now.date() + timedelta(days=offset)
        key = day.isoformat()
        meals = []
        for event in events:
            if event.get("date") != key:
                continue
            slot = _meal_type(event)
            if offset == 0 and _is_meal_past(slot, now):
                continue
            meals.append((slot, event))
        meals.sort(key=lambda meal: MEAL_ORDER.get(meal[0], 99))
        yield day, meals


def next_recipe_id(coordinator: NorishCoordinator) -> str | None:
    """Return the first planned dish, skipping notes, even before recipes load."""
    for _, meals in _week_days(coordinator):
        for _, event in meals:
            if recipe_id := event.get("recipeId"):
                return recipe_id
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Norish sensor entities."""
    coordinator: NorishCoordinator = hass.data[DOMAIN][entry.entry_id]

    sensors: list[SensorEntity] = [
        NorishMealSensor(coordinator, entry, "all"),
        NorishMealSensor(coordinator, entry, "breakfast"),
        NorishMealSensor(coordinator, entry, "lunch"),
        NorishMealSensor(coordinator, entry, "dinner"),
        NorishMealSensor(coordinator, entry, "snack"),
        NorishWeekPlannerSensor(coordinator, entry),
    ]

    async_add_entities(sensors)


class NorishMealSensor(CoordinatorEntity, SensorEntity):
    """Sensor for Norish meals."""

    def __init__(
        self,
        coordinator: NorishCoordinator,
        entry: ConfigEntry,
        meal_type: str = "all",
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._entry = entry
        self._meal_type = meal_type.upper()

        type_names: dict[str, str] = {
            "ALL": "Norish Meals Today",
            "BREAKFAST": "Norish Breakfast",
            "LUNCH": "Norish Lunch",
            "DINNER": "Norish Dinner",
            "SNACK": "Norish Snack",
        }

        self._attr_name = type_names.get(self._meal_type, "Norish Meal")
        self._attr_unique_id = f"{entry.entry_id}_meal_{meal_type}"
        self._attr_icon = "mdi:chef-hat"

    def _get_base_url(self) -> str:
        """Return the Norish base URL."""
        return self.coordinator.base_url

    @property
    def native_value(self) -> str:
        """Return the state of the sensor."""
        meals = self._get_filtered_meals()
        if not meals:
            return "No plan"
        if len(meals) == 1:
            return meals[0]["name"]
        return f"{len(meals)} meals"

    @property
    def entity_picture(self) -> str | None:
        """Return the entity picture."""
        meals = self._get_filtered_meals()
        if not meals:
            return None
        return meals[0].get("image")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes."""
        meals = self._get_filtered_meals()

        attributes: dict[str, Any] = {
            "meal_count": len(meals),
            "meals": [f"{m['type']}: {m['name']}" for m in meals],
            "raw_data": meals,
        }

        if meals:
            first = meals[0]
            if first.get("image"):
                attributes["image_url"] = first["image"]
            if first.get("recipe_id"):
                attributes["recipe_id"] = first["recipe_id"]
            if first.get("note"):
                attributes["note"] = first["note"]
            if first.get("calories") is not None:
                attributes["calories"] = first["calories"]
            if first.get("servings") is not None:
                attributes["servings"] = first["servings"]

        return attributes

    def _get_filtered_meals(self) -> list[dict[str, Any]]:
        """Get today's meals filtered by type."""
        all_meals = self._get_todays_meals()
        if self._meal_type == "ALL":
            return all_meals
        return [m for m in all_meals if m["type"].upper() == self._meal_type]

    def _get_todays_meals(self) -> list[dict[str, Any]]:
        """Return today's meals from coordinator data."""
        filtered: list[dict[str, Any]] = []

        if not self.coordinator.data:
            return filtered

        events: list[dict[str, Any]] = self.coordinator.data.get("calendar", [])
        now = dt_util.now()
        today_str = now.date().isoformat()
        base_url = self._get_base_url()

        for event in events:
            event_date = event.get("date", "")
            if event_date != today_str:
                continue

            recipe_details: dict[str, Any] = event.get("_recipe") or {}
            item_type: str = event.get("itemType") or "recipe"
            note_title: str = event.get("title") or ""
            name: str = (
                recipe_details.get("name")
                or event.get("recipeName")
                or note_title
                or "Meal"
            )

            meal_type = _meal_type(event)
            if _is_meal_past(meal_type, now):
                continue

            recipe_id: str | None = event.get("recipeId")

            # Prefer locally cached image, then remote, then fallback URL
            image_url: str | None = event.get("_local_image")
            if not image_url:
                image_url = (
                    recipe_details.get("image")
                    or recipe_details.get("imageUrl")
                    or event.get("recipeImage")
                )
                if image_url and image_url.startswith("/") and base_url:
                    image_url = f"{base_url}{image_url}"
                elif not image_url and recipe_id and base_url:
                    image_url = f"{base_url}/api/recipes/{recipe_id}/image"

            filtered.append(
                {
                    "name": name,
                    "type": meal_type.capitalize(),
                    "recipe_id": recipe_id,
                    "image": image_url,
                    "note": note_title if item_type == "note" else "",
                    "item_type": item_type,
                    "calories": event.get("calories"),
                    "servings": event.get("servings"),
                }
            )

        return filtered


class NorishWeekPlannerSensor(CoordinatorEntity, SensorEntity):
    """Sensor providing a 7-day meal plan overview."""

    def __init__(
        self,
        coordinator: NorishCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the week planner sensor."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_name = "Norish Week Planner"
        self._attr_unique_id = f"{entry.entry_id}_week_planner"
        self._attr_icon = "mdi:calendar-week"

    def _get_base_url(self) -> str:
        """Return the Norish base URL."""
        return self.coordinator.base_url

    @property
    def native_value(self) -> str:
        """Return the state of the sensor."""
        week_data = self._get_week_data()
        days_with_meals = sum(1 for day in week_data if day.get("meals"))

        if days_with_meals == 0:
            return "No meals planned"
        if days_with_meals == 7:
            return "Full week planned"
        return f"{days_with_meals} days planned"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes."""
        week_data = self._get_week_data()

        attributes: dict[str, Any] = {
            "week_data": week_data,
            "days_planned": sum(1 for day in week_data if day.get("meals")),
            "total_meals": sum(len(day.get("meals", [])) for day in week_data),
        }

        for day_data in week_data:
            day_key = day_data.get("weekday_short", "xx").lower()
            attributes[day_key] = day_data

        return attributes

    def _get_week_data(self) -> list[dict[str, Any]]:
        """Return meal data for the next 7 days."""
        base_url = self._get_base_url()

        weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        weekday_short = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
        week_data: list[dict[str, Any]] = []

        for day_offset, (current_date, meals) in enumerate(_week_days(self.coordinator)):
            current_date_str = current_date.isoformat()
            weekday_index = current_date.weekday()
            day_meals: list[dict[str, Any]] = []

            for meal_type, event in meals:
                recipe_details: dict[str, Any] = event.get("_recipe") or {}
                item_type: str = event.get("itemType") or "recipe"
                note_title: str = event.get("title") or ""
                name: str = (
                    recipe_details.get("name")
                    or event.get("recipeName")
                    or note_title
                    or "Meal"
                )

                recipe_id: str | None = event.get("recipeId")

                image_url: str | None = event.get("_local_image")
                if not image_url:
                    image_url = (
                        recipe_details.get("image")
                        or recipe_details.get("imageUrl")
                        or event.get("recipeImage")
                    )
                    if image_url and image_url.startswith("/") and base_url:
                        image_url = f"{base_url}{image_url}"
                    elif not image_url and recipe_id and base_url:
                        image_url = f"{base_url}/api/recipes/{recipe_id}/image"

                day_meals.append(
                    {
                        "name": name,
                        "type": meal_type,
                        "recipe_id": recipe_id,
                        "image": image_url,
                        "note": note_title if item_type == "note" else "",
                        "item_type": item_type,
                        "calories": event.get("calories"),
                        "servings": event.get("servings"),
                    }
                )

            week_data.append(
                {
                    "date": current_date_str,
                    "date_formatted": current_date.strftime("%d.%m."),
                    "weekday": weekday_names[weekday_index],
                    "weekday_short": weekday_short[weekday_index],
                    "is_today": day_offset == 0,
                    "is_weekend": weekday_index >= 5,
                    "meals": day_meals,
                    "meal_count": len(day_meals),
                    "has_meals": len(day_meals) > 0,
                }
            )

        return week_data
