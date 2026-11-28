# HYDRA Pocket — architektura (S24 Ultra)

Wersja: 1.0 · Data: 2026-11-27 · Baza kodu: `2c33ebe`, branch `experimental/android-host`
Dokumenty powiązane: `ARCH-AUDIT.md` (audyt), `ARCH-REVIEW.md` (review), `POC-SPEC.md`
(16 kryteriów), `INSTALLER-SPEC.md` (instalator), `POC-RUNBOOK.md` (wykonanie).

## 1. Założenia

| Element | Wartość |
|---|---|
| Urządzenie | Samsung Galaxy S24 Ultra, 12 GB RAM, arm64, Android 14+ (One UI) |
| Root / custom ROM | nie, i nie będzie |
| Rola | samodzielny host serwera HYDRA, praca ciągła na zasilaniu |
| Klienci | ten sam APK HYDRA, dashboard, SPA `/app/`, dowolny klient OpenAI-compatible |
| Zgodność | bez zmian w kodzie `api/` i `android/`; zmienia się tylko sposób uruchomienia |
| Sieć | LAN + opcjonalnie tailnet; brak wystawienia do internetu |

## 2. Układ procesów i portów

```
Android 14+ (bez roota)
│
├─ Termux (aplikacja, sandbox Androida)
│  ├─ postgres 18.7  (Bionic, patch USE_UNNAMED_POSIX_SEMAPHORES)   127.0.0.1:5432
│  ├─ runsvdir / service-daemon  (runit z termux-services)
│  ├─ ~/.termux/boot/hydra.sh → termux-wake-lock + sv up hydra
│  └─ ~/.hydra/  ← dane trwałe (poza repo)
│     ├─ pocket.env (600)   ├─ pgdata/   ├─ logs/   └─ postgres.log
│
└─ PRoot Debian 12 (katalog rootfs, współdzieli jądro Androida)
   ├─ uvicorn app.main:app                                            127.0.0.1:8000
   ├─ nginx  (TLS self-signed, ten sam zestaw location co produkcja)  0.0.0.0:8443
   └─ /opt/hydra  ← kopie kodu z rsync; /opt/hydra-venv (Python 3.11)
```

| Port | Gdzie słucha | Kto może się połączyć | Przeznaczenie |
|---|---|---|---|
| 5432 | `127.0.0.1` (Termux) | procesy w Termux i w PRoot | PostgreSQL |
| 8000 | `127.0.0.1` (PRoot) | tylko nginx w tym samym kontenerze | FastAPI/uvicorn |
| 8443 | `0.0.0.0` (PRoot) | LAN, ewentualnie tailnet | jedyne wejście z zewnątrz, TLS |

Porty 80/443 są niedostępne bez roota i nie są potrzebne. Nie ma Dockera, LiteLLM ani n8n.

## 3. Przepływ żądania

```
klient APK / przeglądarka / curl
   │  https://<telefon>:8443  (pin certyfikatu)
   ▼
nginx (8443)
   ├─ /app/, /                → pliki statyczne (webapp, dashboard)
   ├─ /healthz, /health        → proxy do 127.0.0.1:8000
   ├─ /assistant/api/*         → proxy + X-Hydra-Proxy + X-Hydra-Origin + X-Real-IP
   ├─ /admin/api/*             → proxy, ta sama ochrona
   └─ /v1/*                    → proxy, bez buforowania (SSE/streaming)
        │
        ▼
uvicorn (8000) → FastAPI → policy → registry → provider HTTPS (direct)
                                   └→ psycopg → PostgreSQL
```

Reguły zaufania bez zmian względem produkcji:

- `X-Hydra-Proxy` musi być równe tokenowi z `pocket.env`; nginx nadpisuje wartość klienta.
- `X-Hydra-Origin` liczy nginx z adresu transportowego, nie z nagłówka klienta.
- Loopback jest klasyfikowany jako `tailnet`, więc klient na tym samym telefonie **musi** użyć
  kodu parowania. To zachowanie produkcyjne, nie obejście.

## 4. Ścieżka startu i zatrzymania

```
boot Androida
 └─ Termux:Boot → ~/.termux/boot/hydra.sh
     ├─ termux-wake-lock
     └─ sv up hydra
         └─ pocket/service/run
             ├─ pg_ctl start (jako użytkownik Termux, nie root)
             ├─ pg_isready (do 60 s)
             └─ proot-distro login hydra -- /opt/hydra/pocket/start.sh
                 ├─ sprawdzenie env (DATABASE_URL, ADMIN_PASSWORD, PROXY_TOKEN)
                 ├─ uvicorn 127.0.0.1:8000
                 ├─ nginx -t, potem nginx (daemon off)
                 └─ wait -n → gdy któryś padnie: sprzątanie i restart przez runit
```

Zatrzymanie: `sv down hydra` → start.sh dostaje sygnał, zamyka uvicorn i nginx; Postgres
zostaje uruchomiony (celowo — restart usługi nie wymaga podnoszenia bazy).

## 5. Dane i ich trwałość

| Dane | Miejsce | Trwałość | Backup |
|---|---|---|---|
| Baza (rozmowy, pamięć, urządzenia, kolejka) | `~/.hydra/pgdata` | przez cały life apki, przeżywa restart | wymagany, poza telefon |
| Sekrety i konfiguracja | `~/.hydra/pocket.env` (600) | tak | poza telefon, ręcznie |
| Logi | `~/.hydra/logs` | rotacja po stronie skryptów | nie |
| Kod | `~/hydra` (Termux) → rsync do `/opt/hydra` | odtwarzalny z repo | nie |
| Certyfikat TLS | `/etc/nginx/certs` w rootfs | tak | nie |
| Model embeddingów (opcjonalnie) | cache w `/opt/hydra` | do ponownego pobrania | nie |

Ważne: `~/.hydra` jest w prywatnym katalogu aplikacji Termux, więc odinstalowanie Termuxa
lub wyczyszczenie danych **usuwa bazę**. To trzeba powiedzieć użytkownikowi wprost.

## 6. Zasoby na S24 Ultra

| Komponent | RAM (oczekiwany) | Uwaga |
|---|---|---|
| PostgreSQL (shared_buffers 96 MB, max_connections 15) | 180–260 MB | pomiar w POC |
| uvicorn + FastAPI | 100–160 MB | bez ONNX |
| nginx | 8–15 MB | |
| PRoot + Termux | 30–60 MB | narzut ptrace |
| **Razem bez embeddingów** | **~350–500 MB** | próg AC14: szczyt < 1,5 GB |
| Embeddingi (ONNX + model 224 MB) | 300–450 MB | opcjonalne, dopiero po pomiarze |

12 GB RAM daje zapas, więc nie projektujemy pod 4 GB. Oszczędzanie nadal ma sens tylko
tam, gdzie jest darmowe: brak LiteLLM, brak n8n, embeddingi wyłączone w iteracji 1.

Dysk: rootfs Debiana (~1,2 GB), venv z wheels (~600 MB), Postgres (~200 MB), dane i logi.
Rezerwa: minimum 5 GB wolnego przed instalacją.

## 7. Bezpieczeństwo

| Obszar | Rozwiązanie |
|---|---|
| Ekspozycja | tylko 8443; 8000 i 5432 wyłącznie loopback; brak port-forwardingu |
| TLS | self-signed z SAN `127.0.0.1`; klient przypina certyfikat (pin), bez `insecure` w docelowej konfiguracji |
| Uwierzytelnianie | hasło admina z `pocket.env`, kody parowania dla urządzeń, role `admin`/`user` |
| Tokeny `/v1` | `HYDRA_API_KEY` w nagłówku Bearer |
| Sekrety | plik 600, nigdy w repo, nie w logach, nie w argv |
| Izolacja | sandbox Androida + PRoot (uwaga: PRoot **nie jest** sandboxem względem aplikacji) |
| Aktualizacje | brak wsparcia Androida po EOL — urządzenie tylko LAN/tailnet |

Świadoma decyzja: rezygnujemy z `insecure` TLS nawet na LAN; pin kosztuje jedno wklejenie
odcisku przy parowaniu.

## 7a. Sieć i prywatność

Trzy różne rzeczy, które łatwo pomylić:

| Poziom | Co znaczy | Co jest potrzebne |
|---|---|---|
| Offline | brak internetu, asystent nadal odpowiada | lokalny model w LAN (Ollama/LM Studio) albo model na telefonie; HYDRA sama z siebie tego nie daje |
| Prywatnie | internet jest, ale serwer nie jest wystawiony publicznie, a dostęp masz tylko Ty | LAN albo tailnet; brak port-forwardingu |
| Publicznie | ktokolwiek w internecie może próbować się połączyć | **nie robimy tego** |

Tailscale daje poziom „prywatnie”: to mesh WireGuard, w którym telefon i Twoje urządzenia widzą
się po adresach `100.x.y.z`, bez przekierowania portów i bez publicznego adresu. Ruch do modeli
idzie bezpośrednio z telefonu do dostawcy po TLS — HYDRA nie jest pośrednikiem i nie ma żadnego
swojego serwera w chmurze.

Ograniczenia, które trzeba znać:

- Tailscale na Androidzie nie ma CLI, więc nie ma `tailscale serve` ani Funnel. Zostaje dostęp
  po adresie tailnet na porcie 8443 z pinem certyfikatu.
- Tailnet wymaga konta w Tailscale (control plane), choć dane lecą bezpośrednio między
  urządzeniami. To konto jest poza HYDRA i nie da się go usunąć z tej drogi.
- Prywatność transportu nie oznacza prywatności treści: dostawca darmowego modelu widzi prompt,
  tak jak każdy inny dostawca API. Jeśli to nieakceptowalne, zostaje model lokalny.
- Jeśli telefon ma być dostępny z zewnątrz, w tailnecie wystawiamy wyłącznie 8443. Porty 8000
  i 5432 zostają na loopbacku i nie są osiągalne z tailnetu.



## 8. Decyzje architektoniczne

| Id | Decyzja | Uzasadnienie | Konsekwencja |
|---|---|---|---|
| D1 | PostgreSQL natywnie w Termux, nie w PRoot | tylko ten build jest łatany pod brak semaforów SysV | dwa „światy” pakietów; health-check po TCP |
| D2 | `HYDRA_EXECUTION=direct` | LiteLLM nie ma sensu na telefonie | mniej RAM, te same ścieżki `/v1` |
| D3 | nginx zostaje | sprawdzona konfiguracja TLS, nagłówków i origin | ~10 MB, brak zmian w kodzie |
| D4 | runit + Termux:Boot | brak systemd, potrzebny restart po awarii i po boocie | jedna usługa, `sv up/down` |
| D5 | embeddingi wyłączone w iteracji 1 | 300–450 MB i wolny pierwszy embedding | pamięć kontekstowa działa słabiej do pomiaru |
| D6 | brak migracji danych produkcyjnych | POC na pustej bazie | później osobna decyzja o imporcie |
| D7 | APK jako etap 2 | UX i dystrybucja, ale dopiero po dowodzie, że backend działa | POC zostaje na Termuxie |
| D8 | brak roota, brak custom ROM | wymóg produktu | porty >1024, brak Dockera, ograniczenia w tle |

## 9. Ograniczenia, które architektura przyjmuje

1. Doze i zabijanie procesów: praca tylko na zasilaniu, wake lock, wyłączona optymalizacja
   baterii, na Androidzie 12+ wyłączone „ograniczenia procesów potomnych”.
2. PRoot spowalnia wywołania systemowe (ptrace); akceptowalne, bo inferencja idzie do chmury.
3. Brak aktualizacji bezpieczeństwa Androida — urządzenie nie może być wystawione publicznie.
4. Jedno urządzenie = jeden punkt awarii; backup bazy jest obowiązkowy, nie opcjonalny.
5. Bateria przy 24/7 na ładowarce: „Ochrona baterii” 85%, bez etui, kontrola temperatury.

## 10. Co musi potwierdzić test na S24 Ultra

| # | Hipoteza | Dowód |
|---|---|---|
| H1 | Termuxowy PostgreSQL 18.7 startuje i przyjmuje schemat bez poprawek | `schema-check.sh`, 0 błędów |
| H2 | Wszystkie wheels instalują się bez kompilacji na arm64 | log `pip --only-binary=:all:` |
| H3 | nginx i uvicorn działają w PRoot, pin TLS działa | AC5–AC10 |
| H4 | Klient APK paruje kodem i rozmawia przez `127.0.0.1:8443` | AC7, AC8 |
| H5 | Usługa przeżywa 8 h na zasilaniu i wraca po restarcie | AC12, AC13 |
| H6 | Szczyt pamięci mieści się w 1,5 GB | AC14 |

Wynik testu decyduje o kolejności dalszych kroków: jeśli H1 padnie, wracamy do wyboru bazy
(PGlite jako jedyna sensowna alternatywa, SQLite jako ostatnia); jeśli padnie H5, produkt
przestaje być „serwerem 24/7” i trzeba o tym zdecydować świadomie, a nie udawać, że działa.

## 11. Kolejność wdrożenia

1. Faza 0 — skrypty i runbook (gotowe, czekają na drugi review).
2. Faza 1 — wykonanie na S24 Ultra: instalacja, H1–H6, `POC-RESULTS.md`.
3. Faza 2 — niezależna weryfikacja wyników i decyzja o commicie.
4. Etap 2 — APK hosta (proot w aplikacji, foreground service), dystrybucja do ustalenia.
