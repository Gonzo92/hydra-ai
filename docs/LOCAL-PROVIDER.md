# Lokalny provider (własny sprzęt)

HYDRA może korzystać z modelu uruchomionego na Twoim komputerze, obok
darmowych providerów chmurowych. Obsługiwane są serwery zgodne z OpenAI API:
**Ollama**, **LM Studio** i **llama.cpp**. Taki provider ma status `LOCAL`,
nie przechodzi testu „czy naprawdę darmowe” (koszt to prąd) i nie wymaga
konta ani metody płatności.

Rejestr chmurowy `registry/providers.yaml` pozostaje nietknięty. Lokalny
model opisujesz wyłącznie w `registry/local.yaml`.

## 1. Uruchom serwer modelu

Wszystkie trzy serwery muszą słuchać w sieci LAN, nie tylko na `localhost`.

### Ollama

```bash
OLLAMA_HOST=0.0.0.0:11434 ollama serve
ollama pull qwen2.5:7b
```

Windows (PowerShell): `$env:OLLAMA_HOST = "0.0.0.0:11434"`, potem `ollama serve`.
Sprawdzenie z telefonu lub innego komputera:

```bash
curl http://192.168.1.50:11434/v1/models
```

### LM Studio

W LM Studio włącz **Local Server**, wybierz model, ustaw port `1234` i włącz
**Serve on Local Network**. Endpoint to `http://192.168.1.50:1234/v1`.

### llama.cpp

```bash
llama-server -m model.gguf --host 0.0.0.0 --port 8080
```

Endpoint to `http://192.168.1.50:8080/v1`.

## 2. Wpisz adres w `registry/local.yaml`

```yaml
enabled: true
provider:
  id: local
  name: Lokalny (własny sprzęt)
  base_url: http://192.168.1.50:11434/v1   # zawsze z /v1
  model: qwen2.5:7b                        # dokładnie jak w `ollama list`
  model_name: Qwen 2.5 7B (lokalny)
  context: 32768
  capabilities: [auto, fast]
  tools: false
  vision: false
  stream: true
```

- `base_url` musi zaczynać się od `http://` lub `https://` i zawierać `/v1`.
- `model` to nazwa modelu po stronie serwera, nie nazwa wyświetlana.
- Jeśli serwer wymaga klucza, ustaw `api_key_env: NAZWA_ZMIENNEJ`; wartość
  klucza trzymaj w środowisku, nie w pliku.
- `enabled: false` (domyślnie) oznacza zero zmian: HYDRA działa jak dotąd.

Ścieżkę pliku można nadpisać zmienną `HYDRA_LOCAL_REGISTRY`. Domyślnie
w kontenerze to `/app/registry/local.yaml`, a w checkoucie deweloperskim
`registry/local.yaml`.

## 3. Sprawdź

Po zapisaniu pliku przeładuj rejestr (panel → Settings albo):

```bash
curl -X POST -b cookies.txt https://<host>/admin/api/registry/reload
```

Provider powinien pojawić się na liście z etykietą **local**, a jego model
jako routowalny. Test rozmowy:

```bash
curl -H "Authorization: Bearer $HYDRA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"hydra-auto","messages":[{"role":"user","content":"Ping"}]}' \
  https://<host>/v1/chat/completions
```

W `registry` widać `status: LOCAL`, a koszt jest raportowany jako
`local_own_hardware`. Ruch lokalny nie jest wliczany do statystyk chmurowych
(sekcja `local` w `/v1/usage`).

## 4. Gdy komputer jest wyłączony lub model się nie ładuje

HYDRA próbuje lokalnego providera jak każdego innego kandydata. Błąd
połączenia, timeout albo HTTP 5xx oznacza tego kandydata jako nieudanego
i przechodzi do kolejnego — jeśli w `providers.yaml` są darmowe providery
chmurowe, rozmowa działa dalej. Gdy lokalny jest jedynym kandydatem, API
zwróci błąd (np. 503), zamiast udawać odpowiedź.

Po kilku błędach provider może trafić na krótki cooldown; wróci automatycznie.
Jeśli model ma być używany tylko okazjonalnie, wygodniej ustawić
`enabled: false` i włączać go, gdy komputer jest dostępny.

Gdy komputer jest wyłączony, pierwsza próba może czekać do
`HYDRA_REQUEST_TIMEOUT` (domyślnie 120 s), zanim HYDRA przejdzie do
następnego kandydata. Na telefonie lub słabym łączu warto ustawić krótszy
timeout, np. 15 s, i liczyć się z wolniejszym ładowaniem modelu.
