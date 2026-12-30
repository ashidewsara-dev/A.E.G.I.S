# A.E.G.I.S. Android app: setup

## 1. Create the project (Android Studio)
1. New Project → **Empty Activity** (the one that uses Compose).
2. Name: `Aegis`. Package name: `com.example.aegis` (must match exactly).
3. Wait until the bottom status bar stops loading.

## 2. Add the code
In the project tree choose the **Android** view.
1. `app > kotlin+java > com.example.aegis`: open `MainActivity.kt`, delete everything, paste this folder's `MainActivity.kt`.
2. Right-click `com.example.aegis` → New → Kotlin Class/File → File → `Api`. Paste `Api.kt`.
3. Right-click `res` → New → Directory → `xml` (skip if it exists). Copy `network_security_config.xml` into it.
4. `app > manifests > AndroidManifest.xml`: add the lines from `AndroidManifest-changes.xml`.

## 3. Run on the phone
1. Phone: Settings → About phone → tap Build number 7 times. Then Developer options → USB debugging on.
2. Connect with a data cable and accept the prompt on the phone.
3. Pick the phone at the top of Android Studio and press Run.
4. Allow the local network permission when the app asks.

## 4. Connect to the laptop
1. Turn on the phone's hotspot and connect the laptop to it (or use the same Wi-Fi).
2. On the laptop, run once in PowerShell **as Administrator**:
   `New-NetFirewallRule -DisplayName "AEGIS phone" -Direction Inbound -Protocol TCP -LocalPort 8767 -RemoteAddress LocalSubnet -Action Allow`
3. A.E.G.I.S. → Settings → Phone → **Pair a phone**.
4. Type the address and code into the app.

## If it cannot connect
- In the phone's browser open `http://LAPTOP-ADDRESS:8767/m/ping`. It should show `{"app":"aegis"}`.
  Press "Pair a phone" first, because the phone port opens only then.
- If it does not load: check the firewall rule, and in Windows Firewall remove any **Block** entry for Python.
- College and office Wi-Fi often stop devices seeing each other. Use the hotspot.
