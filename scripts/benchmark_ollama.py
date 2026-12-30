"""Measure each installed Ollama model on this laptop before choosing a default."""
import json
import httpx

URL = "http://127.0.0.1:11434"
PROMPT = "Explain what an API is in three sentences."

with httpx.Client(base_url=URL, timeout=600, trust_env=False) as client:
    models = [m["name"] for m in client.get("/api/tags").json()["models"]]
    if not models:
        raise SystemExit("No models installed. Try: ollama pull qwen2.5:1.5b")
    print(f"{'model':30}{'first word (s)':>16}{'total (s)':>11}{'tokens/s':>10}")
    for model in models:
        client.post("/api/generate", json={"model": model, "prompt": "hi", "stream": False,
                                           "options": {"num_predict": 1}})  # load it first
        first = None
        import time
        start = time.perf_counter()
        with client.stream("POST", "/api/generate", json={"model": model, "prompt": PROMPT,
                                                          "options": {"num_predict": 150}}) as response:
            for line in response.iter_lines():
                chunk = json.loads(line)
                if first is None and chunk.get("response"):
                    first = time.perf_counter() - start
                if chunk.get("done"):
                    speed = chunk["eval_count"] / (chunk["eval_duration"] / 1e9)
        print(f"{model:30}{first or 0:16.1f}{time.perf_counter() - start:11.1f}{speed:10.1f}")
