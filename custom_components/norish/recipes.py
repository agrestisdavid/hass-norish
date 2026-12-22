"""Small, in-memory recipe projections shared by the card and shopping lists."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Norish stores canonical unit IDs, not the labels shown in its UI.
_UNITS = {
    "milligram": "mg",
    "gram": "g",
    "kilogram": "kg",
    "milliliter": "ml",
    "centiliter": "cl",
    "deciliter": "dl",
    "liter": "l",
    "ounce": "oz",
    "fluid_ounce": "fl oz",
    "pound": "lb",
    "gallon": "gal",
    "quart": "qt",
    "pint": "pt",
    "centimeter": "cm",
    "millimeter": "mm",
}
_LOCAL_UNITS = {
    "tablespoon": ("EL", "tbsp"),
    "teaspoon": ("TL", "tsp"),
    "pack": ("Pkg.", "pkg"),
    "package": ("Pkg.", "pkg"),
    "piece": ("Stk.", "pc"),
    "pinch": ("Prise", "pinch"),
    "cup": ("Tasse", "cup"),
    "can": ("Dose", "can"),
    "clove": ("Zehe", "clove"),
    "bunch": ("Bund", "bunch"),
    "slice": ("Scheibe", "slice"),
    "dash": ("Spritzer", "dash"),
    "handful": ("Handvoll", "handful"),
    "stick": ("Stange", "stick"),
}


def quantity(amount: float | None, unit: str | None, language: str) -> str:
    """Format the display quantity without changing the amount sent to Norish."""
    german = language.startswith("de")
    number = "" if amount is None else str(amount).removesuffix(".0")
    if german:
        number = number.replace(".", ",")
    label = unit or ""
    if label in _LOCAL_UNITS:
        label = _LOCAL_UNITS[label][0 if german else 1]
    else:
        label = _UNITS.get(label, label)
    return f"{number} {label}".strip()


def revision(summary: dict[str, Any]) -> str:
    """Either a timestamp or a version change invalidates a recipe."""
    return f"{summary.get('version')}:{summary.get('updatedAt')}"


@dataclass(frozen=True)
class Ingredient:
    """A recipe line in the original measurement system."""

    name: str
    amount: float | None
    unit: str | None
    heading: bool

    def as_card(self, language: str) -> dict[str, str]:
        if self.heading:
            return {"heading": self.name}
        return {
            "name": self.name,
            "quantity": quantity(self.amount, self.unit, language),
        }


@dataclass(frozen=True)
class Recipe:
    """The card needs instructions, but not personal Norish metadata."""

    id: str
    revision: str
    name: str
    minutes: int | None
    servings: int | None
    color: str | None
    ingredients: list[Ingredient]
    description: str
    steps: list[dict[str, str]]
    image: str | None
    video: str | None
    local_image: str | None

    def as_card(self, language: str) -> dict[str, Any]:
        """Only expose local image URLs, never the upstream location or credentials."""
        return {
            "id": self.id,
            "revision": self.revision,
            "name": self.name,
            "min": self.minutes,
            "servings": self.servings,
            "color": self.color,
            "img": self.local_image,
            "description": self.description,
            "steps": self.steps,
            "ingredients": [line.as_card(language) for line in self.ingredients],
        }


def _cooking_steps(detail: dict) -> list[dict[str, str]]:
    """Match Norish cooking mode: a heading applies until the next heading."""
    rows = [
        row
        for row in detail.get("steps") or []
        if isinstance(row, dict)
        and row.get("systemUsed") == detail.get("systemUsed")
        and isinstance(row.get("step"), str)
        and isinstance(row.get("order"), int)
    ]
    steps = []
    heading = ""
    for row in sorted(rows, key=lambda row: row["order"]):
        text = row["step"].strip()
        if text.startswith("#"):
            heading = text.lstrip("#").strip()
        elif text:
            steps.append({"text": text, "heading": heading})
    return steps


def prepare_recipe(summary: dict, detail: dict) -> Recipe:
    """Select one measurement system and preserve the order of section headings."""
    if detail.get("id") != summary["id"] or not isinstance(
        detail.get("recipeIngredients"), list
    ):
        raise ValueError("Invalid recipe detail")
    lines = []
    for row in sorted(detail["recipeIngredients"], key=lambda row: row["order"]):
        if row.get("systemUsed") != detail.get("systemUsed"):
            continue
        name = (row.get("ingredientName") or "").strip()
        heading = name.startswith("#")
        if name := name.lstrip("#").strip():
            lines.append(Ingredient(name, row.get("amount"), row.get("unit"), heading))

    images = detail.get("images") or []
    image = (
        min(images, key=lambda item: item.get("order", 0)).get("image")
        if images
        else None
    )
    return Recipe(
        id=summary["id"],
        revision=revision(summary),
        name=detail["name"],
        minutes=detail.get("totalMinutes"),
        servings=detail.get("servings"),
        color=detail.get("dishColor"),
        ingredients=lines,
        description=(detail.get("description") or "").strip(),
        steps=_cooking_steps(detail),
        image=summary.get("image")
        or image
        or detail.get("image")
        or detail.get("imageUrl"),
        video=detail.get("video") or detail.get("videoUrl"),
        local_image=None,
    )
