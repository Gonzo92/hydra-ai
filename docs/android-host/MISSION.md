# HYDRA Pocket — tablica misji

Cel: Android bez roota jako samodzielny host serwera. Pierwsze urządzenie: Samsung Galaxy S24 Ultra
(12 GB, Android 14+); S8 opcjonalnie jako drugi, słabszy test.
HYDRA, zgodny z istniejącymi klientami. Produkt, nie demonstracja.

Właściciel koordynacji: Product Partner. Worktree: `C:\AI\HYDRA-POCKET`,
branch `experimental/android-host`, baza `2c33ebe` (= produkcyjne `master`).

Zakaz w mocy: brak zmian w `C:\AI\HYDRA` (produkcja), brak wdrożeń na Raspberry Pi,
brak instalacji na telefonie przed potwierdzeniem tożsamości urządzenia,
brak płatnych usług i modeli zapasowych.

## Etapy

| # | Etap | Właściciel | Stan |
|---|------|-----------|------|
| 0 | Zamknięcie misji walidacyjnej (projekty A i B) | Product Partner | zrobione: A `9f864df`, B `72359dd`, B 11/11 testów |
| 1 | Izolowany worktree HYDRA-POCKET | Product Partner | zrobione |
| 2 | Audyt architektury hosta Android (dowody, warianty, budżet RAM) | Researcher | zrobione: `ARCH-AUDIT.md` (wariant A2) |
| 3 | Niezależny review architektury | Verifier | zrobione: `ARCH-REVIEW.md`, GO z warunkami, 8/11 potwierdzonych, 2 obalone |
| 4 | Specyfikacja POC + kryteria akceptacji do zatwierdzenia | Product Partner | zatwierdzona: `POC-SPEC.md`, 16 AC |
| 5 | Faza 0 POC: skrypty, config, runbook | Builder | w toku |
| 6 | Niezależna weryfikacja POC | Verifier | po etapie 5 |
| 7 | Deterministyczne sprawdzenia końcowe + commit | Product Partner | po etapie 6 |
| 8 | Milestone: testy na fizycznym S24 Ultra | Product Partner + operator | po etapie 7, wymaga urządzenia |

## Zasady dowodowe

- Twierdzenie bez dowodu (komenda, plik, źródło z datą) nie wchodzi do raportu.
- „Nie zweryfikowano” jest poprawną odpowiedzią; „powinno działać” nie jest.
- Verifier nie ufa raportom Buildera ani Researchera — powtarza sprawdzenie sam.
- Commit dopiero po niezależnej weryfikacji i deterministycznych testach.

## Otwarte pytania do operatora (nie blokują etapów 1–3)

1. Czy S24 Ultra ma już konkretną rolę i czy można na nim instalować (wymagane przed etapem 8).
2. Czy w tailnecie ma być widoczny jako osobny węzeł, czy wystarczy LAN.
3. Czy dane produkcyjne mają być migrowane, czy POC startuje na pustej bazie.
