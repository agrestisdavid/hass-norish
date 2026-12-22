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


def exercise_height(page):
    """The editor must round-trip CSS, numbers and omitted heights."""
    value = "clamp(400px, calc(100dvh - 160px), 600px)"
    editor = page.locator("norish-recipes-editor")
    field = editor.locator("input")
    editor.evaluate("(el, height) => el.setConfig({...fixture.config, height})", value)
    expect(field).to_have_value(value)
    editor.locator("select").select_option("")
    assert page.evaluate("fixture.config.height") == value
    field.fill("auto")
    field.press("Tab")
    assert not field.evaluate("el => el.validity.valid")
    assert page.evaluate("fixture.config.height") == value
    for text, expected in (("32rem", "32rem"), ("480", 480), ("", None)):
        field.click()
        field.fill(text)
        field.press("Tab")
        assert page.evaluate("fixture.config.height") == expected

    assert page.evaluate("""() => {
        const card = document.createElement('norish-recipes-card');
        const sizes = () => [card.getCardSize(), card.getGridOptions().rows];
        const initial = sizes();
        card.setConfig({height: 600});
        const numeric = sizes();
        card.setConfig({height: 'min(80dvh, 36rem)'});
        return [initial, numeric, sizes()];
    }""") == [[12, 9], [12, 10], [12, 9]]
    accepted = page.evaluate("""() => {
        const card = document.createElement('norish-recipes-card');
        const bad = [399, 450.5, false, {}, [], '', '500', 'auto', 'inherit', 'unset',
          'max-content', 'auto /*1px*/', '50%', '-1px', 'red', '2s', '500px 600px', '10px;display:none',
          'calc(100% - 1rem)', 'calc(40vh + 50px', 'clamp(1px, 2em, 1s)',
          'var(--size, 500px)', 'calc(env(safe-area-inset-top) + 600px)'];
        return bad.filter(height => {
          try { card.setConfig({height}); return true; }
          catch (error) { return !/height.*400.*CSS/.test(error.message); }
        });
    }""")
    assert accepted == []


def exercise_popup(page, options, touch, width, height):
    """Model the space left by the popup chrome; no Bubble Card dependency."""
    page.set_viewport_size({"width": width, "height": height})
    page.goto("https://card.invalid/tests/card.html?popup")
    page.emulate_media(reduced_motion="reduce")
    gutter = 160 if touch else 216
    page.add_style_tag(
        content=f"""
      body {{ padding-block: {gutter // 2}px; --secondary-background-color:var(--card-background-color);
        --norish-accent-text-color:#80d8b8; --norish-secondary-button-background:#344049;
        --norish-day-background:#374753; --norish-meal-background:#36454c; }}
      .bubble-pop-up {{ max-width:520px; height:calc(100dvh - {gutter}px);
        margin:auto; overflow:hidden; }}
    """
    )
    page.evaluate("document.documentElement.classList.add('dark')")
    example = "clamp(400px, calc(100dvh - 160px), 600px)"
    page.evaluate("height => card.setConfig({height})", example)
    card = page.locator("ha-card")
    assert card.bounding_box()["height"] == min(height - 160, 600)
    # 160px alone leaves the 800px desktop 16px short. Also test a
    # single expression that accounts for both measured popup margins.
    page.evaluate("""card.setConfig({
      height:'clamp(400px, calc(100dvh - clamp(160px, 18vw, 216px)), 600px)'
    })""")
    actual = min(height - gutter, 600)
    assert card.bounding_box()["height"] == actual
    if touch:
        page.evaluate("height => card.setConfig({height})", example)
    assert page.evaluate("document.documentElement.scrollHeight") == height

    def visible(*selectors):
        for selector in selectors:
            button = card.locator(selector)
            expect(button).to_be_in_viewport(ratio=1)
            assert button.evaluate("""el => {
              const {x,y,width,height} = el.getBoundingClientRect();
              return el.contains(el.getRootNode().elementFromPoint(x+width/2, y+height/2));
            }"""), selector

    def screenshot(view):
        if options.output and width == 360:
            page.screenshot(path=options.output / f"360x640-{view}.png")

    accent = "rgb(128, 216, 184)"
    primary = "rgb(79, 183, 234)"
    secondary = "rgb(52, 64, 73)"
    card.locator(".front").first.click()
    visible(
        ".turned .turn",
        ".turned [data-mode=cook]",
        ".turned [data-mode=plan]",
        ".turned [data-mode=shop]",
    )
    expect(card.locator(".turned .main")).to_have_css("background-color", primary)
    expect(card.locator(".turned [data-mode=shop]")).to_have_css(
        "background-color", secondary
    )
    expect(card.locator(".turned [data-mode=plan] svg")).to_have_css("color", accent)
    screenshot("rear")
    card.locator(".turned [data-mode=cook]").click()
    card.locator(".next").click()
    page.evaluate("reopen()")
    expect(card.locator(".step")).to_contain_text("Schritt 2 von 4")
    assert card.bounding_box()["height"] == actual
    visible(".back", "[data-needs]", "[data-walk='-1']", ".next")
    expect(card.locator("[data-walk='-1']")).to_have_css("background-color", secondary)
    expect(card.locator(".next")).to_have_css("background-color", primary)
    for selector in (".back", ".link", ".step h3"):
        expect(card.locator(selector)).to_have_css("color", accent)
    screenshot("step")
    card.locator("[data-walk='-1']").click()
    expect(card.locator(".step")).to_contain_text("Schritt 1")
    card.locator(".back").click()
    card.locator(".turned [data-mode=plan]").click()
    card.locator(".day").nth(1).click()
    card.locator("[data-slot=Snack]").click()
    visible(".back", "[data-plan]", "[data-slot=Snack]", "[data-slot=Breakfast]")
    if width == 360:
        assert card.locator(".sheet").evaluate("el => el.scrollTop === 0")
    expect(card.locator(".day").first).to_have_css(
        "background-color", "rgb(55, 71, 83)"
    )
    expect(card.locator("[data-slot=Lunch]")).to_have_css(
        "background-color", "rgb(54, 69, 76)"
    )
    expect(card.locator("[data-slot=Snack]")).to_have_css("background-color", primary)
    screenshot("plan")
    card.locator("[data-plan]").click()
    expect(card.locator(".msg")).to_contain_text("Nicht bestätigt")
    card.locator(".back").click()
    card.locator(".turned [data-mode=shop]").click()
    visible(".back", "[data-all]", "[data-add]")
    expect(card.locator("[data-all]")).to_have_css("color", accent)
    assert card.locator(".photo").bounding_box()["height"] == min(120, actual - 425)
    card.locator("[data-add]").click()
    expect(card.locator(".msg")).to_contain_text("fehlgeschlagen")
    assert page.evaluate("window.scrollY") == 0
    print(f"PASS: popup {width}x{height}, {actual}px card, reopen, actions and theme")


def exercise_start(page, width, height):
    """Only an unused new card follows the next recipe in the week."""
    page.set_viewport_size({"width": width, "height": height})
    page.goto("https://card.invalid/tests/card.html?popup")
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("""() => {
        popup.style.cssText = 'max-width:520px; height:calc(100dvh - 216px); overflow:hidden; margin-block:92px';
        fixture.next = 'dish2';
        reopen({height: 'clamp(400px, 100dvh - 216px, 600px)'});
    }""")
    row = page.locator(".row")
    assert page.locator("ha-card").bounding_box()["height"] == min(height - 216, 600)

    def at(index):
        dish = row.locator(f"[data-dish=dish{index}]")
        expect(dish).to_be_in_viewport(ratio=1)
        if index != 4:
            assert abs(dish.bounding_box()["x"] - row.bounding_box()["x"] - 16) < 1
        expect(row.locator(".turned")).to_have_count(0)
        assert row.locator(".dish").evaluate_all(
            "els => els.map(el => el.dataset.dish)"
        ) == [f"dish{i}" for i in range(5)]

    at(2)
    # A browser re-snap during a width change is not a swipe.
    if width == 360:
        page.evaluate("""() => new Promise(resolve => {
            popup.style.maxWidth = '260px';
            requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
        })""")
    page.evaluate("fixture.next = 'dish3'; fixture.send()")
    at(2)
    # A nonzero automatic position must not override the new plan on reopen.
    page.evaluate("reopen()")
    at(3)
    page.evaluate("popup.style.maxWidth = '520px'; fixture.next = 'dish4'; reopen()")
    at(4)
    page.evaluate("fixture.next = 'unknown'; reopen()")
    at(0)
    page.evaluate("delete fixture.next; reopen()")
    at(0)
    page.evaluate("fixture.next = 'dish2'; fixture.send()")
    at(0)
    page.evaluate("fixture.loading = true; reopen()")
    expect(row).to_have_count(0)
    page.evaluate("fixture.loading = false; fixture.send()")
    at(2)
    page.evaluate("popup.hidden = true; fixture.next = 'dish1'; reopen()")
    page.evaluate("popup.hidden = false")
    at(1)
    # Scroll all the way back: zero is a deliberate position too.
    row.evaluate("""el => new Promise(resolve => {
        el.addEventListener('scroll', () => resolve(), {once:true});
        el.scrollLeft = 0;
    })""")
    page.evaluate("fixture.next = 'dish3'; fixture.send()")
    at(0)
    page.evaluate("reopen()")
    at(0)
    row.locator(".front").first.click()
    row.locator(".turned [data-mode=cook]").click()
    page.locator(".next").click()
    page.evaluate("fixture.next = 'dish4'; reopen()")
    expect(page.locator(".step")).to_contain_text("Schritt 2 von 4")
    page.evaluate("""() => {
        card.remove();
        const now = Date.now();
        Date.now = () => now + 30 * 60 * 1000;
        reopen();
    }""")
    at(4)
    assert page.evaluate("fixture.calls") == []
    print(f"PASS: planned start {width}x{height}, loading, last, swipe, resume, expiry")


def exercise_wish(page, width, height):
    """A fire-dom-event request shows one dish once, before or after the card exists."""
    page.set_viewport_size({"width": width, "height": height})
    page.goto("https://card.invalid/tests/card.html?popup")
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("""() => {
        popup.style.cssText = 'max-width:520px; height:calc(100dvh - 216px); overflow:hidden; margin-block:92px';
        fixture.next = 'dish2';
        reopen({height: 'clamp(400px, 100dvh - 216px, 600px)'});
    }""")
    row = page.locator(".row")
    cook = page.locator(".turned [data-mode=cook]")

    def at(index):
        dish = row.locator(f"[data-dish=dish{index}]")
        expect(dish).to_be_in_viewport(ratio=1)
        if index != 4:
            assert abs(dish.bounding_box()["x"] - row.bounding_box()["x"] - 16) < 1
        # The front of the dish: no back side, cooking mode or link form.
        expect(page.locator(".turned, .step, .back, [data-links]")).to_have_count(0)

    def released():
        page.wait_for_function("wake.requests === wake.releases")

    at(2)
    # Before the card exists, while its catalog is still loading.
    page.evaluate(
        "card.remove(); tap({recipe_id: 'dish3'}); fixture.loading = true; reopen()"
    )
    expect(page.locator(".empty")).to_contain_text("geladen")
    page.evaluate("fixture.loading = false; fixture.send()")
    at(3)
    # Used once: the next card follows the plan again.
    page.evaluate("reopen()")
    at(2)
    # Bubble Card detaches a closed popup and attaches the same card again.
    page.evaluate(
        "popup.remove(); tap({recipe_id: 'dish1'}); document.body.append(popup)"
    )
    at(1)
    page.evaluate("popup.remove(); document.body.append(popup)")
    at(2)

    # It beats a remembered cooking view, which is not restored afterwards.
    row.locator("[data-dish=dish0] .front").click()
    cook.click()
    page.locator(".next").click()
    page.wait_for_function("wake.requests > wake.releases")
    page.evaluate("card.remove(); tap({recipe_id: 'dish4'}); reopen()")
    at(4)
    released()
    requests = page.evaluate("wake.requests")
    page.evaluate("reopen()")
    at(2)

    # A card on the page jumps, even while cooking or showing a back side.
    row.locator("[data-dish=dish0] .front").click()
    cook.click()
    page.wait_for_function("n => wake.requests > n", arg=requests)
    page.evaluate("tap({recipe_id: 'dish3'})")
    at(3)
    released()
    row.locator("[data-dish=dish1] .front").click()
    expect(page.locator(".turned")).to_have_count(1)
    page.evaluate("tap({recipe_id: 'dish2'})")
    at(2)
    # Also a mounted popup that is still hidden; it is used up there.
    page.evaluate("popup.hidden = true; tap({recipe_id: 'dish1'})")
    page.evaluate("popup.hidden = false")
    at(1)
    page.evaluate("fixture.next = 'dish3'; reopen()")
    at(3)
    # A catalog held back during a swipe is applied first.
    assert page.evaluate("""() => {
        card.trackSwipe(true);
        recipes[0].name = 'Neues Curry'; recipes[0].revision = '2:new'; fixture.send();
        const held = !!card.deferred;
        tap({recipe_id: 'dish0'});
        return held && !card.deferred && !card.moving;
    }""")
    at(0)
    expect(row.locator("[data-dish=dish0] .cap b")).to_have_text("Neues Curry")

    # Unknown recipes leave a card as it is, or as it would start anyway.
    page.evaluate("tap({recipe_id: 'missing'})")
    at(0)
    row.locator("[data-dish=dish0] .front").click()
    cook.click()
    page.locator(".next").click()
    page.evaluate("card.remove(); tap({recipe_id: 'missing'}); reopen()")
    expect(page.locator(".step")).to_contain_text("Schritt 2 von 4")
    page.locator(".back").click()
    page.locator(".turned .turn").click()
    page.evaluate("card.remove(); tap({recipe_id: 'missing'}); reopen()")
    at(0)

    # A newer tap without a recipe cancels an unused one.
    page.evaluate("""() => {
        card.remove();
        const now = Date.now();
        Date.now = () => now + 30 * 60 * 1000;
        tap({recipe_id: 'dish4'});
        tap({recipe_id: null});
        fixture.next = 'dish1';
        reopen();
    }""")
    at(1)
    # Still valid after 9 seconds, expired after 10 seconds.
    page.evaluate("""() => {
        card.remove();
        tap({recipe_id: 'dish4'});
        const now = Date.now();
        Date.now = () => now + 9 * 1000;
        reopen();
    }""")
    at(4)
    page.evaluate("""() => {
        card.remove();
        tap({recipe_id: 'dish4'});
        const now = Date.now();
        Date.now = () => now + 10 * 1000;
        fixture.next = 'dish3';
        reopen();
    }""")
    at(3)

    # Optional navigation in the same action, same origin only.
    page.evaluate("""() => {
        window.moves = [];
        window.addEventListener('location-changed', e => moves.push([location.hash, e.detail.replace]));
        tap({recipe_id: 'dish0'}, 'browser_mod');
        for (const navigation_path of ['https://evil.invalid/#kochen', '//evil.invalid/#kochen',
                                       'javascript:alert(1)', 'kochen', 42]) {
            tap({recipe_id: 'dish1', navigation_path});
        }
    }""")
    at(1)
    assert page.evaluate("moves") == []
    page.evaluate("tap({recipe_id: 'dish0', navigation_path: '#kochen'})")
    at(0)
    assert page.evaluate("[moves, location.pathname]") == [
        [["#kochen", False]],
        "/tests/card.html",
    ]
    # The same view written as a full path still uses the card on the page.
    page.evaluate(
        "tap({recipe_id: 'dish1', navigation_path: '/tests/card.html#kochen'})"
    )
    at(1)

    # Another view: the loaded source card here must not take the request.
    row.locator("[data-dish=dish0] .front").click()
    cook.click()
    page.locator(".next").click()
    page.wait_for_function("wake.requests > wake.releases")
    page.evaluate("""() => {
        moves.length = 0;
        tap({recipe_id: 'dish4', navigation_path: '/tests/essen#kochen'});
        fixture.send();
    }""")
    expect(page.locator(".step")).to_contain_text("Schritt 2 von 4")
    assert page.evaluate("[moves, location.pathname]") == [
        [["#kochen", False]],
        "/tests/essen",
    ]
    # The target view mounts its card only after the navigation.
    page.evaluate("fixture.next = 'dish2'; reopen()")
    at(4)
    released()
    # Used exactly once: a later card follows the plan again.
    page.evaluate("reopen()")
    at(2)
    page.evaluate("card.remove()")
    released()
    assert page.evaluate("fixture.calls") == []
    print(
        f"PASS: open request {width}x{height}, before/after card, used once, expiry, unknown, navigation"
    )


def exercise_recreation(page):
    """Only a detached view transfers, and only after a fresh catalog."""
    page.goto("https://card.invalid/tests/card.html?popup")
    page.emulate_media(reduced_motion="reduce")
    popup = page.locator(".bubble-pop-up")
    front = popup.locator("[data-dish=dish0] .front")
    cook = popup.locator(".turned [data-mode=cook]")
    step = popup.locator(".step")
    advance = popup.locator(".next")
    back = popup.locator(".back")
    needs = popup.locator("[data-needs]")

    front.click()
    cook.click()
    advance.click()
    needs.click()
    page.wait_for_function("wake.requests === 1")
    page.evaluate("card.remove(); fixture.loading = true")
    page.wait_for_function("wake.releases === 1")
    page.evaluate("reopen({list:'todo.renamed'})")
    expect(popup.locator(".empty")).to_contain_text("geladen")
    assert page.evaluate("wake.requests") == 1
    page.evaluate("fixture.loading = false; fixture.send()")
    expect(popup.locator(".need .ing")).to_have_count(9)
    page.wait_for_function("wake.requests === 2")
    needs.click()
    expect(step).to_contain_text("Schritt 2 von 4")
    page.evaluate("""() => {
        card.remove();
        recipes[0].steps.unshift({text:'New', heading:''});
        recipes[0].revision = '2:now';
        reopen();
    }""")
    expect(step).to_contain_text("Schritt 3 von 5")
    expect(popup.locator(".notice")).to_contain_text("aktualisiert")
    back.click()
    page.evaluate("reopen()")
    expect(cook).to_be_visible()
    expect(step).to_have_count(0)
    cook.click()
    for _ in range(5):
        advance.click()
    page.evaluate("reopen()")
    expect(step).to_have_count(0)
    expect(cook).to_be_visible()
    popup.locator(".turned .turn").click()
    page.evaluate("reopen()")
    expect(cook).to_have_count(0)
    page.wait_for_function("wake.requests === wake.releases")

    # Different list, same recipe IDs: keep the views and selections separate.
    popup.locator("[data-dish=dish1] .front").click()
    popup.locator(".turned [data-mode=shop]").click()
    first = popup.locator("[data-i='0']")
    first.click()
    page.evaluate("reopen({list:'todo.second'})")
    expect(first).to_have_count(0)
    front.click()
    cook.click()
    advance.click()
    page.evaluate("reopen({})")
    expect(first).to_have_attribute("aria-checked", "false")
    expect(popup.locator(".body h2")).to_have_text("Beerenpfannkuchen")
    page.evaluate("reopen({list:'todo.second'})")
    expect(step).to_contain_text("Schritt 2")
    page.evaluate("recipes[1].revision = '2:new'; reopen({})")
    expect(first).to_have_attribute("aria-checked", "true")
    expect(popup.locator(".msg")).to_contain_text("Rezept geändert")
    page.evaluate("recipes.splice(1, 1); reopen()")
    expect(popup.locator(".top")).to_contain_text("nicht mehr verfügbar")
    page.evaluate("reopen({list:'todo.second'}); card.remove()")
    page.evaluate("""() => {
        const now = Date.now();
        Date.now = () => now + 30 * 60 * 1000;
        reopen();
    }""")
    expect(popup.locator(".turned, .step")).to_have_count(0)
    expect(front).to_be_visible()
    page.wait_for_function("wake.requests === wake.releases")


def exercise_writes(page):
    """A second live card is independent, including during pending requests."""
    page.goto("https://card.invalid/tests/card.html?popup")
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("fixture.pause = true; fixture.reject = false")
    popup = page.locator(".bubble-pop-up")
    popup.locator(".front").first.click()
    popup.locator(".turned [data-mode=shop]").click()
    popup.locator("[data-i='0']").click()
    page.evaluate("""() => {
        const other = makeCard({list:'todo.renamed'});
        other.id = 'other';
        document.body.append(other);
    }""")
    other = page.locator("#other")
    other.locator(".front").first.click()
    other.locator(".turned [data-mode=shop]").click()
    expect(other.locator("[data-i='0']")).to_have_attribute("aria-checked", "true")
    add = popup.locator("[data-add]")
    add.click()
    expect(other.locator("[data-add]")).to_be_disabled()
    page.evaluate("reopen()")
    expect(add).to_be_disabled()
    expect(popup.locator("[data-i='0']")).to_have_attribute("aria-checked", "false")
    page.evaluate("fixture.finish()")
    expect(popup.locator(".msg")).to_contain_text("8 Zutaten")
    expect(add).to_be_disabled()
    expect(other.locator("[data-add]")).to_be_enabled()
    popup.locator(".back").click()
    page.evaluate("reopen()")
    expect(add).to_have_count(0)
    popup.locator(".turned [data-mode=plan]").click()
    popup.locator(".day").nth(1).click()
    popup.locator("[data-slot=Lunch]").click()
    save = popup.locator("[data-plan]")
    save.click()
    page.evaluate("reopen()")
    expect(save).to_be_disabled()
    expect(popup.locator("[data-slot=Lunch]")).to_have_attribute("aria-pressed", "true")
    expect(other.locator("[data-add]")).to_be_enabled()
    page.evaluate("fixture.finish()")
    expect(popup.locator(".msg")).to_contain_text("Eingeplant: Morgen, Mittagessen")
    expect(save).to_be_disabled()
    page.evaluate("reopen()")
    expect(save).to_be_disabled()
    assert page.evaluate("fixture.calls.map(m => m.type)") == [
        "norish/recipes/add",
        "norish/recipes/plan",
    ]
    popup.locator(".back").click()
    page.evaluate("reopen()")
    expect(save).to_have_count(0)
    expect(other.locator("[data-add]")).to_be_enabled()
    page.evaluate("card.remove(); document.querySelector('#other').remove()")
    assert page.evaluate("fixture.stops === fixture.subscriptions.length")


def exercise_imports(page, options, touch):
    """Use only local fixtures, including clipboard contents and progress events."""
    page.set_viewport_size({"width": 390, "height": 680})
    page.goto("https://card.invalid/tests/card.html?popup")
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("""() => {
      document.documentElement.classList.add('dark');
      Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{
        async readText() { if (!fixture.clip) throw Error('denied'); return fixture.clip; }
      }});
      fixture.reject = false;
      card.setConfig({height:600});
      fixture.send([]);
    }""")
    host = page.locator(".bubble-pop-up")
    field = host.locator("[data-links]")
    ai = host.locator("[data-ai]")
    fetch = host.locator("[data-fetch]")
    plus = host.locator("[data-add-link]")
    paste = host.locator("[data-paste]")
    errors = host.locator("[data-errors]")

    def screenshot(view):
        if options.output and touch:
            page.locator("ha-card").first.screenshot(
                path=options.output / f"import-{view}.png"
            )

    def reachable(locator):
        expect(locator).to_be_in_viewport(ratio=1)
        assert locator.evaluate("""el => {
          const box = el.getBoundingClientRect();
          return el.contains(el.getRootNode().elementFromPoint(box.x + box.width/2, box.y + box.height/2));
        }""")

    expect(host.locator(".empty")).to_contain_text("Noch keine")
    plus.click()
    expect(ai).to_have_attribute("aria-checked", "false")
    expect(ai).to_contain_text("Videos")
    expect(fetch).to_be_disabled()
    paste.click()
    expect(field).to_be_focused()
    field.fill("Nur Text, kein Link. javascript:alert(1)")
    expect(fetch).to_be_disabled()
    field.fill(" ".join(f"https://site.invalid/{i}" for i in range(11)))
    expect(fetch).to_be_disabled()
    expect(host.locator(".msg")).to_contain_text("10 Links")
    field.fill("Schau mal:https://rezepte.invalid/suppe.")
    page.evaluate(
        "fixture.clip = '(www.essen.invalid/dal) https://rezepte.invalid/suppe'"
    )
    paste.click()
    expect(fetch).to_have_text("2 Rezepte holen")
    ai.click()
    expect(ai).to_have_attribute("aria-checked", "true")
    field.fill(
        "Zwei Ideen für morgen:\nhttps://rezepte.invalid/suppe\nwww.essen.invalid/dal"
    )
    expect(fetch).to_have_text("2 Rezepte holen")
    text = field.input_value()
    field.focus()
    assert field.evaluate("""el => {
      el.setSelectionRange(4, 7);
      fixture.imports = [{id:'earlier', site:'example.invalid'}];
      fixture.send();
      fixture.complete('earlier','dish2');
      return el.isConnected && el.getRootNode().activeElement === el && el.selectionStart === 4 && el.selectionEnd === 7;
    }""")
    expect(field).to_have_value(text)
    expect(ai).to_have_attribute("aria-checked", "true")
    page.evaluate("reopen()")
    expect(field).to_have_value(text)
    expect(ai).to_have_attribute("aria-checked", "true")
    screenshot("form")
    for height in (400, 500, 600):
        page.set_viewport_size({"width": 352, "height": 650})
        page.evaluate("height => card.setConfig({height})", height)
        reachable(fetch)
        field.focus()
        # Simulate the smaller viewport left above an on-screen keyboard.
        page.set_viewport_size({"width": 352, "height": 266})
        reachable(fetch)
        ai.scroll_into_view_if_needed()
        reachable(ai)
        reachable(fetch)
        expect(field).to_have_value(text)
    page.set_viewport_size({"width": 390, "height": 680})
    page.evaluate("fixture.pause = true")
    fetch.click()
    page.evaluate("reopen()")
    expect(fetch).to_be_disabled()
    page.evaluate("""() => {
        fixture.imports = [{id:'job1',site:'rezepte.invalid'}, {id:'job2',site:'essen.invalid'}];
        fixture.send(); fixture.pause = false; fixture.finish();
    }""")
    assert page.evaluate("fixture.calls") == [
        {
            "type": "norish/recipes/import",
            "entity_id": "todo.renamed",
            "force_ai": True,
            "urls": ["https://rezepte.invalid/suppe", "https://www.essen.invalid/dal"],
        }
    ]
    expect(host.locator(".run")).to_have_count(2)
    screenshot("running")
    page.evaluate("""() => {
      card.remove();
      fixture.imports[0] = {...fixture.imports[0], error:'no_recipe', retryable:true};
      reopen();
      const other = makeCard(); other.id = 'other'; document.body.append(other);
    }""")
    expect(page.locator("#other [data-errors]")).to_have_text("1 Fehler")
    page.evaluate("fixture.complete('job2', 'dish3')")
    expect(host.locator("[data-dish=dish3]")).to_be_in_viewport(ratio=1)
    expect(host.locator("[data-job=job1]")).not_to_be_in_viewport()
    reachable(errors)
    errors.click()
    expect(host.locator(".load")).to_contain_text("kein Rezept gefunden")
    reachable(host.locator("[data-again]"))
    reachable(host.locator("[data-discard]"))
    screenshot("error")
    page.evaluate(
        "document.querySelector('#other').remove(); card.setConfig({height:400})"
    )
    page.set_viewport_size({"width": 352, "height": 450})
    reachable(plus)
    reachable(errors)
    assert host.locator(".top").evaluate(
        "el => el.scrollWidth <= el.clientWidth && el.clientHeight < 90"
    )
    for action, button in (("retry", "again"), ("discard", "discard")):
        control = host.locator(f"[data-{button}]")
        reachable(control)
        control.click()
        assert page.evaluate("fixture.calls.at(-1)") == {
            "type": f"norish/recipes/import_{action}",
            "entity_id": "todo.renamed",
            "job_id": "job1",
        }
    page.evaluate("""() => {
      fixture.imports = [{id:'bad\"<img>',site:'<img onerror=alert()>',error:'<raw server text>'}];
      fixture.send();
    }""")
    expect(host.locator(".load img, [data-again]")).to_have_count(0)
    expect(host.locator(".load")).not_to_contain_text("raw server")
    expect(host.locator(".load")).to_contain_text("<img onerror=alert()>")
    page.evaluate("fixture.complete(fixture.imports[0].id,'dish2',true)")
    expect(host.locator(".notice")).to_contain_text("schon")
    expect(host.locator("[data-dish=dish2]")).to_be_in_viewport(ratio=1)
    page.evaluate("Object.defineProperty(navigator,'clipboard',{value:undefined})")
    plus.click()
    expect(paste).to_have_count(0)
    expect(field).to_have_value("")
    expect(ai).to_have_attribute("aria-checked", "true")
    page.evaluate("fixture.reject = true")
    field.fill("https://cook.invalid/stew")
    fetch.click()
    expect(host.locator(".msg")).to_contain_text("Bestätigung")
    expect(field).to_have_value("https://cook.invalid/stew")
    field.press("Escape")
    expect(plus).to_be_visible()
    page.evaluate("card.hass = {...fixture.hass, language:'en'}")
    for reason, label in (
        ("no_recipe", "No recipe"),
        ("timeout", "timed out"),
        ("unreachable", "unreachable"),
        ("video_disabled", "Video import"),
        ("ai_disabled", "AI is not"),
        ("conflict", "already importing"),
    ):
        page.evaluate(
            "error => { fixture.imports = [{id:'j',site:'example.invalid',error}]; fixture.send(); }",
            reason,
        )
        expect(host.locator(".load")).to_contain_text(label)
    print(
        "PASS: link form, clipboard, cursor, keyboard viewport, errors, safe translations, two cards, resume"
    )


def exercise_import_navigation(page):
    page.goto("https://card.invalid/tests/card.html?popup")
    page.emulate_media(reduced_motion="reduce")
    page.set_viewport_size({"width": 352, "height": 650})
    page.evaluate(
        "fixture.imports = [{id:'j',site:'example.invalid'}]; fixture.next='dish3'; reopen()"
    )
    row = page.locator(".row")
    expect(page.locator("[data-job=j]")).to_be_in_viewport(ratio=1)
    # Leave the scroller in place until the gesture ends; preserve the dish,
    # not the pixel offset of a now-removed leading job tile.
    assert row.evaluate("""el => {
        el.scrollLeft = card.dishOffset(el.querySelector('[data-dish=dish1]'));
        el.dispatchEvent(new Event('scroll'));
        el.dispatchEvent(new Event('touchstart'));
        el.dispatchEvent(new Event('touchmove'));
        fixture.complete('j','dish4');
        const held = el.isConnected;
        el.dispatchEvent(new Event('touchend'));
        return held;
    }""")
    expect(page.locator("[data-job=j]")).to_have_count(0)
    expect(page.locator("[data-dish=dish1]")).to_be_in_viewport(ratio=1)
    page.locator("[data-dish=dish1] .front").click()
    page.evaluate(
        "fixture.imports = [{id:'j'}]; fixture.send(); fixture.complete('j','dish4')"
    )
    expect(page.locator(".turned[data-dish=dish1]")).to_be_in_viewport(ratio=1)
    page.locator(".turned [data-mode=plan]").click()
    assert page.locator("[data-date]").evaluate("""el => {
        fixture.imports = [{id:'j'}]; fixture.send(); fixture.complete('j','dish2');
        return el.isConnected;
    }""")
    page.locator(".back").click()
    page.locator(".turned .turn").click()
    page.locator("[data-add-link]").click()
    expect(page.locator("[data-ai]")).to_have_attribute("aria-checked", "false")
    page.locator("[data-links]").fill("https://draft.invalid")
    page.evaluate("""() => {
        card.remove(); const now = Date.now(); Date.now = () => now + 30*60*1000; reopen();
    }""")
    expect(page.locator("[data-dish=dish3]")).to_be_in_viewport(ratio=1)
    page.locator("[data-add-link]").click()
    expect(page.locator("[data-links]")).to_have_value("")
    print(
        "PASS: imports during swipe, flip, planning, page reset, draft expiry and planned start"
    )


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
    assert row.evaluate("""el => {
        fixture.next = 'dish4';
        fixture.send();
        return el.isConnected && el.scrollLeft > 140;
    }""")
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
    exercise_height(page)
    page.evaluate("card.remove()")
    assert page.evaluate("fixture.stops === fixture.subscriptions.length")
    exercise_modes(page, options, touch)
    sizes = ((360, 640), (390, 844)) if touch else ((1280, 800), (1440, 900))
    for size in sizes:
        exercise_popup(page, options, touch, *size)
        exercise_start(page, *size)
        exercise_wish(page, *size)
    exercise_recreation(page)
    exercise_writes(page)
    exercise_imports(page, options, touch)
    exercise_import_navigation(page)
    assert not errors, errors
    context.close()
    print(
        f"PASS: {name}, {width}px, {'touch swipe' if touch else 'mouse drag'}, navigation, selection, error, success, height, editor, loading/offline/empty (DE/EN), flip, cooking, planning, refresh, visibility, wake locks, recreation, concurrent writes"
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
