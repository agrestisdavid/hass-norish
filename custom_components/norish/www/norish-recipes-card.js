/* Bundled Home Assistant card. No library, resource registration or build required. */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const STYLES = `
:host{display:block;container-type:inline-size;font-family:var(--ha-font-family-body,Roboto,system-ui,sans-serif);color:var(--primary-text-color)}
*{box-sizing:border-box}
ha-card{container-type:size;display:flex;flex-direction:column;height:var(--norish-card-height,560px);overflow:hidden;background:var(--card-background-color);border-radius:var(--ha-card-border-radius,12px);border:1px solid var(--divider-color)}
button{font:inherit;color:inherit;background:none;border:0;padding:0;text-align:left;cursor:pointer}
:focus-visible{outline:3px solid var(--primary-color);outline-offset:-3px}
:is(.main,.next,.add,[aria-pressed=true]):focus-visible{outline-color:var(--text-primary-color);outline-offset:-5px}
.top{display:flex;justify-content:space-between;align-items:center;padding:16px 16px 12px;gap:4px;white-space:nowrap;flex:none}
h2{margin:0;overflow-wrap:anywhere;font-size:22px;font-weight:500;line-height:1.2;text-wrap:balance}
.dim{color:var(--secondary-text-color);font-size:14px}
.row{display:flex;gap:12px;overflow-x:auto;overflow-y:hidden;scroll-snap-type:x mandatory;overscroll-behavior-x:contain;scroll-padding-left:16px;padding:0 16px 16px;scrollbar-width:none;flex:1;min-height:0;cursor:grab;user-select:none;-webkit-user-select:none}
.row.drag{cursor:grabbing;scroll-snap-type:none}.row.drag *{pointer-events:none}
.row::-webkit-scrollbar{display:none}
.front,.photo{background:var(--secondary-text-color)}
.dish{flex:0 0 min(82%,340px);height:100%;scroll-snap-align:start;perspective:1200px}
.flip{position:relative;height:100%;transform-style:preserve-3d;transition:transform .45s cubic-bezier(.3,.7,.3,1)}
.turned .flip{transform:rotateY(180deg)}
.front,.rear{position:absolute;inset:0;border-radius:10px;overflow:hidden;backface-visibility:hidden;-webkit-backface-visibility:hidden}
.front{width:100%;color:#fff;cursor:inherit}
.rear{transform:rotateY(180deg);display:flex;flex-direction:column;padding:8px 14px 14px;background:var(--secondary-background-color)}
.copy{flex:1;min-height:0;overflow:auto;overscroll-behavior-y:contain;margin:2px;overflow-wrap:anywhere}
.copy h2{font-size:20px}
.copy p{margin:8px 0 0;color:var(--secondary-text-color);font-size:15px;line-height:1.45;white-space:pre-line}
.turn{flex:none;align-self:flex-end;width:48px;height:48px;margin-right:-6px;display:grid;place-items:center;border-radius:50%;color:var(--norish-accent-text-color,var(--secondary-text-color))}
.act{flex:none;display:grid;grid-template-columns:28px minmax(0,1fr);overflow-wrap:anywhere;gap:14px;align-items:center;min-height:64px;margin-top:10px;padding:0 16px;border-radius:10px;font-size:17px;font-weight:500;background:var(--norish-secondary-button-background,var(--card-background-color))}
.act svg{color:var(--norish-accent-text-color,var(--primary-color))}
.act.main{background:var(--primary-color);color:var(--text-primary-color)}.act.main svg{color:inherit}
@container (max-height:500px){
 .rear{padding:4px 10px 10px}.turn{height:42px;width:42px}
 .act{min-height:46px;margin-top:6px;gap:8px;padding:0 10px;font-size:16px}
 .copy h2{font-size:18px}
}
@container (max-width:330px){.act{gap:6px;padding:0 8px;font-size:15px}}
@media (prefers-reduced-motion:reduce){.flip{transition:none}}
.sheet{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:16px}
.confirm{flex:none;padding:0 16px 10px}
.sheet h3{margin:20px 0 10px;font-size:16px;font-weight:500;color:var(--norish-accent-text-color,inherit)}
.days{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;margin:0 -16px;padding:0 16px;flex:none}.days::-webkit-scrollbar{display:none}
.day{flex:none;width:60px;min-height:68px;border-radius:10px;text-align:center;background:var(--norish-day-background,var(--secondary-background-color))}
.day b{display:block;font-size:20px;font-weight:500}.day span{font-size:13px}
.slots{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.slots button{overflow-wrap:anywhere;min-height:52px;border-radius:10px;text-align:center;background:var(--norish-meal-background,var(--secondary-background-color))}
.day[aria-pressed=true],.slots [aria-pressed=true]{background:var(--primary-color);color:var(--text-primary-color)}
.other{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:48px;margin-top:8px}
.other input{min-width:0;max-width:60%;min-height:44px;padding:0 10px;font:inherit;font-size:16px;color:inherit;background:var(--norish-day-background,var(--secondary-background-color));border:0;border-radius:8px;color-scheme:inherit}
@container (max-height:500px){
 .sheet{padding-block:8px}.sheet h2{font-size:18px}.sheet h3{margin:8px 0 4px;font-size:15px}
 .day{min-height:56px}.other{margin-top:4px;min-height:44px}.slots button{min-height:44px}
}
.notice{padding:6px 16px;font-size:14px;color:var(--secondary-text-color)}
.sheet .notice{padding:6px 0}
.cookbar{display:flex;justify-content:space-between;align-items:center}
.cookbar .link{min-height:52px;padding:0 16px;color:var(--norish-accent-text-color,var(--primary-color));font-weight:500}
.steps{display:flex;gap:min(4px,calc(35cqi / var(--count)));padding:12px 16px 0;flex:none}.steps i{flex:1;height:4px;border-radius:2px;background:var(--divider-color)}.steps i.on{background:var(--primary-color)}
.step{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;white-space:pre-line;padding:20px 16px;touch-action:pan-y}
.step h3{margin:12px 0 0;font-size:18px;color:var(--norish-accent-text-color,var(--primary-color));overflow-wrap:anywhere}
.step p{margin:8px 0 0;font-size:clamp(22px,6.4cqi,34px);line-height:1.35;overflow-wrap:anywhere}
.need .ing{cursor:default;grid-template-columns:minmax(0,1fr) auto}.need{padding:4px 16px 0}
.walk{flex:none;display:grid;grid-template-columns:1fr 2fr;gap:10px;padding:0 16px 16px}
.walk button{overflow-wrap:anywhere;min-height:60px;border-radius:10px;text-align:center;font-weight:500;font-size:17px;background:var(--norish-secondary-button-background,var(--secondary-background-color));color:var(--norish-accent-text-color,inherit)}
.walk .next{background:var(--primary-color);color:var(--text-primary-color)}
.walk button:disabled{opacity:.4;cursor:default}
.dish img,.photo img{width:100%;height:100%;object-fit:cover;display:block}
.cap{position:absolute;inset:auto 0 0;padding:56px 16px 14px;background:linear-gradient(transparent,rgba(0,0,0,.8))}
.cap b{overflow-wrap:anywhere;display:block;font-size:20px;font-weight:500;line-height:1.25}
.cap span{font-size:14px;opacity:.9}
.open{flex:1;min-height:0;display:flex;flex-direction:column}
.bar{flex:none;border-bottom:1px solid var(--divider-color)}
.back{display:flex;align-items:center;gap:6px;min-height:52px;padding:0 18px 0 10px;font-weight:500;color:var(--norish-accent-text-color,var(--primary-color))}
/* Use the resolved card content height (outer height minus two 1px borders). */
.photo{position:relative;flex:none;height:clamp(48px,100cqh - 423px,120px)}
.body{flex:1;min-height:0;padding:14px 16px 10px;display:flex;flex-direction:column;min-width:0}
.body h2{margin-bottom:4px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;flex:none}
.pick{display:flex;justify-content:space-between;align-items:center;margin-top:4px;min-height:44px;flex:none}
.pick button{color:var(--norish-accent-text-color,var(--primary-color));min-height:44px;padding:0 4px;font-size:14px;font-weight:500}
ul{list-style:none;margin:0;padding:0;flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain}
.sec{overflow-wrap:anywhere;padding:14px 0 4px;font-size:14px;font-weight:500;color:var(--norish-accent-text-color,var(--secondary-text-color))}
.ing{display:grid;overflow-wrap:anywhere;grid-template-columns:28px minmax(0,1fr) auto;gap:12px;align-items:center;width:100%;min-height:48px;border-top:1px solid var(--divider-color)}
.box{width:24px;height:24px;border-radius:5px;border:2px solid var(--secondary-text-color);display:grid;place-items:center;color:var(--text-primary-color)}
[aria-checked=true] .box{background:var(--primary-color);border-color:var(--primary-color)}
[aria-checked=false] .box svg{display:none}
[aria-checked=false] .n{color:var(--secondary-text-color)}
.amt{max-width:90px;color:var(--secondary-text-color);font-variant-numeric:tabular-nums}
.add{flex:none;margin-top:10px;width:100%;min-height:52px;border-radius:10px;text-align:center;font-weight:500;background:var(--primary-color);color:var(--text-primary-color)}
.add:disabled{background:var(--divider-color);color:var(--secondary-text-color);cursor:default}
.msg{flex:none;min-height:20px;max-height:40px;line-height:20px;overflow:auto;margin-top:8px;text-align:center;font-size:14px}
.error{color:var(--error-color)}
.nav{display:none;gap:4px}.nav button{width:44px;height:44px;border-radius:50%;display:grid;place-items:center}.nav button:hover{background:var(--divider-color)}
.nav button:last-child svg{transform:scaleX(-1)}
@media (hover:hover){.nav{display:flex}.top{padding:10px 10px 8px 16px}}
.tools{display:flex;align-items:center;gap:4px}
.plus{display:flex;align-items:center;gap:6px;min-height:44px;padding:0 14px 0 10px;border-radius:22px;font-size:15px;font-weight:500;white-space:nowrap;color:var(--norish-accent-text-color,var(--primary-color));background:var(--norish-secondary-button-background,var(--secondary-background-color))}
.links{display:block;width:100%;min-height:104px;margin-top:14px;padding:12px;resize:none;font:inherit;font-size:16px;line-height:1.4;overflow-wrap:anywhere;color:inherit;background:var(--norish-day-background,var(--secondary-background-color));border:0;border-radius:10px}
.hint{margin:8px 0 0;font-size:14px;line-height:1.4;color:var(--secondary-text-color)}
.paste{margin-top:10px;min-height:48px;padding:0 16px;border-radius:10px;font-weight:500;background:var(--norish-secondary-button-background,var(--secondary-background-color));color:var(--norish-accent-text-color,inherit)}
.ai{display:grid;grid-template-columns:minmax(0,1fr) 52px;gap:12px;align-items:center;width:100%;min-height:56px;margin-top:14px}
.ai b{display:block;font-weight:500}.ai small{display:block;margin-top:2px;font-size:14px;line-height:1.35;color:var(--secondary-text-color)}
.sw{width:52px;height:32px;padding:4px;border-radius:16px;background:var(--secondary-text-color);transition:background .15s}
.sw i{display:block;width:24px;height:24px;border-radius:50%;background:var(--card-background-color);transition:transform .15s}
[aria-checked=true] .sw{background:var(--primary-color)}[aria-checked=true] .sw i{transform:translateX(20px)}
@media (prefers-reduced-motion:reduce){.sw,.sw i{transition:none}}
.load{display:flex;flex-direction:column;height:100%;padding:18px 16px 16px;border-radius:10px;background:var(--norish-day-background,var(--secondary-background-color));min-height:0}
.load h2{font-size:20px}.load p{margin:8px 0 0;font-size:15px;line-height:1.4;color:var(--secondary-text-color);overflow-wrap:anywhere}
.load .act{display:block;text-align:center;margin-top:8px;min-height:46px}.load .info{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding-bottom:8px}
.run{flex:none;height:4px;margin-top:auto;border-radius:2px;overflow:hidden;background:var(--divider-color)}
.run i{display:block;width:35%;height:100%;border-radius:2px;background:var(--primary-color);animation:run 1.6s ease-in-out infinite alternate}
@keyframes run{to{transform:translateX(186%)}}
@media (prefers-reduced-motion:reduce){.run i{animation:none;width:100%}}
.summary{min-width:0}.summary h2,.summary .dim{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.summary button{max-width:100%;text-decoration:underline;min-height:24px}
.link-form{container-type:size;display:flex;flex-direction:column;flex:none;height:100%}
.link-form .msg:empty{display:none}
@container (max-height:500px){
 .links{min-height:72px;margin-top:8px;padding:8px}.hint{margin-top:4px}
 .ai,.paste{margin-top:6px}.paste,.link-form .back{min-height:44px}
 .load{padding:12px}.load h2{font-size:18px}
}
@container (max-height:320px){
 .link-form .sheet{padding-block:4px}.link-form .sheet h2{display:none}
 .link-form .links{margin:0;min-height:56px}.link-form .add{margin-top:4px;min-height:44px}
}
@container (max-width:360px){.plus{padding:0 10px 0 6px;gap:2px}.top .nav,.tools{gap:0}}
.empty{margin:auto;padding:32px 16px;text-align:center}
@container (min-width:640px){
 .open{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);grid-template-rows:minmax(0,1fr)}
 .open .photo{height:auto}.open .photo img{position:absolute;inset:0}
}`;
const TICK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5"><path d="M4 12.5l5.5 5.5L20 7"/></svg>';
const BACK = '<svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M15 5l-7 7 7 7"/></svg>';


const icon = d => `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const POT = icon('<path d="M5 10h14v7a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3zM2.5 12H5M19 12h2.5M9 3.5c-1 1.2 1 2 0 3.5M14 3.5c-1 1.2 1 2 0 3.5"/>');
const DATE = icon('<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M8.5 3v4M15.5 3v4"/>');
const CART = icon('<path d="M3 4h2.5l2.2 11h10l2-8H6.3"/><circle cx="9" cy="19" r="1.3"/><circle cx="16.5" cy="19" r="1.3"/>');
const CLOSE = icon('<path d="M6 6l12 12M18 6L6 18"/>');
const PLUS = icon('<path d="M12 5v14M5 12h14"/>');
const MAX_LINKS = 10;
let preferAI = false; // Page lifetime only. Never persist URLs or preferences in storage.

function findLinks(text) {
  const links = new Set();
  for (const match of text.matchAll(/(?:^|[^\w/@])((?:https?:\/\/|www\.)[^\s<>"“”„»«]+)/gi)) {
    let link = match[1].replace(/[.,;:!'’\]}]+$/, '');
    if (link.endsWith(')') && !link.includes('(')) link = link.replace(/\)+$/, '');
    try {
      const url = new URL(/^www\./i.test(link) ? 'https://' + link : link);
      if (!url.username && !url.password) links.add(url.href);
    } catch { /* Not a web address. */ }
    if (links.size > MAX_LINKS) break;
  }
  return [...links];
}

// A popup may be taller than the visual viewport above the on-screen keyboard.
// Keep Back and Get recipe inside the visible part, with a scrolling middle.
function fitLinkForm(card, form) {
  const viewport = window.visualViewport || window;
  const fit = () => {
    const box = card.getBoundingClientRect();
    const top = viewport.offsetTop || 0;
    const inset = Math.max(0, top - box.top);
    const bottom = Math.max(0, box.bottom - top - (viewport.height || window.innerHeight));
    form.style.marginTop = inset + 'px';
    form.style.height = Math.min(card.clientHeight, Math.max(180, card.clientHeight - inset - bottom)) + 'px';
  };
  const observer = new ResizeObserver(fit);
  observer.observe(card);
  viewport.addEventListener('resize', fit);
  viewport.addEventListener('scroll', fit);
  if (viewport !== window) window.addEventListener('scroll', fit);
  fit();
  return () => {
    observer.disconnect();
    viewport.removeEventListener('resize', fit);
    viewport.removeEventListener('scroll', fit);
    if (viewport !== window) window.removeEventListener('scroll', fit);
  };
}
const SLOTS = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
// Date-only calendar values, independent of the browser's zone and DST.
const iso = d => d.toISOString().slice(0, 10);

const messages = {
  de: {
    link: 'Link', addTitle: 'Rezept aus Link', linkLabel: 'Link zum Rezept',
    linkHint: 'Rezeptseite, Instagram, TikTok oder YouTube. Mehrere Links gehen auch.',
    ai: 'Immer mit KI auslesen', aiOff: 'Aus: KI nur, wenn die Seite kein lesbares Rezept hat, und bei Videos.', aiOn: 'Dauert länger, hilft bei unvollständigen Seiten.',
    paste: 'Aus Zwischenablage einfügen', fetch: n => n > 1 ? n + ' Rezepte holen' : 'Rezept holen', noLink: 'Darin steckt kein Link.',
    loadingRecipe: 'Rezept wird geholt', loadingNote: 'Videos können etwas länger dauern. Du kannst das Fenster schließen.',
    failedRecipe: 'Das hat nicht geklappt', again: 'Noch einmal', discard: 'Verwerfen',
    exists: 'Dieses Rezept hast du schon.', failures: n => n + ' Fehler',
    import_limit: 'Maximal 10 Links. Verwirf bei Bedarf alte Fehler.', import_duplicate: 'Diese Links sind schon in der Übersicht.',
    invalid_url: 'Bitte einen gültigen Weblink mit höchstens 2048 Zeichen angeben.',
    no_recipe: 'Auf dieser Seite wurde kein Rezept gefunden.', unreachable: 'Die Seite ist nicht erreichbar.',
    ai_disabled: 'KI ist in Norish nicht aktiviert.', video_disabled: 'Videoimport ist in Norish nicht aktiviert.',
    disabled: 'KI oder Videoimport ist in Norish nicht aktiviert.', timeout: 'Zeitüberschreitung beim Import.',
    failed: 'Das Rezept konnte nicht geladen werden.', uncertain: 'Keine Bestätigung. Bitte zuerst in Norish prüfen.',
    not_found: 'Import nicht mehr auffindbar. Bitte in Norish prüfen.', rate_limit: 'Zu viele Anfragen. Bitte später erneut versuchen.',
    conflict: 'Norish importiert diesen Link bereits.', refresh_failed: 'Rezept gespeichert. Bitte erneut laden.',
    cook: 'Jetzt kochen', plan: 'Später kochen', shop: 'Zur Einkaufsliste', turn: 'Zurückdrehen',
    slots: { Breakfast: 'Frühstück', Lunch: 'Mittagessen', Dinner: 'Abendessen', Snack: 'Snack' },
    day: 'Wann?', meal: 'Welche Mahlzeit?', other: 'Anderer Tag', today: 'Heute', tomorrow: 'Morgen',
    save: 'Einplanen', saving: 'Wird eingeplant …', planFailure: 'Nicht bestätigt. Bitte zuerst in Norish prüfen.',
    refresh: 'Eingeplant. Kalender wird später aktualisiert.', invalid_plan: 'Bitte Datum prüfen.',
    removed: 'Rezept nicht mehr verfügbar.', changed: 'Rezept aktualisiert.',
    planned: (d, s) => 'Eingeplant: ' + d + ', ' + s,
    step: (n, m) => 'Schritt ' + n + ' von ' + m, prev: 'Zurück', nextStep: 'Weiter', done: 'Fertig',
    exit: 'Beenden', needs: 'Zutaten', toStep: 'Zum Schritt', noSteps: 'Dieses Rezept hat in Norish keine Kochschritte.',
    title: 'Rezepte', count: n => n === 1 ? '1 Gericht' : n + ' Gerichte',
    minutes: n => n + ' Min.', servings: n => n + (n === 1 ? ' Portion' : ' Portionen'),
    loading: 'Rezepte werden geladen …', empty: 'Noch keine Rezepte. Füge dein erstes Gericht über + Link hinzu.',
    previous: 'Vorherige Gerichte', next: 'Weitere Gerichte', back: 'Zurück',
    select: 'Was fehlt dir?', all: 'Alle auswählen', none: 'Alle abwählen',
    busy: 'Wird hinzugefügt …', zero: 'Keine Zutat ausgewählt',
    add: n => n + (n === 1 ? ' Zutat' : ' Zutaten') + ' auf die Einkaufsliste',
    added: n => n + (n === 1 ? ' Zutat steht' : ' Zutaten stehen') + ' auf der Einkaufsliste',
    failure: 'Hinzufügen fehlgeschlagen. Auswahl beibehalten.',
    stale_recipe: 'Rezept geändert. Bitte Auswahl prüfen.',
    invalid_target: 'Norish-Einkaufsliste nicht verfügbar. Bitte Liste und Berechtigungen prüfen.',
    unavailable: 'Norish ist nicht erreichbar. Die Rezepte werden automatisch erneut abgerufen.',
    connection: 'Rezepte konnten nicht geladen werden.', retry: 'Erneut versuchen',
    list: 'Norish-Einkaufsliste', automatic: 'Automatisch (unsortiert)', height: 'Kartenhöhe (px oder CSS-Länge)',
    invalidHeight: 'height: Ganze Zahl ab 400 oder CSS-Länge angeben, z. B. 75dvh.',
    description: 'Rezepte kochen, einplanen oder Zutaten zur Einkaufsliste hinzufügen.',
  },
  en: {
    link: 'Link', addTitle: 'Recipe from link', linkLabel: 'Recipe link',
    linkHint: 'A recipe page, Instagram, TikTok or YouTube. Several links work too.',
    ai: 'Always read with AI', aiOff: 'Off: AI only for videos and pages without a readable recipe.', aiOn: 'Takes longer, helps with incomplete pages.',
    paste: 'Paste from clipboard', fetch: n => n > 1 ? 'Get ' + n + ' recipes' : 'Get recipe', noLink: 'No link found in this text.',
    loadingRecipe: 'Getting recipe', loadingNote: 'Videos may take longer. You can close this window.',
    failedRecipe: 'That did not work', again: 'Try again', discard: 'Discard',
    exists: 'You already have this recipe.', failures: n => n + (n === 1 ? ' error' : ' errors'),
    import_limit: 'Up to 10 links. Discard old errors if needed.', import_duplicate: 'These links are already in the overview.',
    invalid_url: 'Enter a valid web link of up to 2048 characters.',
    no_recipe: 'No recipe found on this page.', unreachable: 'The page is unreachable.',
    ai_disabled: 'AI is not enabled in Norish.', video_disabled: 'Video import is not enabled in Norish.',
    disabled: 'AI or video import is not enabled in Norish.', timeout: 'The import timed out.',
    failed: 'Could not load this recipe.', uncertain: 'No confirmation. Check Norish first.',
    not_found: 'Import not found. Please check Norish.', rate_limit: 'Too many requests. Please try again later.',
    conflict: 'Norish is already importing this link.', refresh_failed: 'Recipe saved. Please reload it.',
    cook: 'Cook now', plan: 'Cook later', shop: 'To shopping list', turn: 'Turn back',
    slots: { Breakfast: 'Breakfast', Lunch: 'Lunch', Dinner: 'Dinner', Snack: 'Snack' },
    day: 'When?', meal: 'Which meal?', other: 'Another day', today: 'Today', tomorrow: 'Tomorrow',
    save: 'Add to plan', saving: 'Adding …', planFailure: 'Not confirmed. Check Norish before retrying.',
    refresh: 'Planned. The calendar will refresh later.', invalid_plan: 'Check the date.',
    removed: 'Recipe no longer available.', changed: 'Recipe updated.',
    planned: (d, s) => 'Planned: ' + d + ', ' + s,
    step: (n, m) => 'Step ' + n + ' of ' + m, prev: 'Back', nextStep: 'Next', done: 'Done',
    exit: 'Exit', needs: 'Ingredients', toStep: 'Back to step', noSteps: 'This recipe has no cooking steps in Norish.',
    title: 'Recipes', count: n => n === 1 ? '1 dish' : n + ' dishes',
    minutes: n => n + ' min', servings: n => n + (n === 1 ? ' serving' : ' servings'),
    loading: 'Loading recipes …', empty: 'No recipes yet. Add your first dish with + Link.',
    previous: 'Previous dishes', next: 'More dishes', back: 'Back',
    select: 'What do you need?', all: 'Select all', none: 'Deselect all',
    busy: 'Adding …', zero: 'No ingredients selected',
    add: n => 'Add ' + n + (n === 1 ? ' ingredient' : ' ingredients') + ' to shopping list',
    added: n => n + (n === 1 ? ' ingredient' : ' ingredients') + ' added to shopping list',
    failure: 'Unable to add items. Your selection has been kept.',
    stale_recipe: 'Recipe changed. Check your selection.',
    invalid_target: 'Norish shopping list unavailable. Check the list and permissions.',
    unavailable: 'Norish is unreachable. The card will try again automatically.',
    connection: 'Could not load recipes.', retry: 'Retry',
    list: 'Norish shopping list', automatic: 'Automatic (unsorted)', height: 'Card height (px or CSS length)',
    invalidHeight: 'height: Enter an integer of at least 400 or a CSS length, e.g. 75dvh.',
    description: 'Cook recipes, plan meals or add ingredients to your shopping list.',
  },
};
const importErrors = new Set(['invalid_url', 'import_limit', 'import_duplicate', 'no_recipe', 'unreachable',
  'ai_disabled', 'video_disabled', 'disabled', 'timeout', 'not_found', 'uncertain', 'rate_limit',
  'conflict', 'refresh_failed', 'invalid_target']);
const language = hass => (hass?.language || navigator.language).startsWith('de') ? 'de' : 'en';
const motion = () => matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth';
const color = r => /^#[0-9a-f]{6}$/i.test(r.color) ? 'background:' + r.color : '';
const photo = r => r.img?.startsWith('/local/norish_images/')
  ? '<img src="' + esc(r.img) + '" alt="" draggable="false" loading="lazy">' : '';

const DEFAULT_HEIGHT = 560;

function cardHeight(height) {
  if (Number.isInteger(height) && height >= 400) return height + 'px';
  if (typeof height !== 'string') return null;
  const value = height.trim();
  // height also accepts keywords, percentages and deferred substitutions.
  // Leave unit and expression validation to the browser, but require a
  // dimension, closed parentheses and only ordinary length math.
  if (!/^[a-z0-9.,+*/()\s-]+$/i.test(value) || value.includes('/*') || !/\d[a-z]+\b/i.test(value) ||
      value.split('(').length !== value.split(')').length ||
      (value.match(/[a-z-]+\(/gi) || []).some(fn => !/^(calc|min|max|clamp)\($/i.test(fn))) return null;
  return CSS.supports('height', value) ? value : null;
}

// A popup may slide off screen or become hidden without disconnecting the card.
function keepScreenOn(card) {
  if (!window.isSecureContext || !navigator.wakeLock) return () => {};
  let inView = false, active = true, denied = false, request, lock;
  const parents = [];
  for (let node = card; node; node = node.assignedSlot || node.parentElement || node.getRootNode().host) {
    parents.push(node);
  }
  const release = sentinel => sentinel?.release().catch(() => {});
  const sync = async () => {
    const visible = active && inView && !document.hidden && document.visibilityState === 'visible' &&
      !parents.some(el => el.matches('[hidden],[inert],[aria-hidden="true"],.bubble-pop-up.is-closing')) &&
      card.checkVisibility?.({ opacityProperty: true, visibilityProperty: true }) !== false;
    if (!visible) {
      request = null;
      denied = false;
      release(lock);
      lock = null;
      return;
    }
    if (request || lock || denied) return;
    const token = request = {};
    try {
      const sentinel = await navigator.wakeLock.request('screen');
      // The card may already be gone, or a new request may have superseded us.
      if (request !== token) return release(sentinel);
      lock = sentinel;
      sentinel.addEventListener('release', () => {
        if (lock === sentinel) lock = null;
      }, { once: true });
    } catch {
      // Don't re-prompt on every style change. A new visibility cycle can retry.
      if (request === token) denied = true;
    } finally {
      if (request === token) request = null;
    }
  };
  const observer = new IntersectionObserver(entries => {
    const entry = entries.at(-1);
    inView = entry.isIntersecting && entry.intersectionRatio > 0;
    sync();
  }, { threshold: 0.001 });
  observer.observe(card);
  const changes = new MutationObserver(sync);
  for (const el of parents) {
    changes.observe(el, { attributeFilter: ['class', 'style', 'hidden', 'inert', 'aria-hidden'] });
  }
  document.addEventListener('visibilitychange', sync);
  return () => {
    active = false;
    observer.disconnect();
    changes.disconnect();
    document.removeEventListener('visibilitychange', sync);
    sync();
  };
}

// A closed popup hands off its view once, never to an already mounted card.
// A short interruption should not cost a cook their place; a later visit
// should not start an old recipe (and request a screen lock) unexpectedly.
const paused = new Map();
const RESUME_MS = 30 * 60 * 1000;

// Writes outlive the element that submitted them. Only the matching controls
// are locked; live cards keep their own navigation and selections.
const pendingWrites = new Set();
const writeChanges = new EventTarget();
function setWriting(key, busy) {
  if (busy) pendingWrites.add(key); else pendingWrites.delete(key);
  writeChanges.dispatchEvent(new CustomEvent('change', { detail: key }));
}

// Another card can ask for one recipe with Home Assistant's fire-dom-event
// action. Cards already on the page with a catalog jump to it; otherwise the
// next card to load its catalog takes the request. Used once, never stored.
const OPEN_KEY = 'norish-recipes-card';
const OPEN_MS = 10 * 1000;
const liveCards = new Set();
let wish = null;

// apply returns whether a card had a catalog to decide the request.
function takeWish(apply) {
  if (wish && Date.now() >= wish.until) wish = null;
  return !!wish && apply(wish.id);
}

// A navigation_path within Home Assistant, or null.
function destination(path) {
  if (typeof path !== 'string' || !/^[#/]/.test(path)) return null;
  try {
    const url = new URL(path, location.href);
    return url.origin === location.origin ? url : null;
  } catch { return null; }
}

// The same navigation as Home Assistant's navigate action.
function navigate(url) {
  history.pushState(null, '', url.href);
  window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false }, composed: true }));
}

function openRecipe(event) {
  const request = event.detail?.[OPEN_KEY];
  if (!request || typeof request !== 'object') return;
  let id = request.recipe_id;
  if (typeof id === 'number' && Number.isFinite(id)) id = String(id);
  // A newer tap always replaces an older, unused request.
  wish = typeof id === 'string' && id.trim() ? { id: id.trim(), until: Date.now() + OPEN_MS } : null;
  const url = destination(request.navigation_path);
  // Another view: cards here are about to go. Keep the request for the card
  // that mounts there; a hash on this view (a popup) still uses cards here.
  if (!url || url.pathname === location.pathname) {
    let taken = false;
    for (const card of liveCards) if (takeWish(id => card.receiveWish(id))) taken = true;
    if (taken) wish = null;
  }
  if (url) navigate(url);
}

class NorishRecipesCard extends HTMLElement {
  static getConfigElement() { return document.createElement('norish-recipes-editor'); }
  static getStubConfig() { return { height: DEFAULT_HEIGHT }; }
  getCardSize() { return Math.ceil(this.height / 50); }
  getGridOptions() { return { columns: 12, rows: Math.ceil((this.height + 8) / 64) }; }

  constructor() {
    super();
    this.attachShadow({ mode: 'open' }).innerHTML = `<style>${STYLES}</style><ha-card></ha-card>`;
    this.card = this.shadowRoot.querySelector('ha-card');
    this.card.addEventListener('click', e => this.handleClick(e.target.closest('button')));
    this.card.addEventListener('input', e => {
      if ('links' in e.target.dataset) {
        this.draft.text = e.target.value;
        this.draft.error = '';
        this.updateLinks();
      }
      if ('date' in e.target.dataset) this.selectPlan({ date: e.target.value });
    });
    this.card.addEventListener('keydown', e => {
      if (e.key === 'Escape' && (this.open || this.turned || this.mode === 'add')) {
        e.stopPropagation();
        if (this.open || this.mode === 'add') this.leave(); else this.turn(null);
      }
    });
    this.height = DEFAULT_HEIGHT;
    this.state = 'loading';
    this.resetView();
    this.onWriteChange = ({ detail }) => {
      if (this.state || detail !== this.writeKey) return;
      if (this.mode === 'add') {
        if (this.draft.sent) {
          this.x = 0;
          this.leave();
        } else this.updateLinks();
      } else if (this.mode === 'plan') this.updatePlan();
      else this.draw();
    };
  }

  get writeKey() { return JSON.stringify([this.target, this.open, this.mode]); }

  resetView() {
    this.target = this.turned = this.open = this.mode = this.plan = null;
    this.plans = new Map();
    this.recipes = [];
    this.imports = [];
    this.draft = { text: '', forceAI: preferAI };
    this.importNote = '';
    this.moving = this.touching = false;
    this.deferred = null;
    clearTimeout(this.settleTimer);
    this.excluded = new Map();
    this.x = this.at = this.stepScroll = 0;
    this.needs = this.changed = this.browsed = false;
    this.startId = undefined; // Wait for the first non-empty catalog.
  }

  pauseView() {
    // Don't overwrite a closed popup with an untouched dashboard card.
    if (this.target && this.browsed) {
      const { turned, open, mode, at, needs, stepScroll, changed, x, plans, excluded } = this;
      paused.set(this.target, {
        until: Date.now() + RESUME_MS,
        recipe: this.recipes.find(r => r.id === open),
        view: { turned, open, mode, at, needs, stepScroll, changed, x, plans, excluded, draft: this.draft },
      });
    }
    // Transfer, don't copy: a pending response still updates its original form.
    this.resetView();
  }

  resumeView(target) {
    if (this.target) this.pauseView();
    this.target = target;
    const saved = paused.get(target);
    paused.delete(target);
    if (!saved || Date.now() >= saved.until) return;
    Object.assign(this, saved.view);
    this.browsed = true;
    if (this.mode === 'plan') this.plan = this.plans.get(this.open);
    if (this.mode === 'add' && this.draft.sent) {
      this.mode = null;
      this.x = 0;
    }
    return saved.recipe;
  }

  setConfig(config) {
    const height = config.height ?? DEFAULT_HEIGHT;
    const css = cardHeight(height);
    if (!css) throw new Error(messages[language(this._hass)].invalidHeight);
    // HA asks for numeric layout estimates even before the card is mounted.
    this.height = typeof height === 'number' ? height : DEFAULT_HEIGHT;
    this.style.setProperty('--norish-card-height', css);
    const subscribe = !this.config || this.config.list !== config.list;
    this.config = { ...config };
    if (subscribe) this.subscribe();
  }

  set hass(value) {
    const reconnect = value.connection !== this._hass?.connection || this.lang !== language(value);
    this._hass = value;
    this.lang = language(value);
    if (reconnect) this.subscribe();
  }

  connectedCallback() {
    liveCards.add(this);
    writeChanges.addEventListener('change', this.onWriteChange);
    this.subscribe();
  }

  disconnectedCallback() {
    liveCards.delete(this);
    writeChanges.removeEventListener('change', this.onWriteChange);
    this.unsubscribe();
    this.stopWake();
    this.stopRowObserver();
    this.stopFit?.();
    this.pauseView();
  }

  stopWake() {
    this.releaseWake?.();
    this.releaseWake = null;
  }

  unsubscribe() {
    this.subscription = null;
    this.stop?.();
    this.stop = null;
  }

  async subscribe() {
    this.unsubscribe();
    if (!this.isConnected || !this._hass || !this.config) return;
    const token = this.subscription = {};
    this.state = 'loading';
    this.draw();
    try {
      const stop = await this._hass.connection.subscribeMessage(event => {
        if (this.subscription !== token) return;
        this.updateCatalog(event);
      }, {
        type: 'norish/recipes/subscribe', language: this.lang,
        ...(this.config.list && { entity_id: this.config.list }),
      });
      if (this.subscription === token) this.stop = stop;
      else stop();
    } catch {
      if (this.subscription !== token) return;
      this.state = 'connection';
      this.draw();
    }
  }

  updateCatalog(event, afterSwipe = false) {
    const { entity_id, status, recipes, next_recipe_id, imports = [], import_result } = event;
    const oldState = this.state;
    const sameList = this.target === entity_id;
    if (sameList && this.moving && !this.mode && status === 'ready') {
      // Do not tear down the native scroller or jump after the gesture ends.
      this.deferred = event;
      return;
    }
    this.deferred = null;
    if (sameList && this.mode === 'add' && !oldState && ['loading', 'unavailable'].includes(status)) return;
    this.state = !imports.length && (status === 'loading' || status === 'unavailable') ? status :
      !entity_id ? 'invalid_target' : recipes.length || imports.length || status === 'ready' ? null : 'loading';
    // An empty loading event isn't a deletion. Wait for the resolved list
    // and its current catalog before restoring or requesting a wake lock.
    if (this.state) {
      if (this.state === 'invalid_target') this.resetView();
      return this.draw();
    }
    // A plan-only update must not replace the row in the middle of a swipe.
    if (sameList && !oldState && !this.open && !import_result &&
        JSON.stringify(imports) === JSON.stringify(this.imports) && recipes.length === this.recipes.length &&
        recipes.every((r, i) => {
          const old = this.recipes[i];
          return old.id === r.id && old.revision === r.revision && old.img === r.img;
        })) return;
    const before = sameList ? this.recipes.find(r => r.id === this.open) : this.resumeView(entity_id);
    this.imports = imports;
    this.recipes = recipes;
    const current = new Map(recipes.map(r => [r.id, r]));
    if (this.startId === undefined && recipes.length) {
      this.startId = !imports.length && !this.browsed && current.has(next_recipe_id) ? next_recipe_id : null;
    }
    for (const [id, choice] of this.excluded) {
      if (choice.revision !== current.get(id)?.revision) this.excluded.delete(id);
    }
    for (const id of this.plans.keys()) if (!current.has(id)) this.plans.delete(id);
    // The first catalog decides a waiting request; it beats a resumed view and the plan.
    if ((!sameList || oldState) && takeWish(id => this.showRecipe(id))) wish = null;
    if (sameList && !oldState && this.mode === 'add') return;
    if (sameList && !this.mode && !this.turned && !oldState) {
      if (afterSwipe) {
        // Keep the same dish in view even if tiles were inserted or removed before it.
        const row = this.card.querySelector('.row');
        const tiles = Array.from(row?.children || []);
        const anchor = tiles.find(tile => this.dishOffset(tile) >= row.scrollLeft - 1);
        this.startId = anchor?.dataset.dish;
      } else if (import_result && current.has(import_result.recipe_id)) {
        this.startId = import_result.recipe_id;
        this.importNote = import_result.exists ? this.t.exists : '';
      }
    }
    this.removed = this.turned && !current.has(this.turned);
    if (this.removed) this.turned = this.open = this.mode = null;

    const recipe = current.get(this.open);
    // Don't replace a picker, a scrolled step or a selection for unrelated updates.
    if (sameList && !oldState && recipe && before?.revision === recipe.revision) return;
    if (recipe && before && before.revision !== recipe.revision) {
      this.changed = true;
      if (this.mode === 'cook') {
        const previous = before.steps?.[this.at];
        const steps = recipe.steps || [];
        const matches = s => previous && s?.text === previous.text && s.heading === previous.heading;
        const match = matches(steps[this.at]) ? this.at : steps.findIndex(matches);
        this.at = match < 0 ? Math.max(0, Math.min(this.at, steps.length - 1)) : match;
      }
    }
    this.draw();
  }

  // Show a requested dish from the front. Selections and plan forms stay;
  // an unknown recipe leaves the card as it would start anyway.
  showRecipe(id) {
    if (!this.recipes.some(r => r.id === id)) return true;
    this.turned = this.open = this.mode = this.plan = null;
    this.at = this.stepScroll = 0;
    this.needs = this.changed = this.removed = false;
    this.importNote = '';
    // Not a choice of the user: an untouched card is not resumed later.
    this.browsed = false;
    this.startId = id;
    return true;
  }

  receiveWish(id) {
    if (this.state || !this.target) return false;
    // A request ends a swipe; apply a catalog held back for it first.
    const held = this.deferred;
    clearTimeout(this.settleTimer);
    this.moving = this.touching = false;
    this.deferred = null;
    if (held) this.updateCatalog(held);
    if (!this.state && this.recipes.some(r => r.id === id)) {
      this.showRecipe(id);
      this.draw(null);
    }
    return true;
  }

  get t() { return messages[this.lang]; }
  meta(r) {
    return [r.min && this.t.minutes(r.min), r.servings && this.t.servings(r.servings)]
      .filter(Boolean).join(', ');
  }

  draw(focus) {
    this.stopRowObserver();
    this.stopFit?.();
    this.stopFit = null;
    const r = this.recipes.find(x => x.id === this.open);
    if (!this.state && this.mode === 'cook' && r) this.releaseWake ??= keepScreenOn(this);
    else this.stopWake();
    if (this.state) {
      this.moving = this.touching = false;
      this.deferred = null;
      clearTimeout(this.settleTimer);
      const retry = this.state === 'connection' ? `<br><button data-retry>${this.t.retry}</button>` : '';
      this.card.innerHTML = `<div class="empty" role="status">${this.t[this.state]}${retry}</div>`;
      return;
    }
    const previous = this.card.querySelector('.turned');
    const copyScroll = previous?.querySelector('.copy').scrollTop;
    const y = this.card.querySelector('ul')?.scrollTop ?? 0;
    const scroll = this.card.querySelector('.sheet')?.scrollTop ?? 0;
    const days = this.card.querySelector('.days')?.scrollLeft ?? 0;
    const active = this.shadowRoot.activeElement;
    if (focus === undefined && active && !active.closest('.row')) {
      const key = Object.keys(active.dataset)[0];
      if (key) focus = `[data-${key}="${CSS.escape(active.dataset[key])}"]`;
    }
    this.card.innerHTML = !r ? (this.mode === 'add' ? this.adding() : this.browse()) : this.mode === 'cook' ? this.cooking(r)
      : this.mode === 'plan' ? this.planning(r) : this.detail(r);
    const row = this.card.querySelector('.row');
    if (row) {
      this.mouseDrag(row);
      const turned = row.querySelector('.turned');
      this.positionRow(row, turned);
      if (turned && previous) {
        turned.querySelector('.copy').scrollTop = copyScroll;
        if (previous.contains(active)) focus = active.dataset.mode
          ? `.turned [data-mode="${active.dataset.mode}"]` : active.matches('.copy') ? '.turned .copy' : '.turned .turn';
      }
    }
    const ul = this.card.querySelector('ul');
    if (ul) ul.scrollTop = y;
    const sheet = this.card.querySelector('.sheet');
    if (sheet && this.mode === 'add') {
      this.card.querySelector('.links').value = this.draft.text;
      this.updateLinks();
      this.stopFit = fitLinkForm(this.card, this.card.querySelector('.link-form'));
    } else if (sheet) {
      sheet.scrollTop = scroll;
      sheet.querySelector('.days').scrollLeft = days;
      this.updatePlan();
    }
    this.swipeSteps();
    if (focus) this.card.querySelector(focus)?.focus({ preventScroll: true });
  }

  trackSwipe(held = false) {
    clearTimeout(this.settleTimer);
    this.moving = true;
    if (!held && !this.touching) this.settleTimer = setTimeout(() => {
      this.moving = false;
      if (this.deferred) this.updateCatalog(this.deferred, true);
    }, 180);
  }

  // Touch uses native scrolling and snap. Capture the mouse only on a real drag.
  mouseDrag(row) {
    let from = null, left = 0, moved = false;
    row.addEventListener('dragstart', e => e.preventDefault());
    row.addEventListener('touchmove', () => {
      this.touching = true;
      this.trackSwipe(true);
    }, { passive: true });
    for (const event of ['touchend', 'touchcancel']) {
      row.addEventListener(event, () => {
        this.touching = false;
        if (this.moving) this.trackSwipe();
      }, { passive: true });
    }
    row.addEventListener('pointerdown', e => {
      moved = false;
      if (e.pointerType !== 'mouse' || e.button) return;
      from = e.clientX; left = row.scrollLeft;
    });
    row.addEventListener('pointermove', e => {
      if (from === null || !(e.buttons & 1)) return;
      if (!moved && Math.abs(e.clientX - from) > 6) {
        moved = true;
        this.trackSwipe(true);
        row.classList.add('drag');
        row.setPointerCapture(e.pointerId);
      }
      if (moved) row.scrollLeft = left - (e.clientX - from);
    });
    const end = e => {
      if (from === null) return;
      const dx = e.clientX - from;
      from = null;
      if (!moved) return;
      const width = row.firstElementChild.offsetWidth + 12;
      const at = row.scrollLeft / width;
      const to = dx < -40 ? Math.ceil(at) : dx > 40 ? Math.floor(at) : Math.round(at);
      row.scrollTo({ left: to * width, behavior: motion() });
      row.classList.remove('drag');
      this.trackSwipe();
    };
    row.addEventListener('pointerup', end);
    row.addEventListener('pointercancel', end);
    row.addEventListener('lostpointercapture', end);
    row.addEventListener('click', e => {
      if (moved && e.detail) { e.stopPropagation(); moved = false; }
    }, true);
  }

  browse() {
    const failures = this.imports.filter(job => job.error).length;
    const empty = !this.recipes.length && !this.imports.length;
    const header = `<div class="top">
      <div class="summary"><h2>${this.t.title}</h2>${failures
        ? `<button class="dim error" data-errors>${this.t.failures(failures)}</button>`
        : `<span class="dim" role="status">${this.removed ? this.t.removed : this.t.count(this.recipes.length)}</span>`}</div>
      <div class="tools"><button class="plus" data-add-link aria-label="${this.t.addTitle}">${PLUS}${this.t.link}</button>
      ${empty ? '' : `<div class="nav"><button data-step="-1" aria-label="${this.t.previous}">${BACK}</button>
      <button data-step="1" aria-label="${this.t.next}">${BACK}</button></div>`}</div></div>
      ${this.importNote ? `<div class="notice" role="status">${esc(this.importNote)}</div>` : ''}`;
    if (empty) return `${header}<div class="empty">${this.t.empty}</div>`;
    return `${header}<div class="row">${this.imports.map(job => this.importTile(job)).join('')}${this.recipes.map(r => `
        <div class="dish ${this.turned === r.id ? 'turned' : ''}" data-dish="${esc(r.id)}"><div class="flip">
          <button class="front" data-turn="${esc(r.id)}" style="${color(r)}" ${this.turned === r.id ? 'inert' : ''}>
            ${photo(r)}<div class="cap"><b>${esc(r.name)}</b><span>${esc(this.meta(r))}</span></div></button>
          <div class="rear" ${this.turned === r.id ? '' : 'inert'}>
            <button class="turn" data-turn="" aria-label="${this.t.turn}">${CLOSE}</button>
            <div class="copy" tabindex="0"><h2>${esc(r.name)}</h2>${r.description
              ? `<p>${esc(r.description)}</p>` : ''}</div>
            <button class="act main" data-open="${esc(r.id)}" data-mode="cook">${POT}${this.t.cook}</button>
            <button class="act" data-open="${esc(r.id)}" data-mode="plan">${DATE}${this.t.plan}</button>
            <button class="act" data-open="${esc(r.id)}" data-mode="shop">${CART}${this.t.shop}</button>
          </div></div></div>`).join('')}</div>`;
  }

  importMessage(code) {
    return importErrors.has(code) ? this.t[code] : this.t.failed;
  }

  importTile(job) {
    return `<div class="dish" data-job="${esc(job.id)}"><div class="load">
      <div class="info" role="status">
        <h2>${job.error ? this.t.failedRecipe : this.t.loadingRecipe}</h2>
        ${job.site ? `<p>${esc(job.site)}</p>` : ''}
        <p>${esc(job.error ? this.importMessage(job.error) : this.t.loadingNote)}</p>
      </div>
      ${job.error ? `${job.retryable ? `<button class="act" data-again="${esc(job.id)}">${this.t.again}</button>` : ''}
        <button class="act" data-discard="${esc(job.id)}">${this.t.discard}</button>`
        : `<div class="run" role="progressbar" aria-label="${this.t.loadingRecipe}"><i></i></div>`}
      </div></div>`;
  }

  adding() {
    const ai = this.draft.forceAI;
    return `<div class="link-form">
      <div class="bar"><button class="back" data-back>${BACK}${this.t.back}</button></div>
      <div class="sheet"><h2>${this.t.addTitle}</h2>
      <textarea class="links" data-links inputmode="url" autocapitalize="off" autocorrect="off" spellcheck="false"
        placeholder="https://" aria-label="${this.t.linkLabel}"></textarea>
      <p class="hint">${this.t.linkHint}</p>
      ${window.isSecureContext && typeof navigator.clipboard?.readText === 'function'
        ? `<button class="paste" data-paste>${this.t.paste}</button>` : ''}
      <button class="ai" role="switch" aria-checked="${ai}" data-ai><span><b>${this.t.ai}</b>
      <small>${ai ? this.t.aiOn : this.t.aiOff}</small></span><span class="sw"><i></i></span></button></div>
      <div class="confirm"><button class="add" data-fetch></button><div class="msg error" role="status"></div></div></div>`;
  }

  updateLinks() {
    const { text, error } = this.draft;
    const n = findLinks(text).length;
    const busy = pendingWrites.has(this.writeKey);
    for (const control of this.card.querySelectorAll('[data-links],[data-ai],[data-paste]')) control.disabled = busy;
    const button = this.card.querySelector('[data-fetch]');
    button.disabled = busy || !n || n > MAX_LINKS;
    button.textContent = busy ? this.t.busy : this.t.fetch(n);
    this.card.querySelector('.msg').textContent = error || (n > MAX_LINKS ? this.t.import_limit
      : text.trim() && !n ? this.t.noLink : '');
  }

  async pasteLinks() {
    const field = this.card.querySelector('.links');
    try {
      const text = await navigator.clipboard.readText();
      if (!field.isConnected || field.disabled || !text.trim()) return;
      field.value = [field.value, text].filter(Boolean).join('\n');
      field.dispatchEvent(new Event('input', { bubbles: true }));
    } catch {
      if (field.isConnected) field.focus();
    }
  }

  async fetchLinks() {
    const draft = this.draft;
    const key = this.writeKey;
    const urls = findLinks(draft.text);
    if (!urls.length || urls.length > MAX_LINKS || pendingWrites.has(key)) return;
    draft.error = '';
    setWriting(key, true);
    try {
      await this._hass.callWS({
        type: 'norish/recipes/import', entity_id: this.target, urls, force_ai: draft.forceAI,
      });
      draft.sent = true;
      draft.text = '';
    } catch (error) {
      draft.error = importErrors.has(error?.code) ? this.t[error.code] : this.t.uncertain;
    } finally {
      setWriting(key, false);
    }
  }

  async changeImport(button, id, action) {
    const target = this.target;
    button.disabled = true;
    try {
      await this._hass.callWS({ type: 'norish/recipes/import_' + action, entity_id: target, job_id: id });
    } catch (error) {
      if (!this.state && this.target === target && !this.mode) {
        this.importNote = this.importMessage(error?.code);
        this.draw();
      }
    } finally {
      button.disabled = false;
    }
  }

  stopRowObserver() {
    this.rowObserver?.disconnect();
    this.rowObserver = null;
  }

  positionRow(row, turned) {
    // A popup can receive its catalog while display:none. Wait for layout
    // before consuming the start position or restoring a saved swipe.
    if (!row.clientWidth) {
      this.rowObserver = new ResizeObserver(() => {
        if (row.clientWidth && row.isConnected) this.positionRow(row, turned);
      });
      this.rowObserver.observe(row);
      return;
    }
    this.stopRowObserver();
    const dish = turned || (this.startId && row.querySelector(`[data-dish="${CSS.escape(this.startId)}"]`));
    if (dish) this.alignDish(dish, 'instant');
    else row.scrollLeft = this.x;
    this.startId = null;
    // Record the actual (possibly clamped) offset before the scroll event.
    // Only a subsequent move counts as browsing, even if it ends at zero.
    this.x = row.scrollLeft;
    row.onscroll = () => {
      if (!row.isConnected || !row.clientWidth || row.scrollLeft === this.x) return;
      this.x = row.scrollLeft;
      if (!row.classList.contains('drag')) this.trackSwipe();
      // Resizing the popup can re-snap the same dish to a different pixel.
      if (!this.browsed && (!dish || Math.abs(this.x - this.dishOffset(dish)) > 1)) this.browsed = true;
    };
  }

  dishOffset(dish) {
    const row = dish.parentElement;
    return Math.min(dish.offsetLeft - row.firstElementChild.offsetLeft, row.scrollWidth - row.clientWidth);
  }

  alignDish(dish, behavior) {
    // Limit scrolling to the carousel; scrollIntoView would also move the popup.
    dish.parentElement.scrollTo({ left: this.dishOffset(dish), behavior });
  }

  turn(id) {
    this.browsed = true;
    const old = this.card.querySelector('.turned');
    if (old) {
      old.classList.remove('turned');
      old.querySelector('.rear').inert = true;
      old.querySelector('.front').inert = false;
    }
    this.turned = id || null;
    if (!id) return old?.querySelector('.front').focus({ preventScroll: true });
    const dish = this.card.querySelector(`[data-dish="${CSS.escape(id)}"]`);
    dish.classList.add('turned');
    dish.querySelector('.front').inert = true;
    dish.querySelector('.rear').inert = false;
    dish.querySelector('.turn').focus({ preventScroll: true });
    this.alignDish(dish, motion());
  }

  today() {
    return new Intl.DateTimeFormat('sv-SE', { timeZone: this._hass.config?.time_zone }).format(new Date());
  }

  dayName(value, start = this.today()) {
    const today = new Date(start);
    if (value === iso(today)) return this.t.today;
    today.setUTCDate(today.getUTCDate() + 1);
    if (value === iso(today)) return this.t.tomorrow;
    return new Date(value).toLocaleDateString(this.lang, {
      weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC',
    });
  }

  planning(r) {
    const today = this.today();
    const days = Array.from({ length: 14 }, (_, i) => {
      const d = new Date(today);
      d.setUTCDate(d.getUTCDate() + i);
      return d;
    });
    return `<div class="bar"><button class="back" data-back>${BACK}${this.t.back}</button></div>
      <div class="sheet"><h2>${esc(r.name)}</h2>${this.notice()}<h3>${this.t.day}</h3>
      <div class="days">${days.map(d => `<button class="day" data-day="${iso(d)}" aria-label="${esc(this.dayName(iso(d), today))}">
        <span>${d.toLocaleDateString(this.lang, { weekday: 'short', timeZone: 'UTC' })}</span><b>${d.getUTCDate()}</b></button>`).join('')}</div>
      <label class="other">${this.t.other}<input type="date" data-date required min="${today}" max="9999-12-31" value="${esc(this.plan.date)}"></label>
      <h3>${this.t.meal}</h3>
      <div class="slots">${SLOTS.map(s => `<button data-slot="${s}">${this.t.slots[s]}</button>`).join('')}</div></div>
      <div class="confirm"><button class="add" data-plan></button>
      <div class="msg" role="status"></div></div>`;
  }

  selectPlan(change) {
    const p = this.plan;
    if (pendingWrites.has(this.writeKey)) return;
    Object.assign(p, change, { error: '' });
    const input = this.card.querySelector('[data-date]');
    if (change.date && input.value !== change.date) input.value = change.date;
    this.updatePlan();
  }

  // Keep the native date picker, focus and both scroll positions intact.
  updatePlan() {
    const p = this.plan;
    const input = this.card.querySelector('[data-date]');
    const busy = pendingWrites.has(this.writeKey);
    input.disabled = busy;
    input.min = this.today();
    for (const button of this.card.querySelectorAll('[data-day],[data-slot]')) {
      const { day, slot } = button.dataset;
      button.disabled = busy;
      button.setAttribute('aria-pressed', day ? day === p.date : slot === p.slot);
    }
    const saved = p.saved?.date === p.date && p.saved?.slot === p.slot;
    const save = this.card.querySelector('[data-plan]');
    save.disabled = busy || saved || !input.validity.valid;
    save.textContent = busy ? this.t.saving : this.t.save;
    const msg = this.card.querySelector('.msg');
    msg.classList.toggle('error', !!p.error);
    msg.textContent = saved ? (p.saved.refreshed === false ? this.t.refresh
      : this.t.planned(this.dayName(p.date), this.t.slots[p.slot])) : p.error || '';
  }

  async savePlan(recipe) {
    const p = this.plan;
    this.updatePlan();
    if (this.card.querySelector('[data-plan]').disabled) return;
    const { date, slot } = p;
    const key = this.writeKey;
    p.error = '';
    setWriting(key, true);
    try {
      const response = await this._hass.callWS({
        type: 'norish/recipes/plan', entity_id: this.target,
        recipe_id: recipe.id, revision: recipe.revision, date, slot,
      });
      p.saved = { date, slot, refreshed: response?.refreshed };
    } catch (error) {
      p.error = ['invalid_target', 'invalid_plan', 'stale_recipe'].includes(error?.code)
        ? this.t[error.code] : this.t.planFailure;
    } finally {
      setWriting(key, false);
    }
  }

  notice() {
    return this.changed ? `<div class="notice" role="status">${this.t.changed}</div>` : '';
  }

  cooking(r) {
    const steps = r.steps || [], n = this.at, step = steps[n];
    const bar = `<div class="bar cookbar"><button class="back" data-back>${BACK}${this.t.exit}</button>
      <button class="link" data-needs>${this.needs ? this.t.toStep : this.t.needs}</button></div>${this.notice()}`;
    const progress = steps.length ? `<div class="steps" style="--count:${steps.length}" aria-hidden="true">
      ${steps.map((_, i) => `<i class="${i <= n ? 'on' : ''}"></i>`).join('')}</div>` : '';
    if (this.needs) return `${bar}${progress}<ul class="need" tabindex="0">
      ${r.ingredients.map(line => line.heading ? `<li class="sec">${esc(line.heading)}</li>`
        : `<li class="ing"><span>${esc(line.name)}</span><span class="amt">${esc(line.quantity)}</span></li>`).join('')}</ul>`;
    if (!step) return `${bar}<div class="empty" role="status">${this.t.noSteps}</div>`;
    return `${bar}${progress}<div class="step" tabindex="0" aria-live="polite"><span class="dim">${this.t.step(n + 1, steps.length)}</span>${
      step.heading ? `<h3>${esc(step.heading)}</h3>` : ''}<p>${esc(step.text)}</p></div>
      <div class="walk"><button data-walk="-1" ${n ? '' : 'disabled'}>${this.t.prev}</button>
      <button class="next" data-walk="1">${n + 1 < steps.length ? this.t.nextStep : this.t.done}</button></div>`;
  }

  swipeSteps() {
    const el = this.card.querySelector('.step');
    if (!el) return;
    let from;
    el.addEventListener('pointerdown', e => {
      if (!e.isPrimary || e.button !== 0) return;
      from = e;
      el.setPointerCapture(e.pointerId);
    });
    // A horizontal fling can swallow the next tap in Chromium. Only consume
    // horizontal motion; long instructions still scroll vertically as usual.
    el.addEventListener('touchmove', e => {
      if (!from || !e.cancelable || e.touches.length !== 1) return;
      const touch = e.touches[0];
      const dx = Math.abs(touch.clientX - from.clientX);
      if (dx > 6 && dx > 2 * Math.abs(touch.clientY - from.clientY)) e.preventDefault();
    }, { passive: false });
    el.addEventListener('pointercancel', () => { from = null; });
    el.addEventListener('pointerup', e => {
      if (e.pointerId !== from?.pointerId) return;
      const dx = e.clientX - from.clientX, dy = e.clientY - from.clientY;
      from = null;
      if (Math.abs(dx) > 50 && Math.abs(dx) > 2 * Math.abs(dy)) this.walk(dx < 0 ? 1 : -1, true);
    });
  }

  walk(by, swipe = false) {
    const last = this.recipes.find(x => x.id === this.open).steps.length - 1;
    // A swipe never ends cooking; only the button does.
    if (this.at + by > last) return swipe ? undefined : this.leave();
    if (this.at + by < 0) return;
    this.at += by;
    this.changed = false;
    this.draw(swipe ? null : by > 0 || !this.at ? '.next' : '[data-walk="-1"]');
  }

  leave() {
    const mode = this.mode;
    this.open = this.mode = null;
    if (mode === 'add') return this.draw('[data-add-link]');
    this.draw(`.turned [data-mode="${mode}"]`);
  }

  detail(r) {
    if (!this.excluded.has(r.id)) {
      this.excluded.set(r.id, { revision: r.revision, off: new Set(), msg: '' });
    }
    const choice = this.excluded.get(r.id);
    const busy = pendingWrites.has(this.writeKey);
    const n = r.ingredients.filter((line, i) => !line.heading && !choice.off.has(i)).length;
    return `<div class="bar"><button class="back" data-back>${BACK}${this.t.back}</button></div>
      <div class="open"><div class="photo" style="${color(r)}">${photo(r)}</div>
      <div class="body"><h2 title="${esc(r.name)}">${esc(r.name)}</h2><span class="dim">${esc(this.meta(r))}</span>
      <div class="pick"><span>${this.t.select}</span>
        <button data-all>${n ? this.t.none : this.t.all}</button></div>
      <ul>${r.ingredients.map((line, i) => line.heading
        ? `<li class="sec">${esc(line.heading)}</li>`
        : `<li><button class="ing" role="checkbox" aria-checked="${!choice.off.has(i)}" data-i="${i}">
          <span class="box">${TICK}</span><span class="n">${esc(line.name)}</span>
          <span class="amt">${esc(line.quantity)}</span></button></li>`).join('')}</ul>
      <button class="add" data-add ${n && !busy ? '' : 'disabled'}>
        ${busy ? this.t.busy : n ? this.t.add(n) : this.t.zero}</button>
      <div class="msg ${choice.error ? 'error' : ''}" role="status">${esc(choice.msg || (this.changed ? this.t.stale_recipe : ''))}</div></div></div>`;
  }

  async handleClick(button) {
    if (!button || button.disabled) return;
    const d = button.dataset;
    if ('retry' in d) return this.subscribe();
    if (d.step) {
      const row = this.card.querySelector('.row');
      row.scrollBy({ left: d.step * (row.firstElementChild.offsetWidth + 12), behavior: motion() });
      return;
    }
    if ('addLink' in d) {
      this.browsed = true;
      this.turned = null;
      this.mode = 'add';
      this.importNote = '';
      if (!pendingWrites.has(this.writeKey)) Object.assign(this.draft, { sent: false, forceAI: preferAI });
      return this.draw('.links');
    }
    if ('paste' in d) return this.pasteLinks();
    if ('ai' in d) {
      preferAI = this.draft.forceAI = !this.draft.forceAI;
      button.setAttribute('aria-checked', preferAI);
      button.querySelector('small').textContent = preferAI ? this.t.aiOn : this.t.aiOff;
      return;
    }
    if ('fetch' in d) return this.fetchLinks();
    if ('errors' in d) {
      const tile = this.card.querySelector('[data-discard]')?.closest('.dish');
      if (tile) {
        this.alignDish(tile, motion());
        tile.querySelector('button').focus({ preventScroll: true });
      }
      return;
    }
    if (d.again) return this.changeImport(button, d.again, 'retry');
    if (d.discard) return this.changeImport(button, d.discard, 'discard');
    if ('turn' in d) {
      this.importNote = '';
      this.card.querySelector('.notice')?.remove();
      return this.turn(d.turn);
    }
    if (d.open) {
      this.open = d.open;
      this.mode = d.mode;
      this.changed = false;
      if (d.mode === 'cook') {
        this.at = 0;
        this.needs = false;
      }
      if (d.mode === 'plan') {
        const previous = this.plans.get(d.open);
        const today = this.today();
        if (!previous || (!pendingWrites.has(this.writeKey) && previous.date < today)) {
          this.plans.set(d.open, { date: today, slot: 'Dinner' });
        }
        this.plan = this.plans.get(d.open);
      }
      return this.draw('.back');
    }
    if ('back' in d) return this.leave();
    if ('needs' in d) {
      if (!this.needs) this.stepScroll = this.card.querySelector('.step')?.scrollTop ?? 0;
      this.needs = !this.needs;
      this.draw('[data-needs]');
      const step = this.card.querySelector('.step');
      if (step) step.scrollTop = this.stepScroll;
      return;
    }
    if (d.walk) return this.walk(+d.walk);
    const recipe = this.recipes.find(x => x.id === this.open);
    if (d.day || d.slot) return this.selectPlan(d.day ? { date: d.day } : { slot: d.slot });
    if ('plan' in d) return this.savePlan(recipe);
    const choice = this.excluded.get(this.open);
    const key = this.writeKey;
    if (!recipe || !choice || pendingWrites.has(key)) return;
    const all = recipe.ingredients.map((line, i) => i).filter(i => !recipe.ingredients[i].heading);
    const { off } = choice;
    this.changed = false;
    choice.msg = '';
    choice.error = false;
    if ('i' in d) {
      const i = Number(d.i);
      if (off.has(i)) off.delete(i); else off.add(i);
      return this.draw(`[data-i="${i}"]`);
    }
    if ('all' in d) {
      if (all.some(i => !off.has(i))) all.forEach(i => off.add(i)); else off.clear();
      return this.draw('[data-all]');
    }
    if (!('add' in d)) return;
    const indices = all.filter(i => !off.has(i));
    setWriting(key, true);
    try {
      await this._hass.callWS({
        type: 'norish/recipes/add', entity_id: this.target,
        recipe_id: recipe.id, revision: recipe.revision, indices,
      });
      indices.forEach(i => off.add(i));
      choice.msg = this.t.added(indices.length);
    } catch (error) {
      choice.error = true;
      choice.msg = ['invalid_target', 'stale_recipe'].includes(error?.code)
        ? this.t[error.code] : this.t.failure;
    } finally {
      setWriting(key, false);
    }
  }
}

class NorishRecipesEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this.shadowRoot.addEventListener('change', ({ target }) => {
      let value = target.value;
      if (target.name === 'height') {
        value = value.trim();
        if (/^\d+$/.test(value)) value = Number(value);
        target.setCustomValidity(value === '' || cardHeight(value) ? '' : messages[language(this._hass)].invalidHeight);
      }
      if (!target.reportValidity()) return;
      const config = { ...this.config };
      if (value === '') delete config[target.name];
      else config[target.name] = value;
      this.config = config;
      this.dispatchEvent(new CustomEvent('config-changed', {
        detail: { config }, bubbles: true, composed: true,
      }));
    });
  }

  setConfig(config) { this.config = config; this.draw(); }
  set hass(value) {
    const changed = !this._hass || this._hass.entities !== value.entities ||
      language(this._hass) !== language(value);
    this._hass = value;
    if (changed) this.draw();
  }

  draw() {
    if (!this.config || !this._hass) return;
    const t = messages[language(this._hass)];
    const { entities, states } = this._hass;
    const targets = Object.keys(entities || {}).filter(id =>
      id.startsWith('todo.') && entities[id].platform === 'norish');
    if (this.config.list && !targets.includes(this.config.list)) targets.push(this.config.list);
    this.shadowRoot.innerHTML = `<style>
      label{display:grid;gap:6px;margin:12px 0}
      input,select{min-width:0;padding:12px;font:inherit;color:var(--primary-text-color);
        background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px}
    </style>
    <label>${t.list}<select name="list"><option value="">${t.automatic}</option>
      ${targets.map(id => `<option value="${esc(id)}">${esc(states[id]?.attributes.friendly_name || id)}</option>`).join('')}
    </select></label>
    <label>${t.height}<input type="text" name="height" placeholder="${DEFAULT_HEIGHT}"></label>`;
    this.shadowRoot.querySelector('select').value = this.config.list || '';
    this.shadowRoot.querySelector('input').value = this.config.height ?? DEFAULT_HEIGHT;
  }
}

if (!customElements.get('norish-recipes-card')) {
  customElements.define('norish-recipes-editor', NorishRecipesEditor);
  customElements.define('norish-recipes-card', NorishRecipesCard);
  window.addEventListener('ll-custom', openRecipe);
  (window.customCards ||= []).push({
    type: 'norish-recipes-card', name: 'Norish – ' + messages[language()].title,
    description: messages[language()].description, preview: true,
  });
}
