# Instalator HYDRA Pocket — projekt (do zatwierdzenia)

Cel: zwykły użytkownik, kabel USB i jeden plik na komputerze. Bez roota, bez flashowania,
bez terminala wpisywanego ręcznie. Telefon dowolny: ARM64, Android 7+.

## 1. Czego się nie da i dlaczego

| Pomysł | Werdykt |
|---|---|
| Wersja z Google Play jako host | NIE. Stabilny Termux nie jest w Play (jest osobna, eksperymentalna gałąź z innym podpisem), a własna aplikacja-host z osadzonym Pythonem i Postgresem to tygodnie pracy i odrzucony wariant C. |
| Instalacja w 100% bez dotykania telefonu | NIE. Android wymaga włączenia opcji programisty, zezwolenia na debugowanie USB i potwierdzenia „Zezwól na debugowanie USB”. Tego nie omija żadne legalne obejście bez roota. |
| Instalator wyłącznie z telefonu, bez komputera | CZĘŚCIOWO. Możliwy wariant „Termux z F-Droid + jedna komenda”, ale wymaga wpisania komendy i nie jest „jeden klik”. |

Realistyczny cel: **jeden plik na PC i 3–4 dotknięcia na telefonie**, z których żadne nie
jest wpisywaniem komend.

## 2. Przebieg instalacji

```
[PC] installer.bat / installer.ps1
 ├─ 1. Sprawdza platform-tools (dołącza własne adb, nie wymaga instalacji)
 ├─ 2. Wykrywa telefon: ABI arm64, Android >= 7, RAM >= 4 GB, wolne >= 5 GB
 ├─ 3. Instaluje APK: Termux, Termux:API, Termux:Boot (wersje przypięte + SHA-256)
 ├─ 4. adb reverse tcp:8123 → serwuje bootstrap z komputera na 127.0.0.1 telefonu
 ├─ 5. Otwiera Termux i wpisuje JEDNĄ komendę (bez znaków specjalnych):
 │       curl -fsSL http://127.0.0.1:8123/b.sh -o ~/b.sh; bash ~/b.sh
 ├─ 6. bootstrap: pakiety, Debian w PRoot, venv, PostgreSQL, schemat, usługa, autostart
 ├─ 7. Uruchamia Termux:Boot (jedno otwarcie rejestruje autostart)
 └─ 8. Wypisuje: adres w LAN, gdzie jest hasło admina, jak sparować klienta
```

Kroki wykonywane przez użytkownika na telefonie:
1. Ustawienia → Informacje o telefonie → 7× „Numer kompilacji”.
2. Opcje programisty → Debugowanie USB (ON).
3. Po podłączeniu kabla: „Zezwól na debugowanie USB” (raz na komputer).
4. Na niektórych telefonach dodatkowo: „Instaluj przez USB” (Xiaomi) albo wyłączenie
   „Auto Blocker / Maksymalne ograniczenia” (Samsung One UI 6.1+).

## 3. Dlaczego tak, a nie inaczej

- **Bez publicznego hostingu.** Bootstrap idzie przez `adb reverse` na `127.0.0.1` telefonu,
  więc nie publikujemy skryptu w internecie i nie zależy to od GitHub ani cudzej domeny.
- **Jedna komenda, bez znaków specjalnych.** Bez potoku i cudzysłowów, żeby wpisywanie przez
  `adb shell input text` było odporne na klawiatury i nakładki. `;` i `-o` wystarczą.
- **APK z F-Droid, nie z Play.** Wersje przypięte, sumy SHA-256 zapisane w instalatorze;
  niezgodna suma = stop, bez instalacji.
- **Sekrety generowane na telefonie.** Instalator ich nie zna i nie loguje; hasło admina leży
  w `~/.hydra/pocket.env` (600). Komputer nie dostaje żadnego sekretu.
- **Idempotencja.** Ponowne uruchomienie aktualizuje APK i kod, nie rusza bazy ani sekretów.
- **Brak ukrytych zależności.** Instalator nie wymaga Dockera, Pythona na PC ani WSL.

## 4. Fallback, gdy automatyzacja zawiedzie

Instalator zawsze wypisuje ścieżkę ręczną z `POC-RUNBOOK.md`. Warunki, przy których się
wycofuje zamiast brnąć: brak `adb`, telefon nie autoryzowany, ABI nie-arm64, Android < 7,
mniej niż 4 GB RAM, mniej niż 5 GB miejsca, zablokowana instalacja przez nakładkę,
nieudany `pip install` na urządzeniu.

## 5. Ograniczenia, które trzeba powiedzieć użytkownikowi wprost

1. Telefon musi być non-stop na zasilaniu, inaczej Doze zabije usługę.
2. Android 12+ zabija nadmiarowe procesy w tle (limit ~32). Na 12L/13+ jest przełącznik
   w opcjach programisty; na 12 instalator próbuje `adb shell device_config`.
3. Porty 80/443 są niedostępne bez roota, więc adres to `https://<ip>:8443` z pinem certyfikatu.
4. Aktualizacje bezpieczeństwa Androida na starym telefonie się kończą — urządzenie tylko
   w LAN/tailnecie, bez wystawiania do internetu.
5. Telefon jako serwer oznacza jeden punkt awarii; dane trzeba backupować poza niego.

## 6. Kryteria akceptacji instalatora

| Id | Kryterium | Dowód |
|---|---|---|
| I1 | Instalator wykrywa brak kabla/autoryzacji i mówi co zrobić, bez śladu w telefonie | test na sucho |
| I2 | Instalacja od zera na czystym telefonie kończy się działającą usługą bez wpisywania komend przez użytkownika | zapis sesji |
| I3 | Sumy SHA-256 APK są sprawdzane; podmieniony plik zatrzymuje instalację | test z błędną sumą |
| I4 | Ponowne uruchomienie nie zmienia sekretów ani danych | hash env + zawartość bazy przed/po |
| I5 | Skrypt nie loguje sekretów ani nie wysyła ich poza telefon | przegląd logów |
| I6 | Instalator działa bez internetu na PC poza pobraniem APK (albo z jawnym komunikatem) | test offline |
| I7 | Po instalacji klient APK paruje się kodem i rozmawia — zgodnie z AC8 i AC7 POC | test na urządzeniu |

## 7. Kolejność

1. Verifier kończy review Fazy 0 (bez zmian w zakresie).
2. Builder poprawia Fazę 0 i dodaje `installer/` (PC) oraz `pocket/bootstrap.sh`.
3. Verifier sprawdza instalator statycznie: brak sekretów, sumy, fallback, idempotencja.
4. Test na S24 Ultra jako pierwszym urządzeniu, potem drugi telefon innego producenta.
