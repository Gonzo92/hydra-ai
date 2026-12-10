/* HYDRA admin dashboard i18n — browser-side only.
 * Source strings here are English; Polish is optional.
 * The choice is stored in localStorage under "hydra_ui_lang" ("en" | "pl").
 * Only interface text is translated: data from the database and API values
 * (ids, model names, statuses coming from the backend, log lines) stay as-is.
 */
(function () {
  var STORE = "hydra_ui_lang";

  /* English (source) -> Polish */
  var PL = {
    /* ---------- frame ---------- */
    "zero-cost gateway": "brama zero-koszt",
    "Operations": "Operacje",
    "Overview": "Przegląd",
    "Mobile": "Mobilny",
    "Providers": "Dostawcy",
    "Models": "Modele",
    "Usage & Quotas": "Użycie i limity",
    "Live Requests": "Żądania na żywo",
    "Task Queue": "Kolejka zadań",
    "Automation": "Automatyzacja",
    "Workflows": "Przepływy",
    "Benchmarks": "Benchmarki",
    "Platform": "Platforma",
    "Devices & Pairing": "Urządzenia i parowanie",
    "Users & Invites": "Użytkownicy i zaproszenia",
    "Backups": "Kopie",
    "Updates": "Aktualizacje",
    "System Health": "Stan systemu",
    "API Credentials": "Klucze API",
    "Settings": "Ustawienia",
    "loading…": "wczytywanie…",
    "API cost": "Koszt API",
    "checking": "sprawdzanie",
    "Refresh": "Odśwież",
    "Log out": "Wyloguj",
    "Sign in": "Wejdź",
    "Password": "Hasło",
    "Administrator sign-in. Credentials are stored as an argon2 hash on the Pi.":
      "Logowanie administratora. Dane są przechowywane jako hash argon2 na Pi.",
    "Sign-in failed.": "Nieprawidłowe hasło.",
    "App language": "Język aplikacji",
    /* ---------- page titles and subtitles ---------- */
    "live state of the zero-cost inference fabric": "stan bramy wnioskowania o zerowym koszcie",
    "compact AMOLED view, refreshes every 5 s": "kompaktowy widok AMOLED, odświeżanie co 5 s",
    "registry, health and enablement": "rejestr, kondycja i włączanie",
    "capabilities, pricing and routability": "możliwości, ceny i dostępność",
    "estimated local consumption, never fabricated": "szacowane lokalne zużycie, nigdy zmyślone",
    "most recent gateway traffic": "najnowszy ruch bramy",
    "asynchronous jobs waiting for free capacity": "zadania asynchroniczne czekające na wolne moce",
    "n8n automation surface": "powierzchnia automatyzacji n8n",
    "latency and success derived from real traffic": "opóźnienia i skuteczność z rzeczywistego ruchu",
    "every paired phone, pairing codes and revocation": "każdy sparowany telefon, kody parowania i unieważnianie",
    "profiles, invitation codes and registration": "profile, kody zaproszeń i rejestracja",
    "database dumps taken on demand, listed with size": "zrzuty bazy na żądanie, z rozmiarem",
    "installed version, schema and code timestamps": "zainstalowana wersja, schemat i znaczniki czasu kodu",
    "host resources on the Raspberry Pi": "zasoby hosta na Raspberry Pi",
    "provider keys, encrypted at rest": "klucze dostawców, szyfrowane w spoczynku",
    "policy, client wiring and operator actions": "polityka, podłączenie klienta i akcje operatora",
    /* ---------- common ---------- */
    "Provider": "Dostawca",


    "Models": "Modele",
    "Enabled": "Włączony",
    "Latency": "Opóźnienie",
    "Requests": "Żądania",
    "Tokens": "Tokeny",
    "Failures": "Błędy",
    "Actions": "Akcje",
    "Error": "Błąd",
    "State": "Stan",
    "Detail": "Szczegóły",
    "Role": "Rola",
    "Created": "Utworzono",
    "Updated": "Zaktualizowano",
    "Label": "Etykieta",
    "Size": "Rozmiar",
    "File": "Plik",
    "Code": "Kod",
    "Expires": "Wygasa",
    "Source": "Źródło",
    "Window": "Okno",
    "Alias": "Alias",
    "Client": "Klient",
    "Time": "Czas",
    "Task": "Zadanie",
    "Attempts": "Próby",
    "Next attempt": "Następna próba",
    "Queued": "W kolejce",
    "Running": "W toku",
    "Done": "Gotowe",
    "Failed": "Nieudane",
    "Save": "Zapisz",
    "Create": "Utwórz",
    "Delete": "Usuń",
    "Enable": "Włącz",
    "Disable": "Wyłącz",
    "Revoke": "Unieważnij",
    "Probe": "Sprawdź",
    "Close": "Zamknij",
    "Open": "Otwórz",
    "active": "aktywny",
    "revoked": "unieważnione",
    "enabled": "włączony",
    "disabled": "wyłączony",
    "unknown": "nieznane",
    "unavailable": "niedostępne",
    "available": "dostępne",
    "missing": "brak",
    "stored": "zapisany",
    "connected": "połączono",
    "degraded": "degradacja",
    "healthy": "sprawny",
    "Profile": "Profil",
    "Last seen": "Ostatnio widziany",
    "Username": "Użytkownik",
    "Display name": "Nazwa wyświetlana",
    "Conversations": "Rozmowy",
    "Memories": "Pamięć",
    "CPU": "Procesor",
    "Memory": "Pamięć",
    "Temperature": "Temperatura",
    "Disk": "Dysk",
    "Storage": "Dysk",
    "Uptime": "Czas działania",
    "Version": "Wersja",
    "Schema": "Schemat",
    "Directory": "Katalog",
    "Dumps": "Zrzuty",
    "Tasks": "Zadania",
    "Notes": "Uwagi",
    "Documentation": "Dokumentacja",
    "Policy": "Polityka",

    "Pairing": "Parowanie",
    "Profiles": "Profile",
    "Invitation codes": "Kody zaproszeń",
    "Registration": "Rejestracja",
    "Invites": "Zaproszenia",
    "Devices": "Urządzenia",
    "Paired devices": "Sparowane urządzenia",
    "Create backup now": "Utwórz kopię teraz",
    "Generate pairing code": "Wygeneruj kod parowania",
    "Create invite": "Utwórz zaproszenie",
    "Reload registry": "Przeładuj rejestr",
    "Reload provider registry": "Przeładuj rejestr dostawców",
    "Update password": "Zmień hasło",
    "Change admin password": "Zmiana hasła administratora",
    "New profile": "Nowy profil",
    "Existing dumps": "Istniejące zrzuty",
    "Create a dump": "Utwórz zrzut",
    "Client configuration": "Konfiguracja klienta",
    "Provider credentials": "Klucze dostawców",
    "Registration links": "Linki rejestracyjne",
    "Zone cost policy": "Polityka zerowego kosztu",
    "Zero-cost policy": "Polityka zerowego kosztu",
    "Observed performance": "Zaobserwowana wydajność",
    "Service checks": "Kontrole usług",
    "Provider health": "Kondycja dostawców",
    "Registry": "Rejestr",
    "Quota intelligence": "Analiza limitów",
    "Live requests": "Żądania na żywo",
    "Recent traffic": "Najnowszy ruch",
    "Requests per hour": "Żądania na godzinę",
    "Local ledger (rolling)": "Lokalny rejestr (kroczący)",
    "Average latency": "Średnie opóźnienie",
    "Success": "Skuteczność",
    "Samples": "Próbki",
    "no data": "brak danych",
    "no devices": "brak urządzeń",
    "no profiles": "brak profili",
    "no dumps yet": "brak zrzutów",
    "no open invites": "brak otwartych zaproszeń",
    "queue empty": "kolejka pusta",
    "registry empty": "rejestr pusty",
    "no requests recorded": "brak zapisanych żądań",
    "no models registered": "brak zarejestrowanych modeli",
    "no providers": "brak dostawców",
    "no traffic yet": "brak ruchu",
    "no measurements yet": "brak pomiarów",
    "ledger empty": "rejestr pusty",
    "no providers configured": "brak skonfigurowanych dostawców",
    "no routable models": "brak dostępnych modeli",
    "unused invitation codes": "niewykorzystane kody zaproszeń",
    /* ---------- toolbars, toasts, prompts ---------- */
    "API cost 0.00 PLN": "Koszt API 0.00 PLN",
    "nominal": "nominalny",
    "failed to load": "nie udało się wczytać",
    "profile created": "profil utworzony",
    "profile deleted": "profil usunięty",
    "device revoked": "urządzenie unieważnione",
    "backup created": "kopia utworzona",
    "password updated": "hasło zmienione",
    "registry reloaded": "rejestr przeładowany",
    "running pg_dump…": "uruchamianie pg_dump…",
    "paste key": "wklej klucz",
    "paste a key first": "najpierw wklej klucz",
    "current password": "obecne hasło",
    "new password (min 10 chars)": "nowe hasło (min. 10 znaków)",
    "optional": "opcjonalnie",
    "min 10 chars": "min. 10 znaków",


    "Valid hours": "Ważność w godzinach",
    "no key": "brak klucza",
    "unknown providers are excluded, never guessed": "nieznani dostawcy są pomijani, nigdy zgadywani",
    "then a pairing code works": "działa tylko kod parowania",
    "new profiles can be created": "można tworzyć nowe profile",
    "within range": "w normie",
    "thermal pressure": "presja termiczna",
    "throttling risk": "ryzyko throttlingu",
    "total": "łącznie",
    "Revoke this device? It loses access immediately.": "Unieważnić to urządzenie? Natychmiast traci dostęp.",
    "A pairing code attaches a new phone to the profile that issues it. It is valid for 10 minutes and can be used once.":
      "Kod parowania przypisuje nowy telefon do profilu, który go wydał. Jest ważny 10 minut i działa jednorazowo.",
    "Passwords are stored as argon2 hashes on the hub. The user signs in with the same username and password.":
      "Hasła są przechowywane jako hash argon2 na hubie. Użytkownik loguje się tym samym loginem i hasłem.",
    "Keys are encrypted with HYDRA_SECRET_KEY and stored in Postgres. They are never returned to the browser.":
      "Klucze są szyfrowane kluczem HYDRA_SECRET_KEY i trzymane w Postgresie. Nigdy nie wracają do przeglądarki.",
    "Runs pg_dump against the live database and stores a custom-format dump in the directory above. It does not touch providers or files outside that directory.":
      "Uruchamia pg_dump na żywej bazie i zapisuje zrzut w katalogu powyżej. Nie dotyka dostawców ani plików poza tym katalogiem.",
    "the hub never updates itself": "hub nigdy nie aktualizuje się sam",
    "no git metadata inside the container": "brak metadanych git w kontenerze",
    "public schema": "schemat public",
    "Host resources on the Raspberry Pi": "Zasoby hosta na Raspberry Pi",
    "Active providers": "Aktywni dostawcy",
    "Eligible models": "Dostępne modele",
    "Requests today": "Żądania dziś",
    "Tokens today": "Tokeny dziś",
    "Queued tasks": "Zadania w kolejce",
    "Capacity · daily": "Pojemność · dziennie",
    "Capacity · monthly": "Pojemność · miesięcznie",
    "Usage · 24h / 30d": "Użycie · 24h / 30 dni",
    "Quota & availability": "Limity i dostępność",
    "Last success": "Ostatni sukces",
    "Error streak": "Seria błędów",
    "routable right now": "dostępne teraz",
    "Quota / day": "Limit / dzień",
    "Queue": "Kolejka",
    "Aliases": "Aliasy",
    "Model matrix and quotas": "Macierz modeli i limity",
    "Capacity & usage per provider": "Pojemność i użycie u dostawców",
    "Workflow surface": "Powierzchnia przepływów",
    "Planned workflows": "Planowane przepływy",
    "Timestamps": "Znaczniki czasu",
    "How an update happens": "Jak przebiega aktualizacja",
    "Set new key": "Ustaw nowy klucz",
    "Envelope": "Koperta",
    "Policy": "Polityka",
    "Registration": "Rejestracja",
    "Devices": "Urządzenia",
    "Last 24 h by provider": "Ostatnie 24 h u dostawców",
    "Local ledger (rolling)": "Lokalny rejestr (kroczący)",
    "Synthetic": "Syntetyczne",
    "Peak": "Szczyt"
  };

  /* Polish -> English (reverse), used to switch back */
  var EN = {};
  Object.keys(PL).forEach(function (en) {
    var pl = PL[en];
    if (pl && !(pl in EN)) EN[pl] = en;
  });

  var SKIP_SEL = "pre, code, .mono, [data-i18n-skip]";

  function readLang() {
    try {
      var v = localStorage.getItem(STORE);
      return v === "pl" ? "pl" : "en";
    } catch (e) {
      return "en";
    }
  }

  var current = readLang();
  var TITLES = null;

  function locale() { return current === "pl" ? "pl-PL" : "en-GB"; }

  function tr(text) {
    if (current !== "pl") return text;
    return Object.prototype.hasOwnProperty.call(PL, text) ? PL[text] : text;
  }

  function table() { return current === "pl" ? PL : EN; }

  function isSkipped(el) {
    return !!(el && el.closest && el.closest(SKIP_SEL));
  }

  function apply(root) {
    var host = root || document.body;
    if (!host) return;
    var map = table();
    var walker = document.createTreeWalker(host, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        if (!n.nodeValue || !n.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        if (n.parentElement && n.parentElement.closest(SKIP_SEL)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var nodes = [];
    var n;
    while ((n = walker.nextNode())) nodes.push(n);
    nodes.forEach(function (node) {
      var raw = node.nodeValue;
      var key = raw.trim().replace(/\s+/g, " ");
      if (!key) return;
      var hit = map[key];
      if (hit === undefined) return;
      var lead = /^\s*/.exec(raw)[0];
      var trail = /\s*$/.exec(raw)[0];
      var next = lead + hit + trail;
      if (next !== raw) node.nodeValue = next;
    });
    var els = host.querySelectorAll ? host.querySelectorAll("[placeholder],[title],[aria-label]") : [];
    Array.prototype.forEach.call(els, function (el) {
      if (isSkipped(el)) return;
      for (var i = 0; i < el.attributes.length; i++) {
        var a = el.attributes[i];
        if (a.name === "placeholder" || a.name === "title" || a.name === "aria-label") {
          var hit = map[a.value.trim()];
          if (hit !== undefined && a.value !== hit) a.value = hit;
        }
      }
    });
    if (host === document.body) {
      document.documentElement.lang = current;
      Array.prototype.forEach.call(document.querySelectorAll("[data-lang-set]"), function (btn) {
        btn.setAttribute("aria-pressed", btn.dataset.langSet === current ? "true" : "false");
      });
    }
  }

  function emit() {
    try { window.dispatchEvent(new CustomEvent("hydra:lang", { detail: { lang: current } })); } catch (e) { /* ignore */ }
  }

  function setLang(lang) {
    current = lang === "pl" ? "pl" : "en";
    try { localStorage.setItem(STORE, current); } catch (e) { /* ignore */ }
    apply(document.body);
    emit();
  }

  var pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    Promise.resolve().then(function () { pending = false; apply(document.body); });
  }

  function start() {
    apply(document.body);
    document.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest("[data-lang-set]") : null;
      if (btn) { e.preventDefault(); setLang(btn.dataset.langSet); }
    });
    if (window.MutationObserver) {
      new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  }

  window.hydraI18n = { get: function () { return current; }, set: setLang, apply: apply, tr: tr, locale: locale };
  window.tr = tr;

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
