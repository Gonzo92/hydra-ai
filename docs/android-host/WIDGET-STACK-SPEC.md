# Widget briefingu i jedna wersja na wszystkich hostach — specyfikacja

Status: **zaimplementowane lokalnie 2026-11-28, zbudowane, testy zielone; brak testu na urządzeniu.** Nic nie jest wdrożone na Pi ani na S24 Ultra.

Data: 2026-11-28. Autor: Product Partner.

## 1. Zakres

Dwie rzeczy, jedna decyzja architektoniczna:

1. Widget na ekran główny Androida pokazujący poranne pociągi.
2. Jedna wersja kodu i jeden stack na każdym hoście, na którym HYDRA działa.

Poza zakresem: zmiany w `C:\AI\HYDRA` (produkcja nietknięta), płatne usługi, nowe providery.

## 2. Co już działa (stan wyjściowy, sprawdzony w kodzie)

- `api/app/skills.py:623 due_briefing_users` — briefing odpala się tylko w dni
  z konfiguracji (domyślnie 1–5) i tylko w minucie z konfiguracji (domyślnie 06:30).
  Poza tą minutą nie ma żadnego zapytania do PLK.
- Cache: rozkład 45 s, indeks stacji 7 dni (`skills.py:224,480`).
- `briefing_notification` (`skills.py:642`) składa tekst bez modelu, z danych
  już pobranych.
- W aplikacji Android **nie ma** żadnego widgetu (`AppWidgetProvider`: brak).

Wniosek: wymaganie „nie sprawdzać cały czas” jest już spełnione po stronie backendu.
Brakuje wyłącznie warstwy widgetu i jednego punktu odczytu, który nie woła PLK.

## 3. Widget — zachowanie

| Element | Wymaganie |
| --- | --- |
| Zawartość | Dwa najbliższe pociągi w oknie 06:30–07:45 na dziś: godzina, stacja docelowa, peron, opóźnienie |
| Źródło danych | Snapshot z porannego briefingu; odczyt z cache, bez zapytania do PLK |
| Kiedy się odświeża | Raz rano, po wykonaniu briefingu; dodatkowo po dotknięciu widgetu (jedno ręczne odświeżenie) |
| Czego nie robi | Nie odpytuje PLK cyklicznie, nie budzi urządzenia w tle, nie tworzy alarmów |
| Brak danych | Napis „Brak danych na dziś” + data ostatniego snapshotu; dotknięcie próbuje raz pobrać |
| Poza oknem 06:30–07:45 | Pokazuje dzisiejszy snapshot z godziną pobrania; po 10:00 pokazuje „Brak pociągów w oknie” |
| Dzień wolny | W sobotę i niedzielę pokazuje ostatni roboczy snapshot z datą |

## 4. Widget — kryteria akceptacji

- AC-W1: Po porannym briefingu widget pokazuje dokładnie dwa pociągi z okna 06:30–07:45, zgodne z tym samym snapshotem, który poszedł w powiadomieniu.
- AC-W2: W trybie samolotowym widget pokazuje ostatni snapshot z widoczną datą i godziną pobrania, bez błędu i bez pustego ekranu.
- AC-W3: W ciągu 24 h bez dotykania widgetu liczba zapytań do PLK wynosi 1 (jedno poranne), potwierdzona licznikiem w bazie lub logiem.
- AC-W4: Dotknięcie widgetu wykonuje najwyżej jedno zapytanie i kończy się w ≤ 5 s lub komunikatem o braku sieci.
- AC-W5: Widget nie zmienia konfiguracji briefingu użytkownika; godzina i dni zostają te same.

## 5. Jedna wersja, jeden stack

Zasada: **jeden kod, jedna wersja, różnice tylko w skryptach startowych hosta**.

| Warstwa | Pi (produkcja) | PC (Windows/WSL2) | Pocket (Android) |
| --- | --- | --- | --- |
| Kod API, dashboard, nginx template | ten sam commit | ten sam commit | ten sam commit |
| Wersja | `HYDRA_VERSION` z `git describe --always` | identyczna | identyczna |
| Baza | Postgres 16 → 17 | Postgres wersja z compose | Postgres 18 (Termux) |
| Uruchomienie | `docker compose up -d` | `docker compose up -d` w WSL2 | `pocket/start.sh` natywnie |
| Różnice | brak | brak | tylko `pocket/` (Termux, PRoot, nginx conf) |

Wymagania:

- AC-S1: `/healthz` zwraca wersję; ta sama wartość na każdym hoście po wdrożeniu tego samego commita.
- AC-S2: `api/`, `dashboard/`, `webapp/`, `nginx/` nie zawierają gałęzi „jeśli Android” — różnice hosta tylko w `pocket/`.
- AC-S3: Ten sam zestaw testów (`python -m pytest tests -q -rs`) przechodzi na Pi i na Pocket; na PC wynik nie gorszy niż na Pi.
- AC-S4: Wersja bazy jest jawnie raportowana przez `/healthz` lub panel, więc rozjazd 16/18 jest widoczny, a nie domyślany.

## 6. Decyzja do podjęcia: ile hostów

Rekomendacja: **dwa środowiska produkcyjne — Pi i Pocket** — plus Windows wyłącznie
jako stanowisko deweloperskie, nie jako host dla użytkownika.

Uzasadnienie: Windows jako trzeci host nie daje nowej funkcji (dostęp z peceta jest
już przez PWA i klienta Android), a dokłada trzecią ścieżkę startu, trzecią wersję
bazy i trzecie miejsce, w którym coś może się rozjechać. Pi i PC rozdzielamy
wyłącznie rolami: Pi = produkcja, PC = dev, ten sam compose i ten sam commit.

## 7. Kolejność

1. Zatwierdzenie tej specyfikacji (operator).
2. Endpoint snapshotu briefingu + odczyt bez PLK (Builder).
3. Widget `AppWidgetProvider` + odświeżanie po briefingu i po dotknięciu (Builder).
4. `HYDRA_VERSION` w `/healthz` i w panelu (Builder).
5. Niezależna weryfikacja AC-W1…W5 i AC-S1…S4 (Verifier).
6. Test na S24 Ultra i zapis dowodów w `POC-RESULTS.md`.
