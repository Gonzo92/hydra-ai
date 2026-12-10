# HYDRA — koncept produktu

Wersja 0.1 · 2026-11-30 · właściciel: Product Partner · status: do zatwierdzenia

## 1. Definicja

HYDRA zamienia dowolne posiadane urządzenie — stary PC, Raspberry Pi albo Android — w prywatny hub AI. Hub korzysta z darmowych providerów AI (a opcjonalnie z lokalnego modelu), udostępnia chatbota, automatyzacje i harmonogram, a telefon służy jako pilot. Dane zostają na urządzeniu. Bez abonamentu i bez chmury.

Zdanie produktu: **„Twój hub AI na sprzęcie, który już masz. Telefon to pilot.”**

## 2. Problem

- Abonamenty AI rosną i uzależniają od dostawcy.
- Rozmowy i pamięć trzymane w chmurze są poza kontrolą użytkownika.
- Ludzie mają niewykorzystany sprzęt: stary PC, Pi, telefon.
- Sam chatbot to za mało — potrzebne są automatyzacje, harmonogram i zadania w tle.

## 3. Co jest produktem

Dwie części, jedna całość:

- **Hub** — instalowany na wybranym urządzeniu. Odpowiada za providerów, politykę zero-cost, kolejkę, pamięć, zadania, automatyzacje, harmonogram, API, interfejs, administrację, backup i auto-start.
- **Klient** — cienka aplikacja. Rozmowa, historia, głos, powiadomienia, sterowanie zadaniami. Nie trzyma stanu poza tokenem urządzenia.

Cały stan żyje na hubie, więc każde urządzenie widzi tę samą historię i pamięć.

## 4. Trzy platformy huba

- **PC (Windows/Linux)** — pierwszy cel, najbardziej oczywisty start i najwięcej mocy.
- **Raspberry Pi** — hub 24/7: mało prądu, cicho, zawsze włączony.
- **Android** — eksperymentalny: Termux bez roota. Doze, bateria i temperatura mogą zabijać usługę, dlatego to POC z pomiarem, a nie obietnica 24/7.

## 5. Klient

Android teraz; web/PC w drugim kroku. Parowanie kodem lub QR, token urządzenia, pin TLS albo tailnet. Jedna historia, jedna pamięć, jeden stan — bo wszystko jest na hubie.

## 6. Zasady

- Zero płatnych wywołań. Brak dostępnej mocy = kolejka, nie płatny fallback.
- Dane na urządzeniu użytkownika; brak chmury i kont.
- Jedna aplikacja, trzy instalacje huba — bez osobnych edycji funkcji.
- Uczciwość: żadnych zmyślonych liczb, cen ani obietnic wydajności.
- Brak publicznej ekspozycji domyślnie; dostęp przez LAN lub tailnet.

## 7. Poza zakresem

SaaS i multi-user, marketplace, subskrypcje, trenowanie modeli, publiczne API, gwarancja 24/7 na Androidzie, obowiązkowy lokalny model.

## 8. Kryteria sukcesu

1. Instalacja huba na czystym PC i Pi w ≤ 15 min, z auto-startem po restarcie.
2. Pi: 7 dni ciągłej pracy, health ≥ 99%, bez ręcznego restartu.
3. Parowanie telefonu w ≤ 60 s; ta sama rozmowa i pamięć na telefonie i w web.
4. 100% ruchu przez zweryfikowane darmowe providery; przy braku mocy kolejka, nie płatny fallback.
5. Automatyzacja lub harmonogram wykonuje zadanie i wysyła powiadomienie na telefon.
6. Lokalny model: hub wykrywa brak zasobów i mówi to wprost, zamiast się wysypać.
7. Android jako hub: 8 h bez zabicia usługi, SoC < 45 °C, bez OOM. Inaczej status „eksperymentalny” albo odrzucenie.

## 9. Otwarte pytania

- Klient PC: web/PWA czy aplikacja natywna?
- Jeden hub na raz, czy wiele hubów i synchronizacja? (koncepcja: jeden hub, wiele klientów)
- Które darmowe providery przechodzą dziś weryfikację zero-cost?
- Minimalne wymagania sprzętowe dla lokalnego modelu.
