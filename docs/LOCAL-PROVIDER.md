# Local model (your own hardware)

HYDRA can use a model running on your own machine alongside the free cloud
providers. Any OpenAI-compatible server works: **Ollama**, **LM Studio** and
**llama.cpp** are the tested ones.

A local model has status `LOCAL`. It is not checked against the zero-cost rule
because there is no invoice: the cost is electricity. It needs no account and no
payment method.

The cloud registry (`registry/providers.yaml`) stays untouched. A local model is
described only in `registry/local.yaml`.

## 1. Start the model server

All three servers must listen on the network, not only on `localhost`.

### Ollama

```bash
OLLAMA_HOST=0.0.0.0:11434 ollama serve
ollama pull qwen2.5:7b
```

Windows (PowerShell): `$env:OLLAMA_HOST = "0.0.0.0:11434"`, then `ollama serve`.
Check it from another device:

```bash
curl http://192.168.1.50:11434/v1/models
```

### LM Studio

Enable **Local Server**, pick a model, set port `1234` and turn on
**Serve on Local Network**. The endpoint is `http://192.168.1.50:1234/v1`.

### llama.cpp

```bash
llama-server -m model.gguf --host 0.0.0.0 --port 8080
```

The endpoint is `http://192.168.1.50:8080/v1`.

## 2. Point `registry/local.yaml` at it

```yaml
enabled: true
provider:
  id: local
  name: Local (own hardware)
  base_url: http://192.168.1.50:11434/v1   # always with /v1
  model: qwen2.5:7b                        # exactly as `ollama list` shows it
  model_name: Qwen 2.5 7B (local)
  context: 32768
  capabilities: [auto, fast]
  tools: false
  vision: false
  stream: true
```

- `base_url` must start with `http://` or `https://` and include `/v1`.
- `model` is the server-side name, not the display name.
- If the server needs a key, set `api_key_env: YOUR_VARIABLE`; keep the value in
  the environment, never in the file.
- `enabled: false` (the default) changes nothing: HYDRA runs as before.

The file path can be overridden with `HYDRA_LOCAL_REGISTRY`. In the container it
defaults to `/app/registry/local.yaml`, in a development checkout to
`registry/local.yaml`.

## 3. Check it

Reload the registry (admin panel, Settings, or):

```bash
curl -X POST -b cookies.txt https://<host>/admin/api/registry/reload
```

The provider appears as **local** and its model becomes routable. Try a chat, or:

```bash
curl -H "Authorization: Bearer $HYDRA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"hydra-auto","messages":[{"role":"user","content":"Ping"}]}' \
  https://<host>/v1/chat/completions
```

In the registry you see `status: LOCAL`, and cost is reported as
`local_own_hardware`. Local traffic is not counted in cloud statistics (the
`local` section of `/v1/usage`).

## 4. When the machine is off or the model fails to load

HYDRA treats the local provider like any other candidate. A connection error, a
timeout or HTTP 5xx marks that candidate as failed and moves to the next one. If
`providers.yaml` has free cloud providers, the conversation keeps working. If the
local model is the only candidate, the API returns an error (e.g. 503) instead
of pretending to answer.

After a few failures the provider may enter a short cooldown and come back on its
own. If you use the model only occasionally, keep `enabled: false` and turn it on
when the machine is available.

When the machine is off, the first attempt can wait up to
`HYDRA_REQUEST_TIMEOUT` (default 120 s) before HYDRA tries the next candidate. On
a phone or a slow link, set a shorter timeout, for example 15 s, and expect the
model to load more slowly.
