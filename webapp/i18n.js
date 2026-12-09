/* HYDRA host UI i18n — browser-side only.
 * Source strings in this webapp are Polish; English is the default UI language.
 * The choice is stored in localStorage under "hydra_ui_lang" ("en" | "pl").
 * No API, backend or data changes: only visible interface text is translated.
 */
(function () {
  var STORE = "hydra_ui_lang";

  /* Polish (source) -> English */
  var EN = {
    /* ---------- shell / onboarding ---------- */
    "offline · ostatni stan z pamięci": "offline · last known state",
    "Jak mam się do Ciebie zwracać?": "What should I call you?",
    "Twoje imię": "Your name",
    "Kod parowania (opcjonalnie)": "Pairing code (optional)",
    "Zaczynamy": "Let's start",
    "Twoja pamięć, rozmowy i preferencje zostają na tym Raspberry Pi. Do modeli wysyłany jest tylko wybrany fragment kontekstu.":
      "Your memory, conversations and preferences stay on this Raspberry Pi. Only the selected part of the context is sent to the models.",
    "Panel administratora": "Admin panel",
    "prywatny asystent · zero kosztów": "private assistant · zero cost",
    "Użytkownik": "User",
    "Hasło": "Password",
    "Wejdź": "Sign in",
    "Nieprawidłowe hasło.": "Wrong password.",
    /* ---------- navigation ---------- */
    "Zwiń": "Collapse",
    "Nowa rozmowa": "New chat",
    "Przypięte": "Pinned",
    "Ostatnie": "Recent",
    "Nawigacja": "Navigation",
    "Zadania": "Tasks",
    "Limity i modele": "Limits & models",
    "Limity": "Limits",
    "Pamięć": "Memory",
    "Ustawienia": "Settings",
    "Wyloguj": "Log out",
    "Historia": "History",
    "Automatyzacje": "Automations",
    "Zainstaluj": "Install",
    /* ---------- home ---------- */
    "Dzień dobry": "Good morning",
    "Dobrej nocy": "Good night",
    "Dobry dzień": "Good afternoon",
    "Dobry wieczór": "Good evening",
    "Twój prywatny asystent. Bez chmury, bez rachunków.": "Your private assistant. No cloud, no bills.",
    "Twój prywatny asystent. Koszt API: 0.00 PLN.": "Your private assistant. API cost: 0.00 PLN.",
    "Zadanie w tle": "Background task",
    /* ---------- chat ---------- */
    "Wstecz": "Back",
    "Rozmowa tymczasowa": "Temporary chat",
    "Kontekst użyty": "Context used",
    "Napisz wiadomość…": "Write a message…",
    "Wyślij": "Send",
    "Zacznij rozmowę. Możesz też poprosić o zadanie w tle.": "Start a conversation. You can also ask for a background task.",
    "narzędzie": "tool",
    "ty": "you",
    "kopiuj": "copy",
    "regeneruj": "regenerate",
    "tok": "tok",
    "Skopiowano": "Copied",
    "Nie udało się skopiować": "Copy failed",
    "generowanie…": "generating…",
    "przygotowuję kontekst": "preparing context",
    "wybieram model": "choosing a model",
    "generuję odpowiedź": "generating a reply",
    "narzędzie HYDRA": "HYDRA tool",
    "gotowe": "ready",
    "Błąd": "Error",
    "Błąd połączenia": "Connection error",
    /* ---------- history ---------- */
    "HISTORIA": "HISTORY",
    "Nowa": "New",
    "Szukaj rozmów…": "Search conversations…",
    "Brak rozmów.": "No conversations.",
    "Dzisiaj": "Today",
    "Ten tydzień": "This week",
    "Starsze": "Older",
    "Opcje": "Options",
    "Zmień nazwę": "Rename",
    "Odepnij": "Unpin",
    "Przypnij": "Pin",
    "Archiwizuj": "Archive",
    "Eksportuj": "Export",
    "Usuń": "Delete",
    "Nowa nazwa": "New name",
    "Usunąć rozmowę bezpowrotnie?": "Delete this conversation permanently?",
    /* ---------- automations ---------- */
    "AUTOMATYZACJE": "AUTOMATIONS",
    "Powstają w rozmowie — opisz, co ma się dziać cyklicznie, i zatwierdź propozycję.":
      "They are created in chat: describe what should happen on a schedule and approve the proposal.",
    "Brak automatyzacji. Poproś asystenta w czacie.": "No automations. Ask the assistant in chat.",
    "brak uruchomień": "never run",
    "czeka na zatwierdzenie": "waiting for approval",
    "Uruchom": "Run",
    "Pauza": "Pause",
    "Wznów": "Resume",
    "Nie udało się": "Failed",
    /* ---------- tasks ---------- */
    "ZADANIA": "TASKS",
    "W kolejce": "Queued",
    "czeka na wykonanie": "waiting to run",
    "W toku": "Running",
    "wykonywane teraz": "running now",
    "Zadanie": "Task",
    "Brak zadań.": "No tasks.",
    "Błąd": "Error",
    "Wynik": "Result",
    "brak zdarzeń": "no events",
    "Ponów": "Retry",
    "Anuluj": "Cancel",
    "Anulować zadanie?": "Cancel this task?",
    "Nowe zadanie w tle": "New background task",
    "Zadanie wykona się po zamknięciu aplikacji i wznowi się po restarcie Pi.":
      "The task keeps running after the app closes and resumes after a Pi restart.",
    "Co mam zrobić?": "What should I do?",
    "Utwórz": "Create",
    "Opisz zadanie": "Describe the task",
    /* ---------- limits ---------- */
    "LIMITY": "LIMITS",
    "Modele": "Models",
    "Koszt API": "API cost",
    "PLN · tylko darmowe": "PLN · free only",
    "Dziś": "Today",
    "Teoretycznie / dzień": "Theoretical / day",
    "suma limitów, niezależność nieudowodniona": "sum of limits, independence unproven",
    "Zweryfikowane": "Verified",
    "potwierdzone": "confirmed",
    "brak potwierdzenia": "unconfirmed",
    "Brak danych.": "No data.",
    /* ---------- memory ---------- */
    "PAMIĘĆ": "MEMORY",
    "Dodaj": "Add",
    "asystent używa tych faktów w rozmowie": "the assistant uses these facts in chat",
    "włączona": "enabled",
    "notatka": "note",
    "wyłączona": "disabled",
    "Edytuj": "Edit",
    "Pamięć włączona": "Memory enabled",
    "Pamięć wyłączona": "Memory disabled",
    "Usunąć ten fakt?": "Delete this fact?",
    "Brak zapisanych faktów.": "No saved facts.",
    "Nowy fakt do zapamiętania": "New fact to remember",
    "Etykieta (np. projekt)": "Label (e.g. project)",
    "Co mam pamiętać?": "What should I remember?",
    "Wpisz treść": "Enter the content",
    "Zapisane fakty": "Saved facts",
    "lokalnie, na Pi": "locally, on the Pi",
    "Projekty": "Projects",
    "z pamięci": "from memory",
    "wszystko": "all",
    "+ fakt": "+ fact",
    "eksport": "export",
    "konsoliduj": "consolidate",
    "szukaj": "search",
    "Brak pamięci w tej kategorii.": "No memories in this category.",
    "Nowa treść (stara wersja zostanie oznaczona jako zastąpiona)":
      "New content (the old version will be marked as superseded)",
    "Szukaj w pamięci": "Search memory",
    "Rozmowa tymczasowa": "Temporary chat",
    "bez pamięci": "no memory",
    "Tryb tymczasowy: nic nie trafi do pamięci": "Temporary mode: nothing goes to memory",
    "Tryb normalny": "Normal mode",
    "Kontekst użyty w odpowiedzi": "Context used in the reply",
    "Brak pamięci użytych w tej odpowiedzi.": "No memories were used in this reply.",
    "embeddings: aktywne": "embeddings: active",
    "indeksuj": "index",
    /* ---------- settings ---------- */
    "USTAWIENIA": "SETTINGS",
    "Język aplikacji": "App language",
    "Model domyślny": "Default model",
    "Język odpowiedzi asystenta": "Assistant reply language",
    "Język": "Language",
    "Zachowanie": "Behaviour",
    "Np. odpowiadaj krótko, po polsku": "e.g. answer briefly, in English",
    "Rezerwa dla rozmów": "Reserve for chats",
    "procent dziennej kwoty chroniony przed zadaniami w tle":
      "percent of the daily quota kept for chats, protected from background tasks",
    "Konto": "Account",
    "Sesja": "Session",
    "cookie sesyjne · 12 h": "session cookie · 12 h",
    "Pamięć i ekstrakcja": "Memory & extraction",
    "automatyczna ekstrakcja pamięci": "automatic memory extraction",
    "dzienny limit zapytań (0 = brak)": "daily request limit (0 = none)",
    "Administracja": "Administration",
    "Użytkownicy": "Users",
    "O HYDRA": "About HYDRA",
    "Zapisz": "Save",
    "Zapisano": "Saved",
    "Zamknij": "Close",
    /* ---------- devices ---------- */
    "Urządzenia": "Devices",
    "urządzenie": "device",
    "unieważnione": "revoked",
    "Unieważnij": "Revoke",
    "Sparuj inne urządzenie": "Pair another device",
    "Unieważnić to urządzenie? Będzie trzeba sparować je ponownie.":
      "Revoke this device? It will have to be paired again.",
    /* ---------- users sheet ---------- */
    "Nowy użytkownik": "New user",
    "nazwa (a-z0-9._-)": "name (a-z0-9._-)",
    "hasło (min. 10 znaków)": "password (min. 10 characters)",
    "wyłącz": "disable",
    "włącz": "enable",
    "Usunąć użytkownika wraz z jego rozmowami, pamięcią i zadaniami?":
      "Delete this user together with their chats, memory and tasks?",
    /* ---------- onboarding / network ---------- */
    "Podaj kod parowania od administratora lub z innego urządzenia.":
      "Enter the pairing code from the administrator or from another device.",
    "Wpisz imię albo kod parowania.": "Enter a name or a pairing code.",
    "Połączono": "Connected",
    "Możesz zainstalować HYDRA": "You can install HYDRA",
    "Menu przeglądarki → Dodaj do ekranu głównego": "Browser menu → Add to Home screen",
    "Brak rozmów": "No conversations",
    "embeddings: ready": "embeddings: ready",
    /* ---------- railway / briefing ---------- */
    "Kolej": "Trains",
    "Dodaj trasę w Ustawieniach, aby widzieć najbliższe pociągi.":
      "Add a route in Settings to see the next trains.",
    "Najbliższe pociągi": "Next trains",
    "brak": "none",
    "punktualnie": "on time",
    "Brak nadchodzących połączeń.": "No upcoming departures.",
    "z cache": "from cache",
    "odjechał": "departed",
    "Kolej (PKP PLK)": "Trains (PKP PLK)",
    "Stacja początkowa": "Origin station",
    "Stacja końcowa": "Destination station",
    "Stacja docelowa": "Destination station",
    "Droga do peronu (min)": "Walk to platform (min)",
    "Zapisz trasę": "Save route",
    "Dane na żywo wymagają klucza API PKP PLK (Panel administratora).":
      "Live data requires a PKP PLK API key (Admin panel).",
    "Podaj stację początkową i końcową": "Enter the origin and destination station",
    "Trasa zapisana": "Route saved",
    "Integracje danych (administrator)": "Data integrations (admin)",
    "PKP PLK Open Data — klucz jest szyfrowany i nigdy nie trafia do modeli ani do logów.":
      "PKP PLK Open Data: the key is encrypted and never reaches the models or the logs.",
    "Zapisz klucz": "Save key",
    "klucz zapisany": "key saved",
    "klucz nieustawiony — dane na żywo wyłączone": "key not set — live data disabled",
    "Wklej klucz API": "Paste the API key",
    "Klucz PKP PLK zapisany": "PKP PLK key saved",
    "Kolej i briefing poranny": "Trains & morning briefing",
    "brak klucza": "no key",
    "Trasa do pracy": "Commute route",
    "Droga na peron (minuty)": "Walk to platform (minutes)",
    "Liczba połączeń (1–4)": "Number of departures (1–4)",
    "Dodaj trasę powrotną": "Add return route",
    "Powrót — stacja początkowa": "Return — origin station",
    "Powrót — stacja docelowa": "Return — destination station",
    "Powrót": "Return",
    "Do pracy": "To work",
    "Briefing poranny": "Morning briefing",
    "Włącz briefing": "Enable briefing",
    "Godzina (HH:MM, czas lokalny)": "Time (HH:MM, local time)",
    "Dni tygodnia (1 = poniedziałek)": "Weekdays (1 = Monday)",
    "Powiadomienia push o briefingu": "Push notifications for the briefing",
    "Zapisz ustawienia kolejowe": "Save train settings",
    "Podaj stację początkową i docelową": "Enter the origin and destination station",
    "Zapisano ustawienia kolejowe": "Train settings saved",
    /* ---------- fragments joined inside JS templates ---------- */
    "modeli": "models",
    "providerów": "providers",
    "wiad.": "msgs",

    "następne": "next",
    "ostatnio: ": "last seen: ",
    "ostatnio": "last seen",
    "priorytet": "priority",
    "prób": "attempts",
    "tokenów": "tokens",
    "pozostało": "left",
    "projekty:": "projects:",
    "Scalono": "Consolidated",
    "z": "of",
    "rekordów": "records",
    "wyniki dla": "results for",
    "rozmów": "chats",
    "pamięci": "memories",
    "zadań": "tasks",
    "Utworzono": "Created",
    "Kod:": "Code:",
    "ważny": "valid for",
    "min.": "min.",
    "Wpisz go na nowym urządzeniu.": "Enter it on the new device.",
    "niedostępne:": "unavailable:",
    "dane sprzed": "data from",

    "peron": "platform",
    "zapamiętywane w tej przeglądarce": "remembered in this browser",
    "English / Polski · zapamiętywane w tej przeglądarce": "English / Polski · remembered in this browser",
    "HYDRA · asystent na Raspberry Pi 5": "HYDRA · assistant on Raspberry Pi 5",
    "koszt API: 0.00 PLN": "API cost: 0.00 PLN"
  };

  /* English -> Polish (reverse), used when switching back to Polish */
  var PL = {};
  Object.keys(EN).forEach(function (pl) {
    var en = EN[pl];
    if (en && !(en in PL)) PL[en] = pl;
  });

  var SKIP_SEL = "pre, code, .msg .body, .row-title:not([data-i18n]), [data-i18n-skip]";

  function readLang() {
    try {
      var v = localStorage.getItem(STORE);
      return v === "pl" ? "pl" : "en";
    } catch (e) {
      return "en";
    }
  }

  var current = readLang();

  function locale() {
    return current === "pl" ? "pl-PL" : "en-GB";
  }

  /* Translate a Polish source fragment at build time (used inside JS templates). */
  function tr(text) {
    if (current === "pl") return text;
    return Object.prototype.hasOwnProperty.call(EN, text) ? EN[text] : text;
  }

  function map() {
    return current === "pl" ? PL : EN;
  }

  function isSkipped(el) {
    return !!(el && el.closest && el.closest(SKIP_SEL));
  }

  function translateNode(node, table) {
    var raw = node.nodeValue;
    if (!raw) return;
    var key = raw.trim().replace(/\s+/g, " ");
    if (!key) return;
    var hit = table[key];
    if (hit === undefined) return;
    var lead = /^\s*/.exec(raw)[0];
    var trail = /\s*$/.exec(raw)[0];
    var next = lead + hit + trail;
    if (next !== raw) node.nodeValue = next;
  }

  function translateElement(el, table) {
    for (var i = 0; i < el.attributes.length; i++) {
      var a = el.attributes[i];
      if (a.name === "placeholder" || a.name === "title" || a.name === "aria-label") {
        var hit = table[a.value.trim()];
        if (hit !== undefined && a.value !== hit) a.value = hit;
      }
    }
  }

  function apply(root) {
    var host = root || document.body;
    if (!host) return;
    var table = map();
    var walker = document.createTreeWalker(host, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        if (!n.nodeValue || !n.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        if (isSkipped(n.parentElement)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var nodes = [];
    var n;
    while ((n = walker.nextNode())) nodes.push(n);
    nodes.forEach(function (node) { translateNode(node, table); });
    var els = host.querySelectorAll ? host.querySelectorAll("[placeholder],[title],[aria-label]") : [];
    Array.prototype.forEach.call(els, function (el) {
      if (!isSkipped(el)) translateElement(el, table);
    });
    if (host === document.body) {
      document.documentElement.lang = current;
      markSwitches();
    }
  }

  function markSwitches() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-lang-set]"), function (btn) {
      btn.setAttribute("aria-pressed", btn.dataset.langSet === current ? "true" : "false");
    });
  }

  function emit() {
    try {
      window.dispatchEvent(new CustomEvent("hydra:lang", { detail: { lang: current } }));
    } catch (e) { /* ignore */ }
  }

  function setLang(lang) {
    current = lang === "pl" ? "pl" : "en";
    try { localStorage.setItem(STORE, current); } catch (e) { /* ignore */ }
    apply(document.body);
    emit();
  }

  /* live translation of content rendered later (views, sheets, toasts) */
  var pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    Promise.resolve().then(function () {
      pending = false;
      apply(document.body);
    });
  }

  function start() {
    apply(document.body);
    document.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest("[data-lang-set]") : null;
      if (btn) {
        e.preventDefault();
        setLang(btn.dataset.langSet);
      }
    });
    if (window.MutationObserver) {
      var obs = new MutationObserver(schedule);
      obs.observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  }

  window.hydraI18n = {
    get: function () { return current; },
    set: setLang,
    apply: apply,
    tr: tr,
    locale: locale
  };
  window.tr = tr;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
