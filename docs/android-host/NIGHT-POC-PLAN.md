# Zakres: HYDRA dual-host POC

Wersja 1 — 2026-12-06 — **Draft — waiting for approval**

**Problem:** Pi i Pocket działają jako dwa niezależne serwery HYDRY. Pi zgłasza build `33e0b46`, Pocket odpowiada API v2, a oba zwracają `HTTP 200` na `/healthz`; jednak Pocket status z 02.12 dokumentuje starszy snapshot kodu, a repozytorium i checklisty nie opisują już bieżącego stanu. Klient Android potrafi wskazać pojedynczy adres serwera, lecz nie zapisuje dwóch profili z oddzielnymi sesjami.

**In:**
- Ustalić jeden śledzony w Git punkt odniesienia dla backendu i opisać, czym różnią się wdrożony Pi, działający Pocket i istniejące worktree; bez kopiowania backendu do osobnego repo.
- Zachować działające dane Pocket: wykonać kopię przed aktualizacją, a kod/schemat wyrównać wyłącznie przez pełną, kontrolowaną aktualizację — nie przez podmianę pojedynczych plików.
- Dostosować klienta, by zapisywał profile Pi i Pocket z osobnym adresem, pinem TLS, cookies, statusem parowania i stanem rozmów.
- Zdefiniować i sprawdzić wspólny zestaw funkcji API; oznaczać różnice możliwości hosta zamiast zakładać, że sama zgodność API v2 gwarantuje parytet.
- Sprawdzić podstawowy przepływ: połączenie, onboarding/parowanie, rozmowa strumieniowa i historia osobno na obu hostach.
- Wyjaśnić dostępne z LAN porty Pocket i domknąć nierozliczone AC13/AC14; nie wdrażać zmian na produkcyjnym Pi w ramach tego POC.

**Out:**
- Synchronizacja lub migracja rozmów i pamięci między niezależnymi bazami.
- Płatne modele, prepaid, kopiowanie kluczy dostawców z Pi, publikacja APK lub pełne wyrównanie wszystkich funkcji dodatkowych.
- Zmiany produkcyjnego serwera Pi.

**Gotowe, gdy:**
1. Oba serwery mają zanotowany build/schema/API i przechodzą wspólny zestaw testów podstawowego kontraktu; Pocket przechodzi wymagane testy trwałości i portów.
2. Ten sam APK pozwala wybrać Pi lub Pocket, osobno sparować urządzenie i wrócić do obu profili bez utraty sesji; rozmowa strumieniowa działa na obu przy dostawcy potwierdzonym jako 0 PLN.
3. Rozmowy pozostają rozdzielone między bazami, TLS używa właściwego pinu dla wybranego hosta, a z LAN dostępne są tylko udokumentowane porty.

**Pierwszy rezultat:** krótka macierz Pi / Pocket / APK z wersją kodu, schematu, API, funkcjami i testami, która wskaże bezpieczny wspólny baseline przed zmianami.

**Ryzyka:**
- Android/Termux może ubić usługę lub instalacja PostgreSQL na urządzeniu może się zatrzymać — przerwać przy pierwszym twardym błędzie z runbooka i zachować logi.
- Na Androidzie wykryto nieopisane listenery `0.0.0.0:34065`, `0.0.0.0:46201` i globalny IPv6 `:6100`; porty 34065 i 46201 są osiągalne z PC w LAN — ustalić ich właścicieli i ekspozycję przed odbiorem bezpieczeństwa.
- Raport z 02.12 zostawia AC13/AC14 otwarte i mówi, że AC16 rozmija się z aktualnym repo; bieżących wyników tych pomiarów nie odnaleziono w zapisanym raporcie.
- Pi ma 23 zmienione pliki `api/app` względem HEAD `2c33ebe`, a wdrożony build `33e0b46` jest ręcznie kopiowanym overlayem — nie aktualizować go przez `checkout` ani przypadkowy deploy.
- Raport z 02.12 potwierdzał odpowiedź Pocket przez Pollinations bez kopiowania klucza z Pi; jej dostępność trzeba potwierdzić ponownie przed testem rozmowy.
- Funkcje dodatkowe mogą różnić się między hostami — pokazywać jako niedostępne, zamiast zakładać pełną parytetowość.

**Decyzje potrzebne przed budową:**
- Zgoda na aktualizację klienta na S24 Ultra oraz kontrolowaną aktualizację istniejącego serwera Pocket po kopii zapasowej; obecny Pocket już działa, więc reinstalacja od zera nie jest celem.

**Założenia:** jeden Android-host (Galaxy S24 Ultra); Pi pozostaje produkcyjnym hostem; oba hosty mają osobne profile, dane i parowanie; nocny zakres jest POC, nie gotowym wydaniem.

**Właściciel:** Product Partner — zakres i odbiór; wykonanie oraz niezależna weryfikacja dopiero po zatwierdzeniu.
