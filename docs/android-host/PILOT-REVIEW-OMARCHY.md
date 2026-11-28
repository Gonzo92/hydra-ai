# PILOT-REVIEW — kopia HYDRA-POCKET na Dellu (192.168.68.65)

| Pole | Wartość |
| --- | --- |
| Host | `gonzo@192.168.68.65` (hostname `omarchy`), katalog `/home/gonzo/work/hydra-pocket` |
| HEAD | `69de4f61c464100cfa0533b7eb5aab1e3cf2a805`, branch `experimental/android-host` |
| Data | 2026-11-28 |
| Metoda | SSH tylko do odczytu: git, pytest, node, find/grep, `du`; porównanie z Windows |
| Zmiany | wyłącznie ten plik; zero zmian, instalacji i commitów |

**Werdykt: GO z warunkami dla pilota.** Kod i testy są kompletne: czyste drzewo, 50 commitów, 96 passed, dashboard poprawny składniowo, brak sekretów w drzewie roboczym. Dwa warunki: w historii gita jest stary `certs/hydra.key` (usunięty commitem rotacyjnym, ale nadal w `.git`), a venv na Dellu jest **test-only** (brak m.in. `fastembed`, `onnxruntime`, `uvicorn`) i nie jest to nigdzie opisane; dokumentacja nadal podaje 29 testów.

## 1. Git i historia

```text
git rev-parse HEAD          69de4f61c464100cfa0533b7eb5aab1e3cf2a805
branch                      experimental/android-host
git status --porcelain      (puste)
git log --oneline | wc -l   50
git rev-parse --git-dir     .git          # prawdziwy katalog, nie plik-pointer
git fsck --no-reflogs --unreachable  (brak wyjścia)
```

Historia jest kompletna i lokalna (50 commitów, branch śledzi `origin/experimental/android-host`). To nie jest martwy pointer worktree.

## 2. Testy i dashboard

```text
cd /home/gonzo/work/hydra-pocket/api
../.venv/bin/python --version   -> Python 3.14.8
../.venv/bin/python -m pytest tests -q
96 passed in 0.49s

cd /home/gonzo/work/hydra-pocket
node --check dashboard/app.js   -> NODE_OK
```

Venv jest w **katalogu głównym** `.venv`, nie w `api/.venv` ani `api/.venv-test`. Przy uruchomieniu przez `../.venv/bin/python` Python wypisuje `RuntimeWarning: Unexpected value in sys.prefix`, ale testy przechodzą.

## 3. Sekrety — drzewo robocze

Po wykluczeniu `.git` i `.venv`:

```text
find . -type f \( -name .env -o -name pi.env -o -name '*.dump' -o -name '*.key' ... \)  -> brak
find . -type d \( -name secrets -o -name certs \)                                       -> brak
git grep -InE 'BEGIN ... PRIVATE KEY|AKIA...|sk-...' (poza docs/android-host)           -> brak
```

W `.venv` są dwa `cacert.pem` (publiczne bundle certifi) i ciąg `PRIVATE KEY` w źródłach `cryptography` — to nie są sekrety. **Ale:**

## 4. Sekret w historii gita — warunek bezpieczeństwa

```text
git log --all --oneline -- certs/hydra.key
d9cdd43 security: stop tracking certs/, rotate the self-signed TLS key
1a82fea phase2: read-only usage API, quota intelligence, ... TLS, mobile UI, n8n workflows

git cat-file -e HEAD:certs/hydra.key -> absent_in_head
```

- `certs/hydra.key` (28 linii) i `certs/hydra.crt` zostały dodane w `1a82fea`, a usunięte w `d9cdd43` (25.11.2026) z komunikatem „rotate the self-signed TLS key”; `.gitignore` zawiera `/certs/`.
- W **drzewie roboczym** klucza nie ma, więc twierdzenie „zero plików z secrets/” dla plików jest prawdziwe.
- W **historii** klonu `.git` stary klucz nadal jest. To stary, self-signed TLS key po rotacji, ale każdy, kto dostanie kopię z `.git`, może go odzyskać. Przed dystrybucją pilota poza zaufane maszyny: usunąć historię (`git filter-repo`/świeży clone bez `.git`) albo potwierdzić, że stary certyfikat jest unieważniony i nigdzie zaufany.

## 5. Brak fastembed/onnxruntime i venv test-only

`pip list` w `.venv` zawiera m.in. `pytest 9.2.0`, `fastapi`, `psycopg`, `cryptography`, `PyYAML`, ale **nie ma** `fastembed`, `onnxruntime` ani `uvicorn`.

- Testy ich nie dotykają: `api/tests` nie importuje `fastembed`/`onnxruntime`; jedyny import jest lazy w `api/app/embeddings.py:23`, a pełny pytest przechodzi bez tych pakietów.
- To jest bezpieczne **dla testów**, ale venv nie uruchomi aplikacji (`uvicorn` i część zależności runtime są nieobecne).
- **Nie jest to nigdzie zapisane**: `docs/PROJECT_STATE.md:48` nadal podaje `29 passed`, a `docs/HANDOVER.md:63` opisuje `.venv-test` na Windows, nie `.venv` na Dellu. Brakuje wpisu „pilot Dell: venv test-only, Python 3.14, bez fastembed/onnxruntime/uvicorn, 96 passed”.

## 6. Windows

```text
C:\AI\HYDRA-POCKET
git rev-parse HEAD -> 69de4f61c464100cfa0533b7eb5aab1e3cf2a805
git status --porcelain -> (puste)
git diff --stat -> (puste)
```

Brak nowych zmian; ten sam commit co Dell.

## 7. Rozmiary

```text
du -sh --exclude=.venv .   -> 12M
du -sh .venv               -> 84M
```

Zgodne z raportem Buildera: 12 MB kodu bez venv, 84 MB venv.

## 8. Defekty i poprawki

| # | Priorytet | Defekt | Poprawka |
| --- | --- | --- | --- |
| D1 | ważny (bezpieczeństwo) | Stary `certs/hydra.key` jest w historii `.git` (mimo usunięcia z HEAD). | Wyczyścić historię w kopii pilota lub dostarczyć bez `.git`; potwierdzić unieważnienie starego certyfikatu |
| D2 | ważny (dokumentacja) | Brak opisu, że `.venv` na Dellu jest test-only (Python 3.14, bez fastembed/onnxruntime/uvicorn); `PROJECT_STATE.md:48` podaje nieaktualne 29 passed. | Dodać sekcję do `HANDOVER.md`/`PROJECT_STATE.md`: komenda `cd api && ../.venv/bin/python -m pytest tests -q`, 96 passed, zakres venv; zaktualizować 29 → 96 |
| D3 | kosmetyczny | `RuntimeWarning: Unexpected value in sys.prefix` przy `../.venv/bin/python` z cwd `api`. | Uruchamiać przez ścieżkę bezwzględną albo venv w `api/`, albo ignorować (testy przechodzą) |

## 9. Werdykt

**GO z warunkami dla pilota testowego.** Kod, historia, testy, dashboard i czystość drzewa są w porządku. Przed uznaniem kopii za gotową do dystrybucji: usunąć/przewiązać historyczny `certs/hydra.key` i dopisać charakter venv (test-only, Python 3.14, bez fastembed/onnxruntime/uvicorn) oraz aktualny wynik 96 passed.
