"""Turn a phone (.vcf) or Google Contacts (.csv) export into backend/data/contacts.json.

Usage: python import_contacts.py [file]   (default: newest .vcf/.csv export in Downloads)
Run it from the project folder. Nothing is uploaded.
"""
import csv
import json
import quopri
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path


def number(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 10 and digits.startswith("0"):
        digits = "94" + digits[1:]
    elif len(digits) == 9 and digits.startswith("7"):
        digits = "94" + digits
    return digits if 8 <= len(digits) <= 15 and not digits.startswith("0") else None


def from_vcf(text: str):
    # join folded lines and quoted-printable soft line breaks
    text = text.replace("\r\n", "\n")
    text = re.sub(r"\n[ \t]", "", text)
    text = re.sub(r"(ENCODING=QUOTED-PRINTABLE[^\n]*)((?:=\n[^\n]*)+)",
                  lambda m: m[1] + m[2].replace("=\n", ""), text, flags=re.I)
    name, phones = "", []
    for line in text.split("\n"):
        head, _, value = line.partition(":")
        key = head.split(";")[0].split(".")[-1].upper()
        if "QUOTED-PRINTABLE" in head.upper():
            value = quopri.decodestring(value).decode("utf-8", "replace")
        if key == "BEGIN":
            name, phones = "", []
        elif key == "FN":
            name = value
        elif key == "N" and not name:
            name = " ".join(p for p in value.split(";")[1::-1] if p)
        elif key == "TEL":
            phones.append(value)
        elif key == "END":
            yield name, phones


def from_csv(text: str):
    for row in csv.DictReader(text.splitlines()):
        name = row.get("Name") or " ".join(
            row.get(k) or "" for k in ("First Name", "Middle Name", "Last Name")).strip()
        name = name or row.get("Organization Name") or ""
        phones = [p for k, v in row.items() if k and k.startswith("Phone") and k.endswith("Value") and v
                  for p in v.split(":::")]
        yield name, phones


def convert(entries) -> tuple[dict, int]:
    book, skipped = {}, 0
    for name, phones in entries:
        name = " ".join(name.split())
        usable = [n for n in map(number, phones) if n]
        if not name or not usable:
            skipped += 1
            continue
        # prefer a Sri Lankan mobile (947...) when there are several numbers
        chosen = next((n for n in usable if n.startswith("947")), usable[0])
        key, copy = name, 2
        while key.lower() in {k.lower() for k in book} and book.get(key) != chosen:
            key, copy = f"{name} {copy}", copy + 1
        book[key] = chosen
    return book, skipped


def main():
    if len(sys.argv) > 1:
        source = Path(sys.argv[1])
    else:
        downloads = Path.home() / "Downloads"
        found = [p for p in downloads.glob("*") if p.suffix.lower() in (".vcf", ".csv")
                 and "contact" in p.name.lower()]
        if not found:
            raise SystemExit("No contacts export (.vcf or .csv with 'contact' in its name) in Downloads.")
        source = max(found, key=lambda p: p.stat().st_mtime)
    text = source.read_text(encoding="utf-8-sig", errors="replace")
    book, skipped = convert(from_vcf(text) if source.suffix.lower() == ".vcf" else from_csv(text))
    if not book:
        raise SystemExit(f"No contacts with numbers found in {source.name}. Nothing was changed.")
    folder = Path("backend") / "data"
    if not folder.is_dir():
        raise SystemExit("Run this from the project folder (the one containing 'backend').")
    target = folder / "contacts.json"
    if target.exists():
        shutil.copy(target, folder / f"contacts-{datetime.now():%Y%m%d-%H%M%S}.bak")
    target.write_text(json.dumps(book, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Read {source.name}: saved {len(book)} contacts, skipped {skipped} without a name or usable number.")


if __name__ == "__main__":
    main()
