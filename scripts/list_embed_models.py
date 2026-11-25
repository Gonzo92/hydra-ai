from fastembed import TextEmbedding

ms = TextEmbedding.list_supported_models()
print("supported:", len(ms))
for m in ms:
    name = m.get("model", "")
    if any(k in name.lower() for k in ("multi", "e5", "bge-m3", "paraphrase")):
        print(f"- {name} | dim={m.get('dim')} | size_gb={m.get('size_in_GB')}")
