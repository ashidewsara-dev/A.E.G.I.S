"""Show a pairing code for the Android app.  Use --forget to unpair all phones."""
import sys
from pathlib import Path

import httpx

backend = Path(__file__).resolve().parents[1] / "backend"
token = (backend / "data" / "api_token").read_text(encoding="utf-8").strip()
with httpx.Client(base_url="http://127.0.0.1:8765", headers={"X-Aegis-Token": token}, trust_env=False) as client:
    try:
        if "--forget" in sys.argv:
            client.delete("/api/mobile/devices").raise_for_status()
            print("All phones are unpaired.")
        else:
            reply = client.post("/api/mobile/code")
            reply.raise_for_status()
            data = reply.json()
            print(f"Pairing code: {data['code']}   (valid {data['seconds'] // 60} minutes)")
            print("Laptop address to type on the phone (usually the Wi-Fi one):")
            for address in data["addresses"]:
                print("   ", address)
    except httpx.HTTPError:
        raise SystemExit("A.E.G.I.S. is not running or is an old version. Start it and try again.")
