# MARKET-RESEARCH — czy HYDRA ma konkurencję?

| Pole | Wartość |
| --- | --- |
| Zleceniodawca | Product Partner (misja koordynacyjna OpenBot) |
| Data dostępu do źródeł | 2026-11-27 |
| Kontekst | HYDRA Pocket: serwer HYDRA na własnym Androidzie; urządzenie bieżące to Samsung Galaxy S24 Ultra (12 GB, Android 14+), Samsung Galaxy S8 (4 GB, Android 9) tylko opcjonalnie |
| Metoda | oficjalna dokumentacja, repozytoria GitHub (API: licencja, gwiazdki, ostatni commit, wydanie), strony produktów; bez zakładania kont, bez płatności, bez instalacji |
| Ograniczenie | wyszukiwarka internetowa nie zwracała wyników, więc dobór produktów opiera się na liście z briefu i znanych projektach; to przegląd jakościowy, nie badanie udziału w rynku |

## 0. Jak czytać ten raport

- **✓** — funkcja potwierdzona w źródle wskazanym w tabeli źródeł (S1–S25).
- **—** — brak funkcji potwierdzony w dokumentacji lub w opisie repozytorium; nie oznacza, że nie da się jej dopisać.
- **?** — nieustalone; brak źródła albo funkcja istnieje tylko w wersji płatnej/chmurowej, której nie sprawdzałem.
- **POTWIERDZONE / PRAWDOPOBNE / NIEWERYFIKOWANE** — kategoria pewności twierdzenia, jak w audycie architektury.
- „Gwiazdki” i daty wydań pochodzą z GitHub API z 2026-11-27 i zmieniają się codziennie.

## 1. Streszczenie (10 zdań)

1. Nie ma na rynku jednego produktu, który łączy wszystkie założenia HYDRA; najbliżej pod względem funkcji asystenta jest Open WebUI, a pod względem harmonogramów — Khoj.
2. Open WebUI ma pamięć, cykliczne automatyzacje, multi-user, MCP/tools, działa w pełni offline, wystawia własne API `/api/v1/chat/completions`, a instaluje się przez `pip` — to najpoważniejszy konkurent i można go postawić na tym samym Androidzie.
3. Khoj ma harmonogramy, agentów, deep research i self-hosting, ale nie ma bramki OpenAI-compatible ani polityki kosztów, a jego wydania są rzadsze.
4. Home Assistant wygrywa automatyzacjami, głosem i integracjami, ale nie jest asystentem z pamięcią ani bramką modeli; to raczej partner integracyjny niż zamiennik.
5. LiteLLM, Portkey i Bifrost robią routing, fallback i budżety lepiej niż HYDRA, ale nie mają asystenta, pamięci domowników ani klienta.
6. PocketPal AI pokazuje, że „asystent w jednym APK, bez konta i chmury” już istnieje — z lokalnym modelem i opcjonalnym lokalnym serwerem API — ale bez pamięci, harmonogramów i multi-user.
7. Tasker, MacroDroid i Automate dowodzą, że automatyzacja Androida jest dojrzała, ale nie mają wbudowanego asystenta AI; łączenie ich z LLM jest DIY.
8. HYDRA nie jest unikalna w pojedynczych funkcjach; jest unikalna w kombinacji: bramka z **wymuszaną polityką zero-cost** + asystent domowy z pamięcią + parowanie urządzeń bez kont + host na Androidzie + deterministyczne skills.
9. Najsłabsze punkty HYDRA na tle rynku to brak trybu w pełni offline, brak integracji (smart home, kalendarz, poczta), brak MCP i słabsza dojrzałość pamięci niż Letta/mem0.
10. Pozycjonowanie powinno brzmieć „rozliczalny, darmowy mózg domu na sprzęcie, który już masz”, a nie „lepszy ChatGPT”; alternatywnie HYDRA może być warstwą pod Open WebUI lub Home Assistant, a nie ich zamiennikiem.

## 2. Mapa kategorii

| Kategoria | Co rozwiązuje | Przedstawiciele | Gdzie jest HYDRA |
| --- | --- | --- | --- |
| A. Asystenci AI na Androidzie | czat, głos, narzędzia na telefonie | PocketPal, ChatGPT, Gemini, Bixby | klient Android + **serwer** na telefonie (odwrotny model) |
| B. Automatyzacja Androida | wyzwalacze, akcje, integracje z systemem | Tasker, MacroDroid, Automate | brak; HYDRA automatyzuje zadania AI, nie system |
| C. Self-hosted asystenci i chat | czat, RAG, agenci, multi-user | Open WebUI, LibreChat, AnythingLLM, Khoj, Dify | asystent + bramka w jednym procesie |
| D. Automatyzacja i workflow | harmonogramy, integracje, orkiestracja | n8n, Node-RED, Home Assistant | harmonogramy wbudowane, mało integracji |
| E. Bramki OpenAI-compatible | routing, fallback, limity, koszty | LiteLLM, Portkey, Bifrost, OpenRouter | polityka zero-cost + fallback + kolejka |
| F. Pamięć i kontekst | pamięć długoterminowa, graf, RAG | Letta, mem0, Zep, Khoj | pamięć kategoriami + supersede, bez grafu |
| G. „Linux w APK” | uruchomienie serwera na Androidzie bez roota | Termux, Omalauncher, Automa, Andronix, UserLAnd | HYDRA Pocket to warstwa **serwerowa** nad tym, nie nowa technologia uruchomienia |

## 3. Tabela porównawcza

Legenda: ✓ potwierdzone, — brak potwierdzony, ? nieustalone. Kolumna „Android host” = czy **serwer** (nie klient) działa na Androidzie bez roota.

| Produkt | Model / licencja | Konto / chmura | Offline | Pamięć | Automatyzacje | Przypomnienia | API OpenAI-compat | Routing multi-provider | Polityka 0-cost | Skills / tools | Push | Multi-user | Android host |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **HYDRA** | własny, repo lokalne | nie | — (zawsze chmura) | ✓ kategorie | ✓ harmonogramy | ✓ + potwierdzenie | ✓ `/v1` | ✓ | ✓ `FREE_VERIFIED` | ✓ deterministyczne | ✓ Web Push | ✓ parowanie | ? (planowane, Termux) |
| Open WebUI | własna „Open WebUI License” (BSD-3 + branding) | nie | ✓ | ✓ | ✓ automations | ? | ✓ `/api/v1/chat/completions` | ? (jeden lub wiele connection) | — | ✓ MCP/tools | ? | ✓ | ✓ (pip, Python 3.12) |
| Khoj | AGPL-3.0 | opcjonalnie cloud | ✓ self-host | ? (RAG/notatki) | ✓ | ✓ (wynik automacji) | — | — | — | ✓ agenci, research | ? | ? | — (desktop/web) |
| LibreChat | MIT | nie | ✓ | ? | — | — | — | ✓ (jako klient) | — | ✓ MCP, agents, skills | ? | ✓ | ? (Node) |
| Home Assistant | Apache-2.0 | opcjonalnie cloud | ✓ | — | ✓ | ✓ | — | — | — | ✓ intencje, MCP server | ✓ aplikacja | ✓ | — (serwer na Linux/HAOS) |
| n8n | fair-code, Sustainable Use License | nie (self-host) | ✓ | ? (memory agenta) | ✓ schedule trigger | ? | — | — | — | ✓ 400+ integracji, MCP | ? | ? | ? (Node) |
| Letta | Apache-2.0 | nie | ✓ | ✓ memory blocks | — | — | ✓ (App Server) | — | — | ✓ | — | — | ? (Docker) |
| LiteLLM | MIT (rdzeń) + enterprise | nie | ✓ | — | — | — | ✓ | ✓ | — (budżety, nie free-tier) | — | — | ? | ? (Python) |
| Portkey Gateway | MIT | opcjonalnie cloud | ✓ | — | — | — | ✓ | ✓ | — | — | — | ? | ? |
| PocketPal AI | MIT | nie | ✓ | — | — | — | ? (lokalny serwer w Plus) | — | ✓ (model lokalny) | ✓ tools | — | — | ✓ |
| Tasker | płatne 4,49 USD | nie | ✓ | — | ✓ | ✓ | — | — | — | ✓ pluginy | ✓ | — | ✓ |
| AnythingLLM | MIT | nie | ✓ | ✓ RAG | — | — | — | ✓ (jako klient) | — | ✓ agenci | ? | ✓ | ? (desktop/Docker) |
| Dify | zmodyfikowany Apache-2.0 | opcjonalnie cloud | ✓ | ? | ✓ workflow | — | ✓ | ✓ | — | ✓ | ? | ✓ | ? (Docker) |
| Termux + ręczny stack | GPL-3.0 (Termux) | nie | ✓ | zależy | zależy | zależy | zależy | zależy | zależy | zależy | zależy | zależy | ✓ |
| Omalauncher | repo bez SPDX (NOASSERTION); dystrybucja przez Play | nie | ✓ | — | — | — | — | — | — | ✓ agenci kodowania, Arch | — | — | ✓ (Arch w proot) |
| Automa | GPL-3.0 | nie | ✓ | — | — | — | — | — | — | ✓ opencode, Claude Code, Codex | — | — | ✓ (Alpine w PRoot, Android 15+) |

Uwagi do tabeli:

- **Open WebUI** — źródło funkcji: strona „Features” wymienia „Memory: The AI remembers facts about you across conversations”, „Automations: Schedule prompts to run automatically on recurring schedules”, MCP/OpenAPI tools oraz multi-user „from day one” (S1). README: „built to run entirely offline”, „OpenAI-compatible APIs for local and cloud models”, instalacja `pip install open-webui` na Pythonie 3.12 (S2). API na zewnątrz: `POST /api/v1/chat/completions` i `/api/v1/models` z nagłówkiem `Authorization: Bearer`, czyli te same endpointy co web UI (S26).
- **Khoj** — „Automations are a powerful feature within Khoj to schedule repeated jobs… run your query automatically at a scheduled time and frequency” (S3); opis repo: „Build custom agents, schedule automations, do deep research” (S4).
- **Home Assistant** — Assist „can work locally or… use one of the latest large language models” (S5); integracja MCP Server wystawia narzędzia dla aplikacji AI (S6); brak pamięci długoterminowej w dokumentacji integracji Conversation (S7).
- **LibreChat** — opis repo wymienia „Agents, MCP, Skills… Secure Multi-User Auth” (S8); dokumentacja feature page nie zawiera sekcji o pamięci (S9); strona `/features/memory` zwraca stronę główną, więc pamięci nie potwierdzam.
- **LiteLLM** — dokumentacja reliability: fallbacks, retries, cooldowns (S10); cost tracking i budżety (S11); brak mechanizmu weryfikacji, czy provider jest darmowy — to nie to samo co budżet.
- **PocketPal** — „No account, no cloud, no internet required”; opcjonalny „local API server” w płatnym PocketPal Plus (S12). Brak automatyzacji i pamięci w opisie.
- **Tasker** — cena 4,49 USD w Play Store (S13), 1 mln+ instalacji; oficjalna strona opisuje wyzwalacze i akcje, nie asystenta AI (S14).
- **n8n** — licencja Sustainable Use, „fair-code” (S15); AI workflows „add tools and memory”, MCP servers (S16).
- **Dify** — licencja to zmodyfikowany Apache 2.0 z dodatkowymi warunkami (S17); nie potwierdzam pamięci osobistej ani harmonogramów przypomnień.
- **Omalauncher** — launcher Androida z opcjonalnym Arch Linux ARM pod proot, bez roota; pobiera ~830 MB, uruchamia okna Linuksa jako osobne zadania Androida, ma agentów kodowania (S27, S28). Twierdzenie, że procesy Linuksa kończą się po zamknięciu aplikacji, **nie znalazłem w README ani w opisie Play** — NIEWERYFIKOWANE, wymaga testu.
- **Automa** — APK z Alpine i PRoot, `proot -0 -r rootfs`, sesje trzyma foreground service i partial wake lock; opencode/Claude Code/Codex lokalnie, bez Termuxa; wymaga Android 15+ (S29).

## 4. Pięć najbliższych konkurentów

### 4.1 Open WebUI — najbliższy funkcjonalnie

| Aspekt | Wartość |
| --- | --- |
| Co to jest | self-hostowany interfejs czatu z pamięcią, RAG, agentami, MCP i multi-user; obsługuje Ollama i API OpenAI-compatible (S1, S2) |
| Model | open source, własna licencja z zakazem usuwania brandingu (S18) |
| Konto/chmura | nie jest wymagane; można postawić lokalnie |
| Dojrzałość | 159 682 gwiazdki, wydanie v0.13.5 z 2026-11-25 (S19) |
| Pamięć | ✓ „AI remembers facts about you across conversations” |
| Automatyzacje | ✓ cykliczne prompty (S1) |
| API na zewnątrz | ✓ `POST /api/v1/chat/completions`, `GET /api/v1/models`, auth `Bearer` (S26) |
| Routing/koszty | ? — obsługuje wiele połączeń, ale brak potwierdzonej polityki wyboru darmowych modeli i rozliczania kosztu |
| Android host | ✓ przez `pip` na Pythonie 3.12; to ten sam mechanizm, którego HYDRA potrzebuje w PRoot |

Gdzie HYDRA przegrywa: dojrzałość, RAG, UI, instalacja, społeczność, MCP, multi-user, cadence wydań, a od teraz także własne API dla klientów zewnętrznych.
Gdzie HYDRA wygrywa: wymuszona polityka zero-cost z dowodem `verified_at`, parowanie urządzeń kodami, deterministyczne skills, klient Android native; „bramka dla innych klientów” przestaje być wyłączna, bo Open WebUI też ją ma.

### 4.2 Khoj — najbliższy w harmonogramach i researchu

| Aspekt | Wartość |
| --- | --- |
| Co to jest | „AI second brain”: czat po dokumentach, agenci, automacje, deep research; self-host lub cloud (S3, S4) |
| Model | AGPL-3.0 |
| Dojrzałość | 38 265 gwiazdek; ostatnie wydanie 2.0.0-beta.28 z 2026-03-26, ostatni push 2026-08-02 (S4, S20) |
| Pamięć | ? — raczej wyszukiwanie po notatkach/RAG niż pamięć epizodyczna z kategoriami |
| Automacje | ✓ harmonogram zapytań i wysyłka wyników |
| Luka | brak bramki OpenAI-compatible, brak polityki kosztów, brak multi-user dla domu (nierozstrzygnięte) |

Wniosek: Khoj jest bliżej „asystenta z harmonogramem” niż HYDRA, ale nie jest bramką modeli i nie ma kontraktu `/v1`. Jego tempo wydań (beta, ostatni push sierpień) jest słabsze niż Open WebUI.

### 4.3 Home Assistant — najbliższy w automatyzacji i głosie

| Aspekt | Wartość |
| --- | --- |
| Co to jest | lokalna automatyzacja domu z Assist (głos), intencjami i integracjami (S5) |
| Model | Apache-2.0; 92 604 gwiazdki; wydanie 2026.11.3 (S21) |
| Głos | ✓ lokalnie albo przez LLM; wake word i satelity |
| MCP | ✓ serwer MCP wystawia narzędzia aplikacjom AI (S6) |
| Pamięć | — brak potwierdzonej pamięci długoterminowej (S7) |
| Bramka | — brak `/v1` i routingu po darmowych modelach |

Wniosek: to nie konkurent produktowy, a potencjalny partner. HYDRA mogłaby być „mózgiem” HA przez MCP, a HA dostarczać integracje i głos.

### 4.4 LiteLLM — najbliższy w bramce

| Aspekt | Wartość |
| --- | --- |
| Co to jest | bramka do 100+ providerów, fallbacki, retry, cooldowny, budżety, cost tracking (S10, S11) |
| Model | MIT poza katalogiem `enterprise/` (S22); 64 023 gwiazdki; v1.111.0 (S23) |
| Routing | ✓ wielopoziomowe fallbacki i load balancing |
| Polityka kosztów | — śledzi koszt i budżety, ale nie weryfikuje, czy model jest darmowy i czy nie zmienił cennika |
| Asystent | — brak czatu, pamięci, harmonogramów |

Wniosek: LiteLLM robi 80% warstwy gateway lepiej niż HYDRA. Różnica HYDRA to dowód darmowości i decyzja „nie route’uj, jeśli cena niepewna”, a nie sam routing.

### 4.5 PocketPal AI — najbliższy „jeden APK”

| Aspekt | Wartość |
| --- | --- |
| Co to jest | asystent z modelem GGUF na telefonie, bez konta i chmury; opcjonalny lokalny serwer API w PocketPal Plus (S12) |
| Model | MIT; 9 843 gwiazdki; aktywny (push 2026-11-26) (S24) |
| Offline | ✓ w pełni |
| Luka | brak pamięci, harmonogramów, multi-user, routingu; model lokalny = brak dostępu do modeli klasy GPT-5/Gemini |

Wniosek: PocketPal udowadnia, że „asystent w telefonie bez chmury” jest wykonalny i akceptowalny dla użytkowników. HYDRA różni się tym, że zamiast lokalnego modelu oferuje dostęp do darmowych modeli chmurowych — z ceną w postaci zależności od internetu i limitów dostawców.

## 5. Czego HYDRA nie ma, a mają inni (luki do rozważenia)

| # | Luka | Kto to ma | Dlaczego to ważne |
| --- | --- | --- | --- |
| 1 | Tryb w pełni offline (lokalny model) | PocketPal, Open WebUI + Ollama, Jan | „Pocket” bez internetu przestaje działać; konkurent działa w samolocie |
| 2 | Integracje smart home, kalendarz, poczta | Home Assistant (tysiące integracji), n8n (400+) | Asystent bez dostępu do kalendarza i domu jest czatem, nie asystentem |
| 3 | MCP jako standard narzędzi | Open WebUI, LibreChat, n8n, Bifrost, Home Assistant | Ekosystem narzędzi rośnie poza HYDRA; brak MCP = każdą integrację trzeba pisać samemu |
| 4 | RAG po dokumentach i notatkach | Open WebUI, AnythingLLM, Khoj, Dify | HYDRA ma pamięć rozmów, ale nie bibliotekę dokumentów użytkownika |
| 5 | Pamięć z grafem i konsolidacją | Letta, mem0, Zep | HYDRA ma kategorie i `supersede`, ale bez grafu relacji i „snu” nad pamięcią |
| 6 | Głos zawsze dostępny (wake word) | Home Assistant, PocketPal, Gemini | Rozmowa wymaga otwarcia aplikacji; to kluczowa różnica w odbiorze „asystenta” |
| 7 | Observability i rozliczanie kosztów per klucz | LiteLLM, Portkey, Bifrost | HYDRA ma własny ledger, ale prostszy; przy wielu domownikach trudniej rozliczyć zużycie |
| 8 | Dojrzały UI/UX i mobilny klient | Open WebUI, LibreChat | HYDRA ma klienta Android, ale interfejs webowy jest skromniejszy |

## 6. Czym HYDRA realnie się wyróżnia (albo że się nie wyróżnia)

**Nie wyróżnia się:**

- „Zero kosztów” samo w sobie — PocketPal i Ollama są darmowe, bo model liczy się lokalnie; Open WebUI jest darmowe w self-hostingu.
- „Prywatność” — Open WebUI, Khoj, AnythingLLM i Home Assistant też działają lokalnie.
- „Asystent z pamięcią” — Open WebUI ma pamięć, Khoj pamięć po dokumentach, Letta jest od tego cała.
- „Bramka OpenAI-compatible” — LiteLLM, Portkey i Bifrost robią to lepiej i z większą liczbą providerów, a Open WebUI ma własne `/api/v1/chat/completions` i `/api/v1/models`.
- „Automacje i przypomnienia” — HA, n8n, Open WebUI, Khoj mają to dojrzalej.

**Wyróżnia się kombinacją, której nie ma nikt inny w jednym produkcie:**

1. **Polityka zero-cost jako reguła routingu, nie budżet.** HYDRA dopuszcza model tylko wtedy, gdy cena jest jawnie 0 i została potwierdzona żywym requestem (`FREE_VERIFIED`, `verified_at`). LiteLLM/Portkey pozwalają ustawić budżet, ale nie odpowiadają na pytanie „czy ten model nadal jest darmowy”. To jedyna funkcja, której nie znalazłem nigdzie indziej w tej formie (PRAWDOPOBNE — brak źródła, które by temu przeczyło).
2. **Jeden proces = asystent + bramka.** Dla domownika to czat, dla programisty `/v1`, dla administratora ledger. Konkurenci rozdzielają te role na dwa produkty (Open WebUI + LiteLLM) albo mają tylko jedną.
3. **Parowanie urządzeń kodami bez kont i haseł.** Open WebUI i HA mają użytkowników, ale nie mają przepływu „kod z dashboardu → urządzenie”, zaprojektowanego pod domowników bez konta e-mail.
4. **Deterministyczne skills bez tokenów.** Rozkład PKP liczy się kodem, nie modelem — taniej, szybciej i bez halucynacji. Konkurenci opierają narzędzia na wywołaniach LLM albo integracjach.
5. **Host na Androidzie jako docelowy scenariusz.** Omalauncher i Automa dowodzą, że Linux w APK pod proot jest wykonalny (Automa trzyma sesje foreground service i wakelockiem), ale żaden z nich nie ma warstwy serwerowej: bazy, pamięci, automacji i API. Open WebUI da się tam postawić, ale nie jest pod to projektowany. Różnica HYDRA to warstwa serwerowa, nie technologia uruchomienia.

**Uczciwa ocena:** przewaga jest wąska i łatwa do skopiowania. Open WebUI mogłoby dodać politykę darmowych modeli; LiteLLM mógłby dodać asystenta. Trwałość przewagi zależy od tego, czy HYDRA zdąży zbudować ekosystem (MCP, integracje) zanim konkurenci domkną lukę.

## 7. Ryzyka rynkowe

| # | Ryzyko | Wpływ | Komentarz |
| --- | --- | --- | --- |
| 1 | Kurczenie się darmowych limitów u dostawców | Krytyczny | Cała propozycja wartości opiera się na darmowych modelach; wystarczy jedna zmiana cennika, by routing przestał działać |
| 2 | Platforma: Gemini/Samsung wbudowane w telefon | Wysoki | Użytkownik nie musi instalować serwera, żeby mieć asystenta; HYDRA musi wygrać prywatnością i kosztem |
| 3 | Tempo Open WebUI i Khoj | Wysoki | Open WebUI wydaje co kilka dni, ma 159k gwiazdek i już: pamięć, automacje, API i multi-user; domknięcie luki „polityka darmowych modeli” jest kwestią czasu |
| 4 | Awaryjność Androida w tle | Wysoki | Android 14+ nadal ogranicza pracę w tle (Doze, optymalizacja baterii); producent może zabić proces. S24 Ultra ma 12 GB, więc ryzyko OOM jest mniejsze, ale „zawsze dostępny asystent” nadal zależy od foreground service i wyłączenia optymalizacji |
| 5 | Bezpieczeństwo | Wysoki | self-signed TLS, gateway w LAN, dane domowników w jednej bazie; S8 z Androidem 9 bez aktualizacji byłby tu słabszy niż S24 Ultra |
| 6 | Licencje i własność kodu | Średni | HYDRA korzysta z pomysłów n8n/Dify/Open WebUI; jeśli kod miałby być publikowany, trzeba sprawdzić zgodność licencji (n8n fair-code, Dify warunki, Open WebUI branding) |
| 7 | Utrzymanie | Średni | 30 tabel, wielu providerów, zmieniające się API; to projekt na lata, nie na weekend |
| 8 | Brak jasnego nabywcy | Średni | „Dla domu” to nie segment rynkowy; trzeba zdecydować, czy produkt jest dla siebie, czy do sprzedaży |

## 8. Rekomendacje pozycjonowania

1. **Pozycjonuj jako „rozliczalny darmowy mózg domu”, nie „lepszy ChatGPT”.** Komunikat: „wiesz, który model jest darmowy, dlaczego i do kiedy — i nie zapłacisz, nawet gdy cennik się zmieni”.
2. **Nie konkuruj na integracjach i głosie — integruj się.** MCP po stronie HYDRA (klient i serwer) jest tańszą drogą do kalendarza, domu i poczty niż pisanie własnych integracji. Home Assistant i Open WebUI to potencjalni partnerzy, nie wrogowie.
3. **Zrób z „offline” feature, nie porażkę.** Lokalny model przez Ollama w LAN (albo PocketPal jako fallback) domyka lukę „działa w samolocie” bez rezygnacji z darmowych modeli w chmurze.
4. **Sprzedawaj przypadek użycia, nie architekturę.** Trzy konkretne scenariusze: (a) codzienny briefing bez subskrypcji, (b) rozkład PKP i zadania domowe bez tokenów, (c) wspólna pamięć domu na własnym telefonie.
5. **Zbuduj dowód przed marketingiem.** POC na S24 Ultra z pomiarem kosztu 0, zużycia RAM i 8 h stabilności jest silniejszym argumentem niż lista funkcji; S8 zostaje jako test „czy działa na starym sprzęcie”; bez dowodu HYDRA przegra z Open WebUI na dojrzałości.
6. **Czego nie robić:** nie ścigaj się na liczbę integracji, nie obiecuj „działa zawsze” przed testem 24/7, nie pozycjonuj jako zamiennik ChatGPT do zadań wymagających najlepszych modeli.

**Opcja strategiczna:** HYDRA jako warstwa polityki i pamięci pod Open WebUI (frontend) lub Home Assistant (głos/integracje) — mniejszy nakład, większa szansa na realne użycie, ale mniejsza niezależność produktu.

## 9. Źródła

Wszystkie dostępy 2026-11-27.

| # | Źródło | Wykorzystane do |
| --- | --- | --- |
| S1 | https://docs.openwebui.com/features/ | pamięć, automations, MCP, multi-user |
| S2 | https://raw.githubusercontent.com/open-webui/open-webui/main/README.md | offline, OpenAI-compatible, `pip install`, Python 3.12 |
| S3 | https://docs.khoj.dev/features/automations | harmonogram automacji |
| S4 | https://api.github.com/repos/khoj-ai/khoj | opis, licencja, gwiazdki, push |
| S5 | https://www.home-assistant.io/voice_control/ | Assist lokalnie lub z LLM |
| S6 | https://www.home-assistant.io/integrations/mcp_server/ | MCP Server, narzędzia |
| S7 | https://www.home-assistant.io/integrations/conversation/ | brak pamięci w integracji Conversation |
| S8 | https://api.github.com/repos/LibreChat-AI/LibreChat | licencja, gwiazdki, opis (agents, MCP, multi-user) |
| S9 | https://docs.librechat.ai/ | features: MCP, Agents, Code Interpreter |
| S10 | https://docs.litellm.ai/docs/proxy/reliability | fallbacks, retries, cooldowns |
| S11 | https://docs.litellm.ai/docs/proxy/cost_tracking | budżety, cost tracking |
| S12 | https://raw.githubusercontent.com/a-ghorbani/pocketpal-ai/master/README.md | offline, brak konta, lokalny API server w Plus |
| S13 | https://play.google.com/store/apps/details?id=net.dinglisch.android.taskerm | cena 4,49 USD, 1 mln+ instalacji |
| S14 | https://tasker.joaoapps.com/ | wyzwalacze/akcje, brak asystenta AI w opisie |
| S15 | https://docs.n8n.io/sustainable-use-license/ | fair-code, warunki |
| S16 | https://docs.n8n.io/advanced-ai/ | agenci, tools, memory, MCP |
| S17 | https://raw.githubusercontent.com/langgenius/dify/main/LICENSE | zmodyfikowany Apache 2.0 |
| S18 | https://raw.githubusercontent.com/open-webui/open-webui/main/LICENSE | „Open WebUI License”, zakaz usuwania brandingu |
| S19 | https://api.github.com/repos/open-webui/open-webui/releases/latest | v0.13.5, 2026-11-25 |
| S20 | https://api.github.com/repos/khoj-ai/khoj/releases/latest | 2.0.0-beta.28, 2026-03-26 |
| S21 | https://api.github.com/repos/home-assistant/core/releases/latest | 2026.11.3 |
| S22 | https://raw.githubusercontent.com/BerriAI/litellm/main/LICENSE | MIT poza `enterprise/` |
| S23 | https://api.github.com/repos/BerriAI/litellm/releases/latest | v1.111.0 |
| S24 | https://api.github.com/repos/a-ghorbani/pocketpal-ai | MIT, gwiazdki, push |
| S25 | https://api.github.com/repos/letta-ai/letta, /mem0ai/mem0, /getzep/zep, /Portkey-AI/gateway, /maximhq/bifrost, /Mintplex-Labs/anything-llm, /langgenius/dify, /n8n-io/n8n, /termux/termux-app | licencje, gwiazdki, daty, opisy |
| S26 | https://docs.openwebui.com/features/authentication-access/api-keys | `/api/v1/chat/completions`, `/api/v1/models`, `Bearer` |
| S27 | https://api.github.com/repos/SimonSchubert/omalauncher | licencja, gwiazdki, opis, data utworzenia |
| S28 | https://raw.githubusercontent.com/SimonSchubert/omalauncher/main/README.md; https://play.google.com/store/apps/details?id=dev.omalauncher | Arch Linux ARM w proot, ~830 MB, okna jako zadania Androida |
| S29 | https://api.github.com/repos/Turtlecute33/Automa; https://raw.githubusercontent.com/Turtlecute33/Automa/main/README.md | GPL-3.0, Alpine + PRoot, foreground service + wake lock, Android 15+ |

## 10. Czego nie udało się ustalić

1. **Udział w rynku i liczba użytkowników** — brak wiarygodnego, darmowego źródła; gwiazdki GitHub nie są miarą użycia.
2. **Czy Open WebUI wystawia OpenAI-compatible API dla zewnętrznych klientów** — tak, ale pod własną ścieżką `/api/v1/...`; nie sprawdzałem, czy klienci oczekujący dokładnie `/v1` działają bez zmiany base URL.
3. **Czy Khoj i LibreChat mają multi-user dla gospodarstwa domowego** (role, izolacja danych) — nie sprawdzałem w kodzie.
4. **Ceny i warunki planów płatnych** (PocketPal Plus, Open WebUI, Khoj Cloud, Portkey) — świadomie nie zakładałem kont i nie płaciłem.
5. **Rewind/Limitless i inne komercyjne „pamięci życia”** — nie weryfikowałem ich modelu biznesowego ani możliwości self-host; to kategoria komercyjna, poza zakresem.
6. **Czy Omalauncher utrzymuje procesy Linuksa po zamknięciu aplikacji** — README i opis Play tego nie mówią; twierdzenie o kończeniu procesów wymaga testu na urządzeniu.
7. **Realna wydajność konkurentów na S24 Ultra i S8** — nie instalowałem ich na telefonie; Open WebUI „da się” przez pip, ale czy zmieści się w założonym budżecie RAM razem z bazą, trzeba zmierzyć.
8. **Czy Automa i Omalauncher nadają się na serwer 24/7** — Automa ma foreground service i wakelock, Omalauncher jest launcherem; żaden nie ma warstwy serwerowej, więc to dowód wykonalności, nie gotowy host.

## 11. Wniosek końcowy

HYDRA nie jest „nowym ChatGPT” ani „lepszym LiteLLM”. Jest **kombinacją**, której rynek jeszcze nie złożył w jeden produkt: asystent domowy z pamięcią, bramka z polityką zero-cost, parowanie bez kont i warstwa serwerowa na własnym Androidzie. Najbliższy konkurent — Open WebUI — wygrywa dojrzałością, ma pamięć, automacje, MCP, multi-user i własne API `/api/v1`, więc różnica zawęża się do polityki zero-cost z dowodem `verified_at`, parowania kodami i deterministycznych skills. Omalauncher i Automa pokazują dodatkowo, że uruchomienie Linuksa w APK nie jest przewagą technologiczną — przewagą może być tylko warstwa serwerowa nad nim. To pytanie o darmowość jest jednocześnie największą przewagą HYDRA i jej największym ryzykiem, bo zależy od decyzji dostawców, na których HYDRA nie ma wpływu.
