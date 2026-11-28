# LOCAL-PROVIDER-REVIEW — niezależna weryfikacja

| Pole | Wartość |
| --- | --- |
| Zakres | lokalny provider (własny sprzęt) w `C:\AI\HYDRA-POCKET` |
| Baza | branch `experimental/android-host`, working tree z lokalnymi zmianami |
| Data | 2026-11-28 |
| Metoda | przegląd diffu, uruchomienie pełnego pytest w `api\.venv-test`, testy zachowania rejestru poza pytest, `node --check`, porównanie z `registry/providers.yaml` i `.env` |
| Zmiany | wyłącznie ten plik; zero commitów, zero zmian w kodzie |

**Werdykt: NO-GO.** AC1, AC2 i AC4 przechodzą, AC5 jest tylko częściowo potwierdzone, ale **AC3 nie przechodzi**: lokalny plik, który jest poprawnym YAML-em, lecz ma złą strukturę (np. `provider: "oops"`), wywraca `Registry.load()`, a więc start aplikacji. To nie jest „uszkodzony YAML składniowo”, ale realistyczny błąd użytkownika edytującego `local.yaml`.

## 1. Dowody uruchomieniowe

```text
cd C:\AI\HYDRA-POCKET\api
.\.venv-test\Scripts\python.exe -m pytest tests -q
84 passed in 0.73s

# bez nowych testów lokalnego providera
... --ignore=tests/test_local_provider.py
76 passed

# stare pliki testowe (bez local i bez widgetu)
... --ignore=tests/test_local_provider.py --ignore=tests/test_briefing_widget.py
71 passed

node --check dashboard/app.js
exit 0
```

Własny test rejestru (`lp_check.py`, plik tymczasowy poza repo):

```text
AC1 ids: ['cloud', 'paid']
AC1 cloud file ids: ['cloud', 'paid']
AC2 status/is_local: LOCAL True
AC2 eligibility: (True, 'ok')
AC2 effective_cost: (True, 'local_own_hardware')
PAID_BLOCKED: (False, 'status_paid_blocked')
AC3 provider_string -> CRASH AttributeError 'str' object has no attribute 'get'
AC3 top_level_list  -> CRASH AttributeError 'list' object has no attribute 'get'
AC3 provider_int    -> CRASH AttributeError 'int' object has no attribute 'get'
AC3 provider_list   -> CRASH AttributeError 'list' object has no attribute 'get'
AC3 valid_yaml_bad_url -> ok ids= ['cloud', 'paid'] + warning o złym URL
```

## 2. AC1 — POTWIERDZONE

- `enabled: false` daje dokładnie ten sam zestaw providerów co sam `providers.yaml` (test: `AC1 ids == AC1 cloud file ids`).
- 76 testów poza nowym plikiem local przechodzi; z tego 71 to testy istniejące przed tą zmianą, a 5 to nowy, niezwiązany `test_briefing_widget.py`.
- Uwaga do raportu Buildera: „76 starych + 8 nowych” jest nieprecyzyjne — starych jest 71, a 5 dodatkowych to testy widgetu, nie local providera. Nie wpływa to na AC1.

## 3. AC2 — POTWIERDZONE funkcjonalnie, z korektą opisu

- `status=LOCAL`, `is_local=True`, model `qwen2.5:7b` obecny, `eligibility(local, model)` zwraca `(True, "ok")`, a `effective_cost` zwraca `(True, "local_own_hardware")` (`registry.py:361–364`).
- **Niezgodność z treścią zlecenia:** „eligibility zwraca True z powodem local_own_hardware” — `eligibility` zwraca powód `"ok"`; `local_own_hardware` pochodzi z `effective_cost`. Funkcjonalnie provider jest routowalny, ale jeśli AC2 wymaga dokładnie pary `(True, "local_own_hardware")` z `eligibility`, to kryterium jest niespełnione. Do rozstrzygnięcia przez Product Partnera; test Buildera sprawdza właśnie `effective_cost` (`test_local_provider.py:87–89`).

## 4. AC3 — NIEPRZECHODZI (blokujące)

**Defekt D1:** `_local_dict()` zakłada, że `provider` jest mapą:

```python
# api/app/registry.py:234
p = raw.get("provider") or {}
```

`_load_local()` łapie tylko `TypeError` i `ValueError`:

```python
# api/app/registry.py:288
except (TypeError, ValueError) as exc:
```

Jeśli użytkownik wpisze poprawny YAML, ale zły typ — `provider: "oops"`, `provider: 5`, `provider: [1, 2]` albo cały plik jako listę — leci `AttributeError`, którego nikt nie łapie. `Registry.load()` jest wołane w lifespan aplikacji (`main.py`, start), więc **API nie wstaje**. To sprzeczne z AC3 („uszkodzony YAML nie wywraca startu aplikacji; błąd jest czytelny, nie cicho połknięty”).

**Poprawka po stronie Buildera:** sprawdzić `isinstance(raw, Mapping)` i `isinstance(raw.get("provider"), Mapping)` (albo złapać także `AttributeError`), wypisać warning z nazwą pliku i kontynuować z samymi providerami chmurowymi. Dodać test dla `provider: "oops"` i `provider: [1, 2]` do `test_local_provider.py`.

Błędny `base_url` jest obsłużony poprawnie (warning, provider pominięty) — to działa.

## 5. AC4 — POTWIERDZONE

`84 passed`, 0 pominięć, 0 błędów; czas 0,73 s. Brak `skipped` w wyniku.

## 6. AC5 — CZĘŚCIOWO / NIE DO POTWIERDZENIA

- `git diff -- registry/providers.yaml` w HYDRA-POCKET: pusty.
- `.env` w HYDRA-POCKET: plik nie istnieje, diff pusty.
- **Produkcja na Pi: nie sprawdzona** — brak połączenia z Pi (zgodnie z ograniczeniami). Lokalny checkout `C:\AI\HYDRA` **nie jest** na wcześniejszym baseline `2c33ebe`: HEAD to `b739592` i jest untracked `tools/` z obrazami/wideo. To wygląda na niezwiązane zmiany użytkownika, ale nie mogę potwierdzić „Pi nietknięte”; wymaga sprawdzenia po stronie użytkownika.
- Worktree HYDRA-POCKET zawiera też zmiany niezwiązane z local providerem (`android/`, `skills.py`, widget, `docker-compose.yml`), więc „diff lokalnego providera” trzeba czytać zawężony do `api/app/{registry,config,reporting,main,assistant}.py`, `dashboard/app.js`, `registry/local.yaml`, `docs/LOCAL-PROVIDER.md`.

## 7. Regresje — częściowo potwierdzone

| Obszar | Wynik | Dowód |
| --- | --- | --- |
| Zero-cost dla chmurowych | **PASS** | `PAID_BLOCKED` nadal `(False, "status_paid_blocked")`; gałąź `eligibility` dla cloud bez zmian, LOCAL tylko jako dodatkowy dozwolony status (`registry.py:396–404`) |
| Lokalny poza kosztami chmurowymi | **PASS dla bieżącej konfiguracji, ale D3** | `reporting.py:261–271` wyklucza lokalne ID z totals; `local` raportowane osobno (`:309–317`). D3: zapytanie lokalne (`:274–281`) **nie ma `synthetic = false`**, a gdy `local.yaml` zostanie wyłączony/usunięty, `local_ids` jest puste i historyczny ruch lokalny wpada z powrotem do totals chmurowych |
| Dashboard | **PASS składniowo** | `node --check dashboard/app.js` exit 0; statusTag LOCAL dodany; „Active providers” nadal etykietuje lokalne jako „verified” (`app.js:228`) — kosmetyczne |
| Bootstrap / overview | **PASS** | `assistant.py:1446` dopuszcza LOCAL; `main.py:294–297` liczy LOCAL w active_providers |
| `providers.yaml` | **PASS** | brak diffu |

**D2:** `reporting.py:274–281` — lokalne statystyki nie filtrują `synthetic = false`; syntetyczny ruch lokalnego providera byłby liczony jako realny. **D3:** brak trwałego oznaczenia historycznego „to był local”, więc po wyłączeniu `local.yaml` stare wiersze `provider='local'` wracają do statystyk chmurowych.

## 8. Drobne

- **D4 (kosmetyczny):** `docs/LOCAL-PROVIDER.md:60` mówi, że `base_url` musi zawierać `/v1`; kod (`registry.py:239`) sprawdza tylko `http(s)://host`, więc adres bez `/v1` przejdzie i dopiero request zwróci błąd.
- **D5 (kosmetyczny):** `dashboard/app.js:228` — kafelek „Active providers” nazywa lokalne „verified”, choć lokalny nie przechodzi weryfikacji darmowości.
- **D6 (opis):** raport Buildera „76 starych testów” zawiera 5 testów widgetu; starych jest 71.

## 9. Podsumowanie

| AC | Werdykt |
| --- | --- |
| AC1 | PASS |
| AC2 | PASS funkcjonalnie; opis „eligibility → local_own_hardware” nieścisły |
| AC3 | **FAIL (blokujące)** — strukturalnie zły YAML wywraca start |
| AC4 | PASS (84 passed, 0 skipped) |
| AC5 | CZĘŚCIOWO — diff `providers.yaml`/`.env` czysty; Pi niepotwierdzone, lokalny checkout prod na innym HEAD |
| Regresje | PASS dla bieżącej konfiguracji; D2/D3 do poprawy |

**Werdykt: NO-GO** do czasu naprawy D1 i dodania testu na strukturalnie zły `local.yaml`. D2/D3 są ważne dla poprawności statystyk, ale nie blokują startu.
