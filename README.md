# Norish Home Assistant Integration

[![Version](https://img.shields.io/github/v/release/Caps3n/hass-norish?label=version&color=blue)](https://github.com/Caps3n/hass-norish/releases)
[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![HA Version](https://img.shields.io/badge/Home%20Assistant-2024.11%2B-blue.svg)](https://www.home-assistant.io/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Validate](https://github.com/Caps3n/hass-norish/actions/workflows/validate.yaml/badge.svg)](https://github.com/Caps3n/hass-norish/actions/workflows/validate.yaml)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-caps3n-FFDD00?style=flat&logo=buy-me-a-coffee&logoColor=black)](https://www.buymeacoffee.com/caps3n)

A full-featured Home Assistant integration for [Norish](https://github.com/norish-recipes/norish) — the open-source recipe and meal planning app.

> Connects your Norish instance to Home Assistant, giving you meal sensors, a shopping list, a calendar, recipe images, and video support — all in one integration.

**Requirements:** Home Assistant **2024.11** or newer · a Norish instance (tested against Norish **v0.25**) · a Norish API key.

---

## ✨ Features

### 🍳 Meal Sensors
- **6 sensors**: All meals today, Breakfast, Lunch, Dinner, Snack, Week Planner
- Automatic **recipe image** display via `entity_picture`
- **Video support** — autoplay, loop, muted (just like in the Norish app)
- Attributes include recipe name, type, image URL, recipe ID, **calories and servings**
- **Calendar notes** (e.g. "Dinner at Marlies'") appear as meals with the note text as their name

### 📅 Week Planner Sensor
- 7-day overview of all planned meals
- Per-day attributes: `mo`, `tu`, `we`, `th`, `fr`, `sa`, `su`
- Highlights today and weekends
- Sorted by meal type (Breakfast → Lunch → Dinner → Snack)
- **Past meals auto-hidden** — today's meals disappear three hours after their default start time

### 📆 Calendar
- Native Home Assistant calendar entity
- One event per meal with correct time slots
- **Calendar notes** (e.g. "Dinner at Marlies'") shown as events
- Calories and servings in the event description
- Full date-range support

### 🛒 Shopping List
- Native Home Assistant To-do lists — **one list per Norish store** plus one for unsorted items
- Displays items with quantity and unit
- **Add, rename, check off, reorder and delete** items — every change is sent to Norish immediately
- Works with voice assistants ("Add milk to Norish Unsorted")

### Recipe card (this fork)

Add **Norish – Recipes** from the dashboard card picker. The German/English card loads automatically — no build or manual dashboard resource. Swipe or drag through dishes, then tap a photo to flip it over and read the description.

Without a saved view, the card scrolls to the next visible recipe in the seven-day Week Planner, skipping notes without a recipe. If there is no plan or that recipe is missing from the catalog, it starts at the first dish. Plan changes never move an open card.

- **+ Link:** Paste a recipe page, video URL or shared text with up to 10 links. Norish processes them one at a time, even if you close the popup. **Always read with AI** is off by default and remembered until page reload. With it off, Norish still uses AI when needed and for videos. AI and video imports require the corresponding features in Norish.
- **Cook now:** Swipe through the steps or use Back/Next. Open Ingredients without losing your place. On supported HTTPS pages the card requests a screen wake lock while cooking and visible.
- **Cook later:** Pick today or a future date and a meal slot. The card adds the recipe to the Norish calendar and refreshes Home Assistant. If confirmation fails, check Norish before trying again; the card never retries the write automatically.
- **To shopping list:** Select ingredients. One request adds them with their original amounts and units. If it fails, the selection stays checked.

Importing, planning and shopping require read and control permissions on the selected Norish to-do list. Cards for the same integration entry share import progress and errors. Tap the error count to retry or discard failed items. If the result is uncertain, check Norish first. The queue is held in memory (up to 10 pending or failed items per integration entry) and clears on integration reload or restart.

```yaml
type: custom:norish-recipes-card
height: 560          # optional; default 560, integer pixels (minimum 400) or a CSS length
# list: todo.market  # optional, an existing Norish to-do entity
```

Both options are available in the visual editor. Omit `list` to follow the unsorted list even after an entity rename. Recipes arrive via a WebSocket subscription, not sensor attributes. Photos use the existing `www/norish_images` cache; as with other `/local/` files, anyone with the image URL can view it.

For a popup, replace the `height` line with a CSS length. This example reserves 216 px for the popup header and margins and keeps the card between 400 and 600 px:

```yaml
height: "clamp(400px, 100dvh - 216px, 600px)"
```

Use a length such as `32rem` or `75dvh`, or combine lengths with `calc()`, `min()`, `max()` or `clamp()`. Percentages, keywords such as `auto` and substitutions such as `var()` are not supported. Allow at least 400 px for the controls. With a CSS height, Home Assistant's layout estimates use 560 px; the browser resolves the actual height.

**Reopening a popup:** When the card is removed, the next card for the same resolved list can resume its dish, mode, cooking step, ingredient view, shopping selection, meal plan form and unsent link text. This works for 30 minutes on the same page, so a short interruption doesn't lose your place and a later visit won't restart cooking. Reloading the page clears this in-memory state. Using the top Back or Exit button, or finishing with Done, leaves that mode closed. Cards already on screen keep their own views. In-flight writes are not replayed. A changed recipe resets the shopping selection; a removed recipe closes the view.

**Open a dish from another card:** Any card with a `tap_action` can ask the recipe card to show one recipe, for example a meal from the Week Planner's `week_data` (`recipe_id`). Use Home Assistant's `fire-dom-event` action with a `norish-recipes-card` object:

```yaml
tap_action:
  action: fire-dom-event
  norish-recipes-card:
    recipe_id: "abc123"          # recipe_id from sensor.norish_week_planner
    navigation_path: "#kochen"   # optional: also open the popup that holds the card
```

Recipe cards already on the page, including a hidden popup, jump to the dish. If there is none yet, the next card to load its recipes, such as the one in the popup, starts there. If `navigation_path` leads to another view, cards on the current view leave the request to the card there. The dish is shown from the front, without cooking mode or a screen wake lock. The request beats a remembered view and the next planned dish, is used once and expires after 10 seconds; after that the card behaves as before. An unknown `recipe_id` leaves an open card as it is and lets a new card start as usual. A request without a `recipe_id` cancels an unused one. `navigation_path` works like the `navigate` action and accepts only paths within Home Assistant, such as `#kochen` or `/lovelace/food#kochen`; you can also leave it out and navigate yourself after firing the event.

To fill in the recipe from the plan, use a card with templates in actions, such as [button-card](https://github.com/custom-cards/button-card):

```yaml
type: custom:button-card
entity: sensor.norish_week_planner
name: "[[[ return entity.attributes.week_data?.[0]?.meals?.[0]?.name ?? '' ]]]"
tap_action:
  action: fire-dom-event
  norish-recipes-card:
    recipe_id: "[[[ return entity.attributes.week_data?.[0]?.meals?.[0]?.recipe_id ?? '' ]]]"
    navigation_path: "#kochen"
```

**Theme overrides:** Set these CSS custom properties on the card or a parent. Primary buttons and selected days and meals still use the Home Assistant primary color.

| Property | Applies to | Default |
| --- | --- | --- |
| `--norish-accent-text-color` | Navigation, ingredient controls, secondary action icons and section headings | `var(--primary-color)` for accents; previously neutral text and icons retain their theme colors |
| `--norish-secondary-button-background` | Secondary actions on the back of a dish and the previous-step button | `var(--card-background-color)` on the back, `var(--secondary-background-color)` for the previous step |
| `--norish-day-background` | Unselected days and date field | `var(--secondary-background-color)` |
| `--norish-meal-background` | Unselected meal slots | `var(--secondary-background-color)` |

The card sets `--norish-card-height` itself from `height`; use the editor or YAML to change it.

### 📷 Camera Entities
- One camera entity per meal type (Breakfast, Lunch, Dinner, Snack)
- Locally cached images for fast display
- Fallback to remote image if cache is empty

### 🎬 Media Player Entities
- One media player per meal type
- Shows recipe video when available
- Compatible with dashboard `media-player` cards

### 🌍 Multilingual
- 5 languages: 🇩🇪 German · 🇬🇧 English · 🇫🇷 French · 🇪🇸 Spanish · 🇮🇹 Italian

---

## 📸 Screenshots

### Week Planner
![Week Planner](https://github.com/Caps3n/hass-norish/blob/main/images/week_planner.png?raw=true)

### Calendar
![Calendar](https://github.com/Caps3n/hass-norish/blob/main/images/calendar.png?raw=true)

### Todo / Shopping List
![Shopping List](https://github.com/Caps3n/hass-norish/blob/main/images/todo.png?raw=true)

---

## 🚀 Installation

### Option 1: HACS (Recommended)

1. Open **HACS** in Home Assistant
2. Go to **Integrations**
3. Click the **⋮ menu** (top right) → **Custom repositories**
4. Add: `https://github.com/agrestisdavid/hass-norish` → Category: `Integration`
5. Search for **"Norish"** and click **Install**
6. Restart Home Assistant

> The upstream links install Caps3n's original integration, not the fork-only features. To switch from v1.8.0, back up the original folder, replace `config/custom_components/norish/` with this fork's `custom_components/norish/` (including `www/`), restart Home Assistant and reload the dashboard. Keep the existing integration entry and avoid overwriting the fork with an upstream HACS update.

### Option 2: Manual

1. Download the [latest release](https://github.com/Caps3n/hass-norish/releases)
2. Copy the `norish` folder into your `config/custom_components/` directory
3. Restart Home Assistant

---

## ⚙️ Configuration

1. Go to **Settings → Devices & Services**
2. Click **+ Add Integration**
3. Search for **"Norish"**
4. Enter:
   - **Server URL** — e.g. `https://norish.yourdomain.com`
   - **API Key** — find this in your Norish settings under **API Keys**
5. Click **Submit**

### Options

**Settings → Devices & Services → Norish → Configure** lets you change the **poll interval** (1, 5, 10, 15, 30 or 60 minutes, default 15).

The default 15-minute interval uses four base requests per hour; one-minute polling uses 60. Allow extra requests for more pages, new recipes and photos, the daily store refresh, shopping actions and any other clients sharing the key.

### Optional: automatic API key renewal

In the setup or reconfigure form you can store your Norish **email/username and password**. If the key is ever rejected, the integration signs in and creates a new key named `HomeAssistant` automatically.
This only works for **local Norish accounts** — not for SSO logins (Keycloak, OIDC, Google, GitHub). SSO users don't need it in practice, see [How the integration protects your API key](#-how-the-integration-protects-your-api-key).

### Updating your API Key

If your API key really is invalid (deleted or revoked in Norish), Home Assistant shows a **"Reconfigure"** notification. Click it (or use the ⋮ menu on the integration card → **Reconfigure**) to enter a new key — no need to delete and re-add the integration.

---

## 📊 Entities

### Sensors

| Entity | Description |
|--------|-------------|
| `sensor.norish_meals_today` | All meals for today |
| `sensor.norish_breakfast` | Today's breakfast |
| `sensor.norish_lunch` | Today's lunch |
| `sensor.norish_dinner` | Today's dinner |
| `sensor.norish_snack` | Today's snack |
| `sensor.norish_week_planner` | 7-day meal overview |

**State:** the meal name (one meal), `"N meals"` (several) or `"No plan"`.

| Attribute | Description |
|---|---|
| `meal_count` | Number of meals in this slot today |
| `meals` | List like `["Dinner: Lasagne"]` |
| `raw_data` | Full data of every meal (see below) |
| `image_url` | Image of the first meal |
| `recipe_id` | Norish recipe ID of the first meal |
| `note` | Note text, if the first entry is a calendar note |
| `calories` | Calories of the first meal (Norish v0.25+) |
| `servings` | Servings of the first meal |

Every entry in `raw_data` (and in the week planner's `meals`) looks like this:

```yaml
- name: "Lasagne"            # recipe name, or the note text for notes
  type: "Dinner"             # "DINNER" in the week planner
  item_type: "recipe"        # "recipe" or "note"
  recipe_id: "5f2c…"         # null for notes
  image: "/local/norish_images/5f2c…jpg"
  note: ""                   # note text for notes, empty for recipes
  calories: 640              # null if Norish has no nutrition data
  servings: 2
```

### Calendar

| Entity | Description |
|--------|-------------|
| `calendar.norish_meal_calendar` | All planned meals and notes (yesterday + next 14 days) |

Events start at fixed slot times — Breakfast 07:00, Lunch 12:00, Snack 15:00, Dinner 18:00 — and last one hour.

| Norish entry | Event title | Event description |
|---|---|---|
| Recipe | `Dinner: Lasagne` | `Norish – Dinner` + `640 kcal · 2 servings` |
| Note | `Dinner: Dinner at Marlies'` | `Norish – Dinner (note): Dinner at Marlies'` |

### To-do (shopping lists)

| Entity | Description |
|--------|-------------|
| `todo.norish_unsorted` | Items without a store |
| `todo.norish_<store_name>` | One list per Norish store, e.g. `todo.norish_aldi` |

New stores created in Norish appear automatically. Supported actions:

| In Home Assistant | Sent to Norish |
|---|---|
| Add item | creates the item in this store |
| Rename item | updates the text (amount and unit are re-parsed) |
| Check / uncheck | marks the item done / not done |
| Delete item | removes the item |
| Move item | saves the order within this list without changing store preferences |

New items appear at the top in submission order. Norish may merge matching items or use a saved store preference for unassigned ingredients. If another user has changed an item, the integration refreshes the list and reports a conflict. Check the refreshed order before trying again.

```yaml
# Example: add an item from an automation or script
action: todo.add_item
target:
  entity_id: todo.norish_unsorted
data:
  item: "2 kg flour"
```

### Cameras

| Entity | Description |
|--------|-------------|
| `camera.norish_breakfast_image` | Breakfast recipe image |
| `camera.norish_lunch_image` | Lunch recipe image |
| `camera.norish_dinner_image` | Dinner recipe image |
| `camera.norish_snack_image` | Snack recipe image |

### Media Players

| Entity | Description |
|--------|-------------|
| `media_player.norish_breakfast_video` | Breakfast recipe video |
| `media_player.norish_lunch_video` | Lunch recipe video |
| `media_player.norish_dinner_video` | Dinner recipe video |
| `media_player.norish_snack_video` | Snack recipe video |

---

## 🎨 Dashboard Examples

### Simple image card

```yaml
type: picture-entity
entity: sensor.norish_lunch
show_name: true
show_state: true
```

### Looping video (Norish style)

```yaml
type: markdown
content: |
  <video autoplay loop muted playsinline
         style="width:100%;height:400px;object-fit:cover;border-radius:12px;">
    <source src="{{ state_attr('sensor.norish_lunch', 'raw_data')[0]['image'] }}" type="video/mp4">
  </video>
```

### 2×2 meal grid

```yaml
type: grid
columns: 2
cards:
  - type: picture-entity
    entity: sensor.norish_breakfast
  - type: picture-entity
    entity: sensor.norish_lunch
  - type: picture-entity
    entity: sensor.norish_dinner
  - type: picture-entity
    entity: sensor.norish_snack
```

### Week overview (with today highlight)

```yaml
type: markdown
content: |
  {% set week = state_attr('sensor.norish_week_planner', 'week_data') %}
  {% for day in week %}
  <div style="background:{% if day.is_today %}#1e3a5f{% else %}#1c1c1c{% endif %};
              border-radius:10px;padding:12px;margin:6px 0;">
    <strong style="color:white;">{{ day.weekday }} · {{ day.date_formatted }}</strong>
    <div style="display:flex;gap:6px;margin-top:8px;flex-wrap:wrap;">
    {% for meal in day.meals %}
      <div style="flex:1;min-width:80px;height:70px;border-radius:6px;overflow:hidden;position:relative;">
        {% if meal.image %}
          <img src="{{ meal.image }}" style="width:100%;height:100%;object-fit:cover;">
        {% endif %}
        <div style="position:absolute;bottom:0;left:0;right:0;background:rgba(0,0,0,.5);
                    color:white;font-size:10px;padding:2px 4px;">{{ meal.type }}</div>
      </div>
    {% endfor %}
    </div>
  </div>
  {% endfor %}
```

### Tonight's dinner with notes and calories

```yaml
type: markdown
content: |
  {% set m = state_attr('sensor.norish_dinner', 'raw_data') or [] %}
  {% for meal in m %}
  {% if meal.item_type == 'note' %}
  📝 **{{ meal.name }}**
  {% else %}
  🍽️ **{{ meal.name }}**{% if meal.calories %} · {{ meal.calories | round }} kcal{% endif %}{% if meal.servings %} · {{ meal.servings }} servings{% endif %}
  {% endif %}
  {% else %}
  Nothing planned for dinner.
  {% endfor %}
```

More examples in [DASHBOARD_BEISPIELE.yaml](DASHBOARD_BEISPIELE.yaml)

---

## 🗓️ Week Planner Attributes

```yaml
sensor.norish_week_planner:
  state: "5 days planned"
  attributes:
    days_planned: 5
    total_meals: 14

    mo:
      date: "2026-03-23"
      weekday: "Monday"
      is_today: true
      is_weekend: false
      meals:
        - name: "Oatmeal"
          type: "BREAKFAST"
          item_type: "recipe"
          image: "/local/norish_images/..."
          recipe_id: "abc123"
          note: ""
          calories: 350
          servings: 1
        - name: "Dinner at Marlies'"
          type: "DINNER"
          item_type: "note"
          image: null
          recipe_id: null
          note: "Dinner at Marlies'"
          calories: null
          servings: null
      meal_count: 2
      has_meals: true

    tu: { ... }
    we: { ... }
    # ...
    week_data: [...]
```

---

## 🔐 How the integration protects your API key

Current Norish versions count API requests in fixed windows (default: **500 per hour**). Polling runs at the configured interval around the clock, including immediately after restart. Calendar, groceries and the first 100 recipe summaries share a single request.

- **429:** The integration respects Norish's `Retry-After` delay in seconds. Without a valid delay it uses the usual retry backoff.
- **401:** If repeated failures and a direct check reject the key, polling pauses for 65 minutes before the integration considers reauthentication. Older Norish versions with a sliding request counter may need a longer polling interval.

---

## 🔧 Troubleshooting

**"Reconfigure" / "API key expired" although the key is valid**
- If requests exceed the server limit, use a longer polling interval. Updates resume automatically after the cooldown.
- If the key really expired or was deleted: **Settings → Devices & Services → Norish → ⋮ → Reconfigure** and enter a new key from Norish settings under **API Keys**.
- Details: [How the integration protects your API key](#-how-the-integration-protects-your-api-key).

**Checking off / deleting shopping items does nothing (before v1.8.0)**
- Norish changed these API calls. Update to v1.8.0 or newer.

**Shopping list changes are rejected ("stale")**
- Norish refuses changes to an item that was modified elsewhere in the meantime (optimistic locking). The list refreshes right after every change, so simply try again.

**Calendar note shows "Unknown" or "Meal"**
- Update to v1.7.0 or newer — notes are shown with their text since then.

**No meals shown / "No meals planned"**
- Check the integration is active (not showing a setup error)
- The daily and weekly sensors hide today's meals on the first update at or after these times (Home Assistant local time): Breakfast 11:00, Lunch 15:00, Snack 18:00, Dinner 21:00.
- Future days always show all meals regardless of time

**No images displayed**
- Check if your Norish instance returns image URLs
- Verify the images are accessible from your Home Assistant host

**Connection error on setup**
- Confirm the Server URL is reachable from Home Assistant
- Verify your API key is correct (Settings → Norish → API Keys)
- Check firewall / reverse proxy settings

**Enable debug logging**

Add to `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.norish: debug
```

---

## 🆕 What's New in v1.8.0

- **Improved rate-limit handling** — batched calendar and grocery requests and a 65-minute cooldown for repeated key rejections.
- **Fixed: checking off / deleting shopping items** — Norish changed these API calls (they now require the item version); both work again.
- **New: add and rename shopping items from Home Assistant** — e.g. via voice assistant: "add 2 kg flour to Norish Unsorted".
- **New: calories and servings** — from Norish's nutrition calculation (Norish v0.25), as sensor attributes (`calories`, `servings`) and in calendar event descriptions.
- **Recipe images** now come straight from the calendar data (fewer API requests).
- Store list is cached properly even when you have no stores.
- **Minimum Home Assistant version is now stated correctly: 2024.11.**
- Read the full explanation in [How the integration protects your API key](#-how-the-integration-protects-your-api-key).

See [CHANGELOG.md](CHANGELOG.md) for the full version history.

---

## 🆕 What's New in v1.7.0

- **Calendar notes** — Norish now supports free-text notes on any time slot (e.g. "Going out for dinner"). Notes are now displayed in the Home Assistant calendar:
  - If a recipe is planned, the note appears in the **event description** (visible when you tap the event).
  - If no recipe is planned, the note becomes the **event title** — so a slot with "Going out to eat" shows up with that text instead of the generic "Meal" label.
- Fully backwards-compatible: existing setups without notes are unaffected.

See [CHANGELOG.md](CHANGELOG.md) for the full version history.

---

## 🆕 What's New in v1.6.10

- **Startup timeout fix** — if the Norish server isn't reachable when Home Assistant boots (e.g. HA starts before Norish is ready), the integration now triggers a graceful retry via `ConfigEntryNotReady` instead of crashing permanently with a `TimeoutError`.
- **Longer validation timeout** — increased from 10 s to 30 s to handle slow server starts and high-latency networks.

See [CHANGELOG.md](CHANGELOG.md) for the full version history.

---

## 🆕 What's New in v1.6.9

- **Automatic API key renewal** — when the key is exhausted the integration silently creates a new one using your stored Norish credentials. No manual "Reconfigure" needed.
- **Optional credentials** — enter your Norish email + password in the setup or reconfigure form to enable auto-renewal. The password is stored as a masked field and never shown in plaintext.
- **Fallback** — if no credentials are stored, the existing behaviour is kept: after 3 consecutive 401 errors Home Assistant shows the "Reconfigure" notification.
- **Exponential reconnect backoff** (v1.6.8) — 1st failure → 60 s, 2nd → 5 min, 3rd+ → 10 min before next retry; auto-restores to normal interval on success.

See [CHANGELOG.md](CHANGELOG.md) for the full version history.

---

## 📚 Documentation

- [CHANGELOG.md](CHANGELOG.md) — Version history
- [INSTALLATION.md](INSTALLATION.md) — Detailed installation guide
- [DASHBOARD_BEISPIELE.yaml](DASHBOARD_BEISPIELE.yaml) — Dashboard templates
- [WOCHENPLAN_DASHBOARDS.md](WOCHENPLAN_DASHBOARDS.md) — Week planner dashboard examples
- [VIDEO_SUPPORT.md](VIDEO_SUPPORT.md) — Video integration guide

---

## 🤝 Contributing

Contributions are welcome!

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Commit your changes
4. Open a pull request

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

## 🙏 Credits

- Created by [@Caps3n](https://github.com/Caps3n)
- Built for [Norish](https://github.com/norish-recipes/norish)
- Made with ❤️ for the Home Assistant community

## 🔗 Links

- [Norish App](https://github.com/norish-recipes/norish)
- [Home Assistant](https://www.home-assistant.io/)
- [HACS](https://hacs.xyz/)
- [Report a Bug](https://github.com/Caps3n/hass-norish/issues)
- [Request a Feature](https://github.com/Caps3n/hass-norish/issues)
