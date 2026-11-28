# LOCAL-PROVIDER-REVIEW-3 — delta: normalizacja `enabled`

| Pole | Wartość |
| --- | --- |
| Zakres | tylko normalizacja `enabled` w `registry/local.yaml` |
| Repo | `C:\AI\HYDRA-POCKET`, HEAD `fc402bd`, zmiany niezacommitowane |
| Data | 2026-11-28 |
| Metoda | przegląd `_enabled`, bezpośrednie testy rejestru poza pytest, pełny pytest, diff |
| Zmiany | wyłącznie ten plik; zero commitów, zero zmian w kodzie |

## 1. Kod

`api/app/registry.py:281–305`:

- string po `strip().lower()`: `0/false/no/off` → `False`; `1/true/yes/on` → `True`;
- inny niepusty string → `warning` z nazwą pliku i `interpreted as true`, zwraca `True`;
- pusty string → `False` bez warningu;
- `bool` → bez zmian; `int` 0/1 → odpowiednio; `None` → `False`;
- inne typy → warning i `bool(value)`.

## 2. Dowód bezpośredni (nie test Buildera)

Plik tymczasowy `enabled_check.py`, wywołany w `api\.venv-test`:

```text
enabled='"false"'  ids=['cloud']            warnings=[]
enabled='"False"'  ids=['cloud']            warnings=[]
enabled='"FALSE"'  ids=['cloud']            warnings=[]
enabled='"0"'      ids=['cloud']            warnings=[]
enabled='"no"'     ids=['cloud']            warnings=[]
enabled='"off"'    ids=['cloud']            warnings=[]
enabled='false'    ids=['cloud']            warnings=[]
enabled='False'    ids=['cloud']            warnings=[]
enabled='0'        ids=['cloud']            warnings=[]
enabled='true'     ids=['cloud','local']    warnings=[]
enabled='TRUE'     ids=['cloud','local']    warnings=[]
enabled='True'     ids=['cloud','local']    warnings=[]
enabled='1'        ids=['cloud','local']    warnings=[]
enabled='"true"'   ids=['cloud','local']    warnings=[]
enabled='"1"'      ids=['cloud','local']    warnings=[]
enabled='"yes"'    ids=['cloud','local']    warnings=[]
enabled='"on"'     ids=['cloud','local']    warnings=[]
enabled='"maybe"'  ids=['cloud','local']    warnings=["... enabled='maybe' interpreted as true (use true/false)"]
enabled='[]'       ids=['cloud']            warnings=["... enabled=[] interpreted as False ..."]
enabled='{}'       ids=['cloud']            warnings=["... enabled={} interpreted as False ..."]
enabled='2'        ids=['cloud','local']    warnings=["... enabled=2 interpreted as True ..."]
```

- `"false"` i warianty **nie ładują** lokalnego providera.
- `"maybe"` daje warning z pełną ścieżką pliku i interpretacją, `load()` nie rzuca wyjątku, provider jest traktowany jako włączony.
- `true`/`false` bez cudzysłowów zachowują się jak wcześniej (bool).
- `off`, `yes`, `on`, `"FALSE"` działają zgodnie z opisem, choć nie wszystkie są w testach Buildera.

## 3. Testy i regresje

```text
cd C:\AI\HYDRA-POCKET\api
.\.venv-test\Scripts\python.exe -m pytest tests -q
96 passed in 0.83s

.\.venv-test\Scripts\python.exe -m pytest tests\test_local_provider.py -q
20 passed
```

- 96 passed, 0 skipped, 0 failed.
- `registry/providers.yaml`: `git diff` pusty.
- `.env`: plik nie istnieje, `git diff` pusty.
- Brak nowych commitów: HEAD nadal `fc402bd`; zmiany lokalne niezacommitowane.

## 4. Uwagi

- Test Buildera pokrywa 4 warianty cytowanego `false` (`"false"`, `"False"`, `"0"`, `"no"`) i `"maybe"`; `"off"`, `"yes"`, `"on"` nie mają osobnych testów, ale działają w teście bezpośrednim. To luka pokrycia, nie defekt.
- `enabled: 0.0` (float) nie jest objęte opisem; kod traktuje to jako `False` z warningiem, co jest spójne z „niepusta wartość → true” tylko częściowo. Poza zakresem tej delty.

## 5. Werdykt

**GO.** Delta jest poprawna, nie zmienia zachowania `true`/`false`, a `"false"` i `"maybe"` zachowują się dokładnie tak, jak zadeklarował Builder. Temat lokalnego providera można uznać za zamknięty po stronie weryfikacji; pozostaje decyzja użytkownika o wdrożeniu.
