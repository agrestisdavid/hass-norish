"""Run with Python + Playwright Chromium; all requests are served from local files."""

import argparse
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).parent
SCRIPT = HERE.parent / "custom_components/norish/www/norish-recipes-card.js"


def touch_drag(cdp, x, y, distance, dy=0):
    for step in range(13):
        cdp.send(
            "Input.dispatchTouchEvent",
            {
                "type": "touchStart" if step == 0 else "touchMove",
                "touchPoints": [
                    {"x": x + step * distance / 12, "y": y + step * dy / 12}
                ],
            },
        )
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def exercise_modes(page, options, touch):
    """The same card in a popup-like shadow host, including when it stays mounted."""
    width = 358 if touch else 820
    name = "phone" if touch else "kiosk"
    page.set_viewport_size({"width": width + 32, "height": 650})
    page.goto(page.url + ("&" if options.photos else "?") + "popup")
    if touch:
        page.evaluate("document.documentElement.classList.add('dark')")
    else:
        page.emulate_media(reduced_motion="reduce")
    page.evaluate("card.setConfig({height:600})")
    card = page.locator("ha-card")
    front = page.locator("[data-dish=dish0] .front")
    rear = page.locator(".turned .rear")
    close = rear.locator(".turn")
    cook = rear.locator("[data-mode=cook]")
    plan = rear.locator("[data-mode=plan]")
    back = page.locator(".back")
    step = page.locator(".step")
    advance = page.locator(".next")
    needs = page.locator("[data-needs]")
    save = page.locator("[data-plan]")
    date = page.locator("[data-date]")
    message = page.locator(".msg")

    def check(view, height=600):
        box = card.bounding_box()
        assert box["height"] == height and box["width"] == width, (view, box)
        assert card.evaluate("""el => {
            const nodes = [el, document.documentElement, ...el.querySelectorAll(
              '.sheet, .step, .copy, .rear, .act, .confirm, .walk, .need'
            )];
            return nodes.every(n => n.scrollWidth <= n.clientWidth + 1);
        }"""), view
        if view.startswith("rear"):
            expect(close).to_be_in_viewport(ratio=1)
            for button in rear.locator(".act").all():
                expect(button).to_be_in_viewport(ratio=1)
        if view.startswith("plan"):
            expect(save).to_be_in_viewport(ratio=1)
            expect(back).to_be_in_viewport(ratio=1)
        if options.output and view in ("rear", "step", "plan", "rear-400", "plan-400"):
            page.screenshot(
                path=options.output / f"{name}-{view}.png", animations="disabled"
            )

    expect(front).to_have_count(1)
    if touch:
        front.tap()
    else:
        front.focus()
        front.press("Enter")
        expect(page.locator(".flip").first).to_have_css("transition-duration", "0s")
    expect(close).to_be_focused()
    expect(front).to_have_attribute("inert", "")
    expect(rear.locator("p")).to_have_text(page.evaluate("recipes[0].description"))
    rear.evaluate(
        "el => Promise.all(el.parentElement.getAnimations().map(a => a.finished))"
    )
    check("rear")
    close.press("Enter")
    expect(front).to_be_focused()
    expect(page.locator(".turned")).to_have_count(0)
    front.press("Space")
    page.evaluate("fixture.send([...recipes].reverse())")
    expect(close).to_be_focused()
    expect(cook).to_be_in_viewport(ratio=1)
    page.evaluate("fixture.send()")
    close.press("Tab")
    expect(rear.locator(".copy")).to_be_focused()
    page.keyboard.press("Tab")
    expect(cook).to_be_focused()
    if touch:
        cook.tap()
    else:
        cook.press("Enter")
    expect(back).to_be_focused()
    expect(step).to_contain_text("Schritt 1 von 4")
    page.wait_for_function("wake.requests === 1")
    if touch:
        touch_drag(page.context.new_cdp_session(page), 300, 225, -210)
    else:
        advance.press("Enter")
        expect(advance).to_be_focused()
    expect(step.locator("h3")).to_have_text("Für die Currysauce")
    expect(step).to_contain_text("Schritt 2 von 4")
    expect(advance).to_be_in_viewport(ratio=1)
    check("step")
    if touch:
        touch_drag(page.context.new_cdp_session(page), 75, 225, 210)
        expect(step).to_contain_text("Schritt 1 von 4")
        advance.tap()
    needs.click()
    expect(page.locator(".need .ing")).to_have_count(9)
    expect(page.locator(".need .sec")).to_have_text("Für die Currysauce")
    page.evaluate("fixture.send([...recipes].reverse())")
    expect(needs).to_be_focused()
    check("ingredients")
    needs.click()
    expect(step).to_contain_text("Schritt 2 von 4")
    page.evaluate("""() => {
        recipes[0].steps.unshift({text:'New step', heading:''});
        recipes[0].revision = '2:now';
        fixture.send();
    }""")
    expect(step).to_contain_text("Schritt 3 von 5")
    expect(page.locator(".notice")).to_contain_text("aktualisiert")
    page.locator("[data-walk='-1']").click()
    expect(step).to_contain_text("Schritt 2 von 5")
    advance.click()
    advance.click()
    advance.click()
    expect(advance).to_have_text("Fertig")
    if touch:
        touch_drag(page.context.new_cdp_session(page), 300, 225, -210)
        expect(step).to_contain_text("Schritt 5 von 5")
    advance.click()
    expect(cook).to_be_focused()
    page.wait_for_function("wake.releases === 1")
    expect(rear).to_be_in_viewport(ratio=1)

    plan.click()
    expect(date).to_have_value(page.evaluate("card.today()"))
    expect(page.locator("[data-slot=Dinner]")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".day")).to_have_count(14)
    day = page.locator(".day").nth(1)
    day.click()
    selected = day.get_attribute("data-day")
    expect(date).to_have_value(selected)
    lunch = page.locator("[data-slot=Lunch]")
    lunch.click()
    check("plan")
    date.fill("")
    expect(save).to_be_disabled()
    date.fill("2000-01-02")
    expect(save).to_be_disabled()
    date.fill("2096-02-29")
    expect(save).to_be_enabled()
    expect(page.locator(".day[aria-pressed=true]")).to_have_count(0)
    page.evaluate("fixture.send([...recipes].reverse())")
    expect(date).to_be_focused()
    expect(date).to_have_value("2096-02-29")
    expect(lunch).to_have_attribute("aria-pressed", "true")
    page.evaluate("recipes[0].revision = '3:new'; fixture.send()")
    expect(date).to_have_value("2096-02-29")
    save.click()
    expect(message).to_contain_text("Bitte zuerst in Norish prüfen")
    assert page.evaluate("fixture.calls") == [
        {
            "type": "norish/recipes/plan",
            "entity_id": "todo.renamed",
            "recipe_id": "dish0",
            "revision": "3:new",
            "slot": "Lunch",
            "date": "2096-02-29",
        }
    ]
    page.evaluate("fixture.reject = false; fixture.pause = true")
    day.click()
    save.click()
    expect(save).to_be_disabled()
    expect(lunch).to_be_disabled()
    expect(date).to_be_disabled()
    back.click()
    plan.click()
    expect(save).to_be_disabled()
    expect(date).to_have_value(selected)
    page.evaluate("fixture.send(); fixture.finish()")
    expect(message).to_have_text("Eingeplant: Morgen, Mittagessen")
    expect(save).to_be_disabled()
    lunch.click()
    expect(save).to_be_disabled()
    assert page.evaluate("fixture.calls.length") == 2
    back.click()
    page.evaluate("card.setConfig({height:400}); fixture.pause = false")
    plan.click()
    page.locator("[data-slot=Snack]").click()
    expect(save).to_be_enabled()
    page.evaluate("fixture.refreshFailed = true")
    save.click()
    expect(message).to_contain_text("Kalender wird später")
    expect(save).to_be_disabled()
    check("plan-400", 400)
    back.click()

    page.evaluate("""() => {
        recipes[0].description += ' <b>Details</b> ' + 'ExtraText'.repeat(200);
        recipes[0].revision = '4:long';
        fixture.send();
    }""")
    expect(rear.locator("p b")).to_have_count(0)
    copy = rear.locator(".copy")
    assert copy.evaluate("el => el.scrollHeight > el.clientHeight")
    check("rear-400", 400)
    copy.focus()
    copy.press("End")
    page.wait_for_function(
        "card.shadowRoot.querySelector('.turned .copy').scrollTop > 0"
    )
    page.evaluate("fixture.send()")
    assert copy.evaluate("el => el.scrollTop > 0")
    expect(copy).to_be_focused()
    copy.press("Escape")
    expect(front).to_be_focused()
    page.emulate_media(reduced_motion="reduce")
    page.locator("[data-dish=dish1] .front").click()
    expect(rear.locator("p")).to_have_count(0)
    check("rear-empty", 400)
    cook.click()
    expect(page.locator(".empty")).to_contain_text("keine Kochschritte")
    needs.click()
    expect(page.locator(".need .ing")).to_have_count(9)
    back.click()
    close.click()
    front.click()
    cook.click()
    page.evaluate("""() => {
        recipes[0].steps = [{text:'<img> ' + 'VeryLongWord'.repeat(250), heading:'<i>Title</i>'}];
        recipes[0].revision = '5:shorter';
        fixture.send();
    }""")
    expect(step).to_contain_text("Schritt 1 von 1")
    expect(step.locator("i,img")).to_have_count(0)
    expect(step.locator("p")).to_contain_text("<img>")
    assert step.evaluate("el => el.scrollHeight > el.clientHeight")
    check("step-400", 400)
    expect(advance).to_be_in_viewport(ratio=1)
    step.evaluate("el => el.scrollTop = 90")
    needs.click()
    needs.click()
    assert step.evaluate("el => el.scrollTop === 90")
    if touch:
        touch_drag(page.context.new_cdp_session(page), 150, 280, 0, dy=-120)
        page.wait_for_function("card.shadowRoot.querySelector('.step').scrollTop > 130")
        expect(step).to_contain_text("Schritt 1 von 1")
    page.evaluate("fixture.send(recipes.slice(1))")
    expect(page.locator(".top")).to_contain_text("nicht mehr verfügbar")
    expect(page.locator(".turned")).to_have_count(0)
    page.evaluate("fixture.send()")
    front.click()
    plan.click()
    page.evaluate("fixture.send(recipes.slice(1))")
    expect(save).to_have_count(0)
    page.evaluate("fixture.send()")
    front.click()
    page.evaluate("fixture.send(recipes.slice(1))")
    expect(page.locator(".turned")).to_have_count(0)

    page.reload()
    front.click()
    cook.click()
    page.wait_for_function("wake.requests === 1")
    for hide, show in (
        ("wake.hide(true)", "wake.hide(false)"),
        ("popup.hidden = true", "popup.hidden = false"),
        ("popup.style.visibility = 'hidden'", "popup.style.visibility = ''"),
        ("popup.style.transform = 'translateY(150%)'", "popup.style.transform = ''"),
        ("popup.classList.add('is-closing')", "popup.classList.remove('is-closing')"),
    ):
        count = page.evaluate("wake.requests")
        page.evaluate(hide)
        page.wait_for_function("n => wake.releases === n", arg=count)
        page.evaluate(show)
        page.wait_for_function("n => wake.requests === n + 1", arg=count)
    back.click()
    page.wait_for_function("wake.requests === wake.releases")
    count = page.evaluate("wake.requests")
    page.evaluate("wake.pause = true")
    cook.click()
    page.wait_for_function("wake.finish !== undefined")
    back.click()
    page.evaluate("wake.finish(); wake.pause = false")
    page.wait_for_function("wake.requests === wake.releases")
    assert page.evaluate("wake.requests") == count + 1
    cook.click()
    page.wait_for_function("wake.requests > wake.releases")
    page.evaluate("card.remove()")
    page.wait_for_function("wake.requests === wake.releases")
    page.evaluate("wake.deny = true; shadow.append(card)")
    page.wait_for_function("wake.requests > wake.releases")
    advance.click()
    expect(step).to_contain_text("Schritt 2")
    back.click()
    page.evaluate("Object.defineProperty(navigator, 'wakeLock', {value:undefined})")
    cook.click()
    advance.click()
    expect(step).to_contain_text("Schritt 2")
    back.click()
    page.evaluate("card.hass = {...fixture.hass, language:'en'}")
    expect(plan).to_have_text("Cook later")
    plan.click()
    expect(save).to_have_text("Add to plan")
    back.click()
    cook.click()
    expect(step).to_contain_text("Step 1 of 4")
    back.click()
    page.evaluate("card.remove()")
    assert page.evaluate("fixture.stops === fixture.subscriptions.length")

    page.goto("http://card.invalid/tests/card.html")
    assert not page.evaluate("window.isSecureContext")
    front.click()
    cook.click()
    advance.click()
    expect(step).to_contain_text("Schritt 2")
    back.click()
    assert page.evaluate("wake.requests") == 0


def run(browser, options, touch):
    width = 400 if touch else 820
    name = "phone" if touch else "kiosk"
    context = browser.new_context(
        viewport={"width": width + 32, "height": 592},
        has_touch=touch,
        is_mobile=touch,
    )
    files = {
        "/tests/card.html": HERE / "card.html",
        f"/custom_components/norish/www/{SCRIPT.name}": SCRIPT,
    }
    for i, file in enumerate(options.photos or []):
        files[f"/local/norish_images/{i}.jpg"] = file

    def offline(route):
        path = urlparse(route.request.url).path
        if path in files:
            route.fulfill(path=files[path])
        else:
            route.abort()

    context.route("**/*", offline)
    page = context.new_page()
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(
        "https://card.invalid/tests/card.html" + ("?photos" if options.photos else "")
    )
    if touch:
        page.evaluate("document.documentElement.classList.add('dark')")
    card = page.locator("ha-card")
    back = page.locator(".back")
    row = page.locator(".row")
    checkbox = page.locator(".ing")
    add = page.locator(".add")

    def check(view, height=560):
        box = card.bounding_box()
        assert box["height"] == height and box["width"] == width, (view, box)
        if view in ("detail", "error", "success", "configured"):
            expect(back).to_be_in_viewport(ratio=1)
            expect(add).to_be_in_viewport(ratio=1)
        if options.output and view in (
            "browse",
            "detail",
            "error",
            "loading",
            "unavailable",
            "empty",
        ):
            if options.photos and view in ("browse", "detail", "error"):
                expect(page.locator("img").first).to_have_js_property("complete", True)
                assert page.locator("img").first.evaluate("img => img.naturalWidth") > 0
            page.screenshot(path=options.output / f"{name}-{view}.png")

    expect(row).to_be_visible()
    assert page.evaluate("fixture.subscriptions") == [
        {"type": "norish/recipes/subscribe", "language": "de"}
    ]
    expect(page.locator(".cap b").last).to_have_text("Suppe <b>mit Kräutern</b>")
    check("browse")
    if touch:
        touch_drag(context.new_cdp_session(page), 310, 250, -240)
    else:
        page.mouse.move(320, 250)
        page.mouse.down()
        page.mouse.move(70, 250, steps=14)
        page.mouse.up()
    page.wait_for_function("card.shadowRoot.querySelector('.row')?.scrollLeft > 140")
    expect(back).to_have_count(0)
    expect(page.locator(".turned")).to_have_count(0)
    page.reload()
    if touch:
        page.evaluate("document.documentElement.classList.add('dark')")
    page.locator(".front").first.click()
    page.locator(".turned [data-mode=shop]").click()
    check("detail")
    expect(checkbox).to_have_count(9)
    expect(page.locator(".sec")).to_have_text("Für die Currysauce")
    top = back.bounding_box()["y"]
    checkbox.last.scroll_into_view_if_needed()
    assert page.locator("ul").evaluate("el => el.scrollTop > 0")
    assert back.bounding_box()["y"] == top
    checkbox.last.click()
    add.click()
    expect(page.locator(".msg")).to_contain_text("fehlgeschlagen")
    expect(checkbox.last).to_have_attribute("aria-checked", "false")
    expect(checkbox.first).to_have_attribute("aria-checked", "true")
    check("error")
    messages = page.evaluate("fixture.calls")
    assert messages == [
        {
            "type": "norish/recipes/add",
            "entity_id": "todo.renamed",
            "recipe_id": "dish0",
            "revision": "1:today",
            "indices": [0, 1, 2, 4, 5, 6, 7, 8],
        }
    ]
    page.evaluate("fixture.reject = false")
    add.click()
    expect(add).to_be_disabled()
    expect(page.locator(".msg")).to_contain_text("8 Zutaten")
    check("success")
    back.click()
    expect(row).to_be_visible()
    check("back")
    status = page.locator(".empty")
    page.evaluate("fixture.send([], 'loading')")
    expect(status).to_have_text("Rezepte werden geladen …")
    check("loading")
    page.evaluate("fixture.publish({recipes: [], entity_id: 'todo.renamed'})")
    expect(status).to_have_text("Rezepte werden geladen …")
    page.evaluate(
        "fixture.publish({recipes: [], entity_id: null, status: 'unavailable'})"
    )
    expect(status).to_contain_text("Norish ist nicht erreichbar")
    expect(status).to_contain_text("automatisch erneut")
    check("unavailable")
    page.evaluate("fixture.send([])")
    expect(status).to_contain_text("Noch keine Rezepte")
    check("empty")
    page.evaluate("fixture.send()")
    expect(row).to_be_visible()
    page.evaluate("card.hass = {...fixture.hass, language:'en'}")
    page.evaluate("fixture.send([], 'loading')")
    expect(status).to_have_text("Loading recipes …")
    page.evaluate("fixture.send([], 'unavailable')")
    expect(status).to_contain_text("Norish is unreachable")
    expect(status).to_contain_text("automatically")
    page.evaluate("fixture.send([])")
    expect(status).to_contain_text("No recipes yet")
    page.evaluate("card.setConfig({height:450, list:'todo.renamed'})")
    page.locator(".front").first.click()
    page.locator(".turned [data-mode=shop]").click()
    expect(back).to_have_text("Back")
    check("configured", 450)
    assert page.evaluate("fixture.subscriptions.at(-1).entity_id") == "todo.renamed"
    page.evaluate("""() => {
      const editor = card.constructor.getConfigElement();
      editor.hass = fixture.hass;
      editor.setConfig({type:'custom:norish-recipes-card'});
      editor.addEventListener('config-changed', e => fixture.config = e.detail.config);
      document.body.append(editor);
    }""")
    expect(page.locator("option")).to_have_count(2)
    page.locator("select").select_option("todo.renamed")
    page.locator("input").fill("500")
    page.locator("input").press("Tab")
    assert page.evaluate("fixture.config") == {
        "type": "custom:norish-recipes-card",
        "height": 500,
        "list": "todo.renamed",
    }
    page.evaluate("card.remove()")
    assert page.evaluate("fixture.stops === fixture.subscriptions.length")
    exercise_modes(page, options, touch)
    assert not errors, errors
    context.close()
    print(
        f"PASS: {name}, {width}px, {'touch swipe' if touch else 'mouse drag'}, navigation, selection, error, success, height, editor, loading/offline/empty (DE/EN), flip, cooking, planning, refresh, visibility, wake locks"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="Optional screenshot directory")
    parser.add_argument(
        "--photos",
        type=Path,
        nargs=4,
        help="Optional local fixture photos, never uploaded",
    )
    args = parser.parse_args()
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        for mobile in (True, False):
            run(chromium, args, mobile)
        chromium.close()
