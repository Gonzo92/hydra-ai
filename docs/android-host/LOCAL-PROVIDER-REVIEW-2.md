# LOCAL-PROVIDER-REVIEW-2 — druga runda po poprawkach

| Pole | Wartość |
| --- | --- |
| Zakres | lokalny provider: migracja `is_local`, AC3, rozdzielenie totals, `/v1`, regresje |
| Repo | `C:\AI\HYDRA-POCKET`, branch `experimental/android-host`, working tree z lokalnymi zmianami |
| Data | 2026-11-28 |
| Metoda | przegląd diffu, pytest w `api\.venv-test`, własne testy rejestru poza pytest, `node --check`, próba ładowania prawdziwego `providers.yaml` |
| Zmiany | wyłącznie ten plik; zero commitów, zero zmian w kodzie |

**Werdykt: GO z warunkami.** Migracja jest bezpieczna (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS` jest w `schema.sql`), AC3 przechodzi na czterech wariantach złej struktury, a 91 testów jest zielonych. Otwarte są trzy drobne sprawy: nieścisły opis AC2 (`eligibility` zwraca `"ok"`, a `local_own_hardware` pochodzi z `effective_cost`), test migracji sprawdza tylko tekst kolumny, nie samo `ALTER`, oraz `enabled: "false"` w cudzysłowie jest traktowane jako prawda.

## 1. MIGRACJA — POTWIERDZONE (bez blokady)

`schema.sql` zawiera realną migrację, nie tylko definicję w `CREATE TABLE`:

```sql
-- api/app/schema.sql:44
ALTER TABLE request_log ADD COLUMN IF NOT EXISTS is_local boolean NOT NULL DEFAULT false;
-- :45
CREATE INDEX IF NOT EXISTS request_log_local_idx ON request_log (is_local, ts DESC);
```

- `CREATE TABLE IF NOT EXISTS request_log` (linia 23) **nie** zawiera `is_local` — kolumna jest dodawana przez `ALTER`, więc istniejące instalacje dostaną ją przy `db.migrate()`.
- `db.migrate()` (`api/app/db.py`) wykonuje cały `schema.sql` przy starcie, przed obsługą żądań.
- `ALTER ... IF NOT EXISTS` jest bezpieczny dla istniejącej tabeli z danymi; `NOT NULL DEFAULT false` na PostgreSQL 16/18 nie przepisuje tabeli.
- Zapis `request_log` w `orchestrator.py:381–395` zawiera `is_local` i przekazuje `bool(cand and cand.provider.is_local)`.
- Historyczny ruch jest oznaczany w wierszu, więc wyłączenie `local.yaml` nie przenosi go do sum chmurowych.

**Nie sprawdziłem na działającej bazie** — na tej maszynie nie ma `psql` ani serwera PostgreSQL. To dowód statyczny (schema + kod), nie wykonany `migrate()`.

## 2. AC3 — POTWIERDZONE

Test własny (`lp_check.py`, poza repo) na czterech wariantach:

```text
provider_string -> ok ids=['cloud','paid'], warning: "...provider' must be a mapping"
top_level_list  -> ok ids=['cloud','paid'], warning: "...must be a YAML mapping..."
provider_int    -> ok ids=['cloud','paid'], warning: "...provider' must be a mapping"
provider_list   -> ok ids=['cloud','paid'], warning: "...provider' must be a mapping"
```

Dodatkowo `test_local_provider.py` ma parametryzowany test dla tych samych czterech przypadków oraz test błędnego `base_url`. `_local_dict` sprawdza `Mapping` na poziomie root i `provider`, a `_load_local` łapie `AttributeError, TypeError, ValueError` (`registry.py:232–295`). Komunikat zawiera pełną ścieżkę pliku.

## 3. ROZDZIELENIE TOTALS — POTWIERDZONE

`reporting.py:205–226`:

```sql
-- chmura
FROM request_log WHERE ts > now() - interval '24 hours' AND is_local = false
-- lokalne
FROM request_log WHERE ts > now() - interval '24 hours' AND is_local = true AND synthetic = false
```

- Klucz to flaga w wierszu, nie bieżąca lista providerów, więc historia zostaje lokalna także po `enabled: false`/usunięciu `local.yaml`.
- Test `test_local_history_stays_out_of_cloud_totals` sprawdza, że SQL chmurowy ma `is_local = false`, lokalny `is_local = true` i `synthetic = false`, a lokalny nie filtruje po `provider`.
- **Uwaga:** test jest unitowy z `FakeDB`; nie wykonuje zapytania na prawdziwym PostgreSQL. Semantyka SQL jest poprawna, ale to nie jest test integracyjny.

## 4. `/v1` W BASE_URL — POTWIERDZONE bez regresji

- `_local_dict` wymaga `base_url.endswith("/v1")` (`registry.py:239–241`) po wcześniejszym `rstrip("/")`.
- Ograniczenie dotyczy **tylko** pliku `local.yaml`; `_load()` dla `registry/providers.yaml` nie ma tej walidacji. Prawdziwy rejestr ładowany bez lokalnego pliku daje 14 providerów:
  `mock, groq, gemini, openrouter, pollinations, cloudflare, mistral, cohere, cerebras, llm7, sambanova, nvidia, huggingface, zai`.
- Gemini ma `.../v1beta/openai`, które nie kończy się `/v1`, ale **nie jest** walidowane przez local loader — brak regresji.
- Test `test_base_url_without_v1_is_ignored_with_warning` potwierdza odrzucenie lokalnego adresu bez `/v1`.

## 5. TESTY I REGRESJE

```text
cd C:\AI\HYDRA-POCKET\api
.\.venv-test\Scripts\python.exe -m pytest tests -q
91 passed in 0.80s

.\.venv-test\Scripts\python.exe -m pytest tests\test_local_provider.py -q
15 passed
```

- 91 = 71 starych + 5 widgetu + 15 local (zgodnie z raportem Buildera).
- 0 skipped, 0 failed.
- `node --check dashboard/app.js` → exit 0.
- `PAID_BLOCKED` nadal blokowany: `eligibility(paid)` → `(False, "status_paid_blocked")` (test własny).
- `registry/providers.yaml`: `git diff` pusty.
- `.env`: plik nie istnieje, `git diff` pusty.
- Dashboard: kafelek „Active providers” ma teraz etykietę „enabled”, nie „verified” (`app.js:228`).

## 6. Defekty i uwagi

| # | Priorytet | Defekt | Plik:linia | Poprawka |
| --- | --- | --- | --- | --- |
| D1 | ważny (opis/AC) | AC2 mówi „eligibility zwraca True z powodem local_own_hardware”; faktycznie `eligibility` zwraca `(True, "ok")`, a `local_own_hardware` jest z `effective_cost`. | `api/app/registry.py:361–364`, `api/tests/test_local_provider.py:87–89` | Albo zmienić AC2 na „effective_cost zwraca local_own_hardware”, albo zwracać ten powód z `eligibility` dla LOCAL |
| D2 | ważny (test migracji) | Test `test_schema_marks_local_rows_persistently` sprawdza tylko, że w pliku jest tekst `is_local boolean NOT NULL DEFAULT false`; przeszedłby także wtedy, gdyby kolumna była tylko w `CREATE TABLE`, a `ALTER` zniknął. | `api/tests/test_local_provider.py:157–160` | Asercja na `ALTER TABLE request_log ADD COLUMN IF NOT EXISTS is_local` |
| D3 | kosmetyczny | `enabled: "false"` (string w cudzysłowie) jest truthy, więc lokalny provider zostanie włączony mimo „false”. | `api/app/registry.py:288–290` (`if not raw.get("enabled")`) | Akceptować tylko boolean `True`/`False` albo parsować string |
| D4 | kosmetyczny | `base_url` z `/v1beta` nie przejdzie dla local (świadome), ale dokumentacja nie mówi, że wymagany jest dokładnie sufiks `/v1`, a nie dowolne `/v1...`. | `docs/LOCAL-PROVIDER.md:60` | Doprecyzować „kończy się dokładnie na /v1” |

## 7. Czego nie dało się sprawdzić

- **Produkcja na Pi**: brak połączenia. Lokalny checkout `C:\AI\HYDRA` ma HEAD `b739592` i untracked `tools/` (obrazy/wideo), więc nie jest na wcześniejszym baseline `2c33ebe`; wygląda na niezwiązane zmiany, ale „Pi nietknięte” wymaga potwierdzenia przez użytkownika.
- **Realny `db.migrate()` na istniejącej bazie**: brak PostgreSQL na tej maszynie; dowód z `schema.sql` jest statyczny.
- **Integracyjny test totals**: `test_local_history...` używa `FakeDB`, nie prawdziwej bazy.

## 8. Werdykt

**GO z warunkami.** Funkcjonalnie lokalny provider działa, migracja jest obecna i bezpieczna, AC3 przechodzi, 91 testów jest zielonych, a `/v1` nie psuje chmurowych providerów. Przed uznaniem za domknięte: rozstrzygnąć D1 (opis AC2 vs kod), wzmocnić test migracji (D2) i potwierdzić, że Pi pozostało nietknięte.
