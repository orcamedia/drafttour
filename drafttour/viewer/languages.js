// The languages of the tour. drafttour/languages has a file for each: the English text, and what it is in that language. A text without a
// translation stays in English, and so does what the plan itself says, except usual names of rooms and floors.
const SPEECH = (({ texts = [], ...said }) => {
  const words = Object.fromEntries(Object.entries(said).map(([code, list]) => [code, Object.fromEntries(texts.map((t, i) => [t, list[i]]))]));
  const NAMES = {                                                          // in the order of the menu
    en: 'English', id: 'Bahasa Indonesia', ms: 'Bahasa Melayu', de: 'Deutsch', es: 'Español', fr: 'Français', ha: 'Hausa', it: 'Italiano', jv: 'Basa Jawa', sw: 'Kiswahili', pl: 'Polski',
    pt: 'Português (Brasil)', tl: 'Tagalog', vi: 'Tiếng Việt', tr: 'Türkçe', yo: 'Yorùbá', ru: 'Русский', uk: 'Українська', ar: 'العربية', fa: 'فارسی', ps: 'پښتو', ur: 'اردو', dv: 'ދިވެހި',
    am: 'አማርኛ', hi: 'हिन्दी', mr: 'मराठी', bn: 'বাংলা', pa: 'ਪੰਜਾਬੀ', gu: 'ગુજરાતી', or: 'ଓଡ଼ିଆ', ta: 'தமிழ்', te: 'తెలుగు', kn: 'ಕನ್ನಡ', ml: 'മലയാളം', my: 'မြန်မာ', th: 'ไทย',
    si: 'සිංහල', zh: '简体中文', 'zh-Hant': '繁體中文', ja: '日本語', ko: '한국어'
  };
  const store = 'drafttour-language', known = Object.keys(NAMES).filter(k => k === 'en' || words[k]), page = [], shown = new Map(), told = [];
  let now = 'en', menu = null;
  const right = () => ['ar', 'dv', 'fa', 'ps', 'ur'].includes(now), mine = text => now !== 'en' && Object.hasOwn(words[now], text) && words[now][text] || '';
  // What is put into a sentence keeps its own direction, so that the sizes in an Arabic sentence still read from left to right
  const apart = value => right() ? `\u2068${value}\u2069` : String(value);
  const say = (text, put) => { const t = mine(text) || text; return put ? t.replace(/\{(\w+)\}/g, (all, k) => Object.hasOwn(put, k) ? apart(put[k]) : all) : t; };
  // A room or a floor: Bedroom 2 is known when Bedroom is
  const name = text => { if (now === 'en' || !text) return text; const [, plain, end] = /^(.*?)(\s+(?:\d+|[A-Z]))?$/s.exec(text), t = mine(text) || mine(plain) && mine(plain) + (end || ''); return t || text; };
  const area = r => say('About {metres} sq m / {feet} sq ft', { metres: r.toFixed(1), feet: Math.round(r * 10.7639) });
  // The page as it was written. data-say is a sentence with places in it, and data-put what goes there
  const read = root => {
    for (const e of root.querySelectorAll('*')) {
      if (e.closest('script,style,[translate=no]')) continue;             // the name of the project and of the firm are nobody's to translate
      if (e.dataset.say) page.push([e, 'textContent', e.dataset.say, JSON.parse(e.dataset.put || '{}')]);
      else for (const t of e.childNodes) if (t.nodeType === 3 && /[A-Za-z]{2}/.test(t.data)) page.push([t, 'data', t.data.trim(), null, /^\s*/.exec(t.data)[0], /\s*$/.exec(t.data)[0]]);
      for (const a of ['aria-label', 'data-tip', 'title', 'placeholder']) if (e.hasAttribute(a)) page.push([e, a, e.getAttribute(a)]);
    }
  };
  // A text that changes while the page is open, and is said again when the language does
  const label = (e, what, text, put) => { const all = shown.get(e) || {}; all[what] = [text, put]; shown.set(e, all); set(e, what, say(text, put)); };
  const set = (e, what, text) => { if (what === 'textContent' || what === 'data') { if (e[what] !== text) e[what] = text; } else e.setAttribute(what, text); };
  const use = (next, keep = true) => {
    if (!known.includes(next)) return;
    now = next;
    if (keep) try { localStorage.setItem(store, now); } catch (e) { /* not allowed here: the choice lasts for this visit */ }
    document.documentElement.lang = now; document.documentElement.dir = right() ? 'rtl' : 'ltr';
    for (const [e, what, text, put, before = '', after = ''] of page) if (!shown.get(e)?.[what]) set(e, what, before + say(text, put && filled(put)) + after);
    for (const [e, all] of shown) for (const what in all) set(e, what, say(...all[what]));
    if (menu) menu.value = now;
    told.forEach(f => f());
  };
  // What Python put into a sentence: a text, or a list of names and of shorter sentences
  const filled = put => Object.fromEntries(Object.entries(put).map(([k, v]) => [k, Array.isArray(v) ? v.map(q => Array.isArray(q) ? say(q[0], filled(q[1])) : name(q)).join(say(', ')) : name(units(v))]));
  const units = v => String(v).replaceAll('sq m', say('sq m')).replaceAll('sq ft', say('sq ft'));
  // The menu is there when there is a choice. A link can ask for a language: tour.html#lang=dv
  const start = choice => {
    menu = choice; read(document.documentElement);
    menu.closest('label').hidden = known.length < 2;
    for (const k of known) menu.add(Object.assign(new Option(NAMES[k], k), { lang: k }));
    let first = /[#&?]lang=([a-z]{2}(?:-Hant)?)(?![\w-])/.exec(location.hash + location.search)?.[1];
    if (!known.includes(first)) try { first = localStorage.getItem(store); } catch (e) { /* as above */ }
    if (known.includes(first) && first !== 'en') use(first, false);
    menu.value = now;
    menu.onchange = () => use(menu.value);
  };
  return { say, name, area, label, use, start, units, apart, now: () => now, known, heard: f => told.push(f) };
})(/* words */{});
