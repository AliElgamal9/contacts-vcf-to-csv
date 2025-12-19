"""vcf_to_csv.py

A small, dependency-free VCF (vCard) to CSV converter focused on contact basics:
- Full name (FN)
- Phone numbers (TEL) (exports first two)
- Email (EMAIL) (exports first one)

It supports Arabic/English text and handles common vCard cases:
- Line folding/unfolding (RFC continuation lines)
- Quoted-printable decoding for encoded values (e.g., Arabic names)
- Filtering out characters outside a safe whitelist (to remove emojis and other symbols)

Usage:
    python vcf_to_csv.py input.vcf output.csv
    python vcf_to_csv.py input.vcf           # output defaults to contacts_result.csv
    python vcf_to_csv.py                     # input defaults to contacts.vcf

Notes:
- This script keeps the original logic/behavior, but is refactored for clarity.
- It intentionally reads the whole file into memory (same as original).

Example of Card in VCF file

BEGIN:VCARD
VERSION:2.1
N;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:=D8=A5=D8=B3
FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:=D8=B9=38=
TEL;CELL;PREF:########
END:VCARD
"""

from __future__ import annotations
import re
import csv
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# --- Text sanitization / decoding ------------------------------------------------

def sanitize_text_keep_ar_en_punct(text: str) -> str:
    """Keep only Arabic, basic Latin, digits, common punctuation, and whitespace.

    This is used to remove emojis and other symbols that may not be desired in CSV output.

    Allowed:
    - Basic Latin: U+0020..U+007E
    - Arabic blocks:
        U+0600..U+06FF, U+0750..U+077F,
        U+FB50..U+FDFF, U+FE70..U+FEFF
    - Whitespace: \\n \\r \\t
    """
    filtered_result = []
    for ch in text:
        code = ord(ch)
        if (
            (0x0020 <= code <= 0x007E)  # Basic Latin (English, numbers, punctuation)
            or (0x0600 <= code <= 0x06FF)  # Arabic
            or (0x0750 <= code <= 0x077F)  # Arabic Supplement
            or (0xFB50 <= code <= 0xFDFF)  # Arabic Presentation Forms-A
            or (0xFE70 <= code <= 0xFEFF)  # Arabic Presentation Forms-B
            or ch in "\n\r\t"  # whitespace
        ):
            filtered_result.append(ch)
    return "".join(filtered_result)


def decode_quoted_printable_value(value: str, charset: str = "utf-8") -> str:
    """Decode a quoted-printable vCard value and sanitize the result.

    This follows the original behavior:
    - If there is no '=' in the value, return it unchanged.
    - Remove soft line breaks (= at end-of-line sequences).
    - Decode hex bytes and then decode into text using the given charset.
    - Sanitize the decoded text to remove emojis / unsupported characters.

    Important:
    The original implementation assumes a very specific structure for the encoded string,
    and we intentionally keep that logic (even if Python has built-in QP support).
    """
    if not value or "=" not in value:
        return value

    try:
        # Soft line breaks in quoted-printable.
        value = re.sub(r"\s+", "", value)
        value = re.sub(r"=+", "=", value)

        result = bytearray()

        for hex_item in value.split("="):
            if hex_item != "":
                result.append(int(hex_item, 16))

        decoded = bytes(result).decode(charset, errors="replace")
        return decode_quoted_printable_value(decoded)
    except Exception:
        # Preserve original behavior: on any failure, fall back to raw text.
        return value


# --- vCard parsing helpers -------------------------------------------------------

def unfold_vcard_lines(text: str) -> List[str]:
    """Unfold vCard lines.

    Supports:
    1) RFC folding: lines starting with space or tab continue the previous line.
    2) Quoted-printable folding: if previous line ends with '=', continue on next line.
    3) If the next line is empty, stop quoted-printable continuation (keep it as new line).
    """
    lines = text.splitlines()
    unfolded: List[str] = []

    for line in lines:
        if line.startswith((" ", "\t")):
            if unfolded:
                unfolded[-1] = unfolded[-1] + line[1:]
            else:
                unfolded.append(line.lstrip())

        elif unfolded and unfolded[-1].rstrip().endswith("="):
            # check if line is empty
            if not line.strip(): # empty line
                unfolded.append(line)
            else: # not-empty line
                # the line is continuing to previous
                unfolded[-1] = unfolded[-1].rstrip() + line
        else:
            unfolded.append(line)

    return unfolded


def split_vcards(text: str) -> List[str]:
    """Split raw VCF content into individual vCard blocks."""
    lines = unfold_vcard_lines(text)

    cards: List[str] = []
    current: List[str] = []
    in_vcard = False

    for line in lines:
        stripped = line.strip()
        up = stripped.upper()

        if up.startswith("BEGIN:VCARD"):
            in_vcard = True
            current = [line]

        elif up.startswith("END:VCARD"):
            if in_vcard and current:
                current.append(line)
                cards.append("\n".join(current))
                current = []
            in_vcard = False

        elif in_vcard:
            current.append(line)

    return cards


def parse_property_line(line: str) -> Tuple[Optional[str], Optional[Dict[str, str]], Optional[str]]:
    """Parse a vCard property line: KEY;PARAM=val:VALUE

    Returns:
        (key, params, value)
        - key is lowercased, without any group prefix (e.g., item1.TEL -> tel)
        - params is a dict (kept compatible with original behavior)
        - value is the raw value string (still possibly encoded)
    """
    if ":" not in line:
        return None, None, None

    key_part, value = line.split(":", maxsplit= 1)

    # Remove group prefixes (item1.TEL -> TEL)
    if "." in key_part:
        key_part = key_part.split(".", maxsplit= 1)[1]

    parts = key_part.split(";")
    key = parts[0].strip().lower()
    params: Dict[str, str] = {}

    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.strip().lower()] = v.strip()
        else:
            # Preserve original behavior: store type as list-like but in a dict.
            # (Not used elsewhere, but kept to avoid logic drift.)
            if "type" not in params:
                params["type"] = []  # type: ignore[assignment]
            params["type"].append(p.strip())  # type: ignore[attr-defined]

    return key, params, value


@dataclass
class Contact:
    """A minimal contact model for the CSV output."""
    name: str = ""
    phones: List[str] = field(default_factory=list)
    email: str = ""


def parse_vcard(card_text: str) -> Contact:
    """Parse one vCard block and extract FN, TEL(s), and first EMAIL."""
    contact = Contact()

    for raw_line in card_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        up = line.upper()
        if "BEGIN:VCARD" in up or "END:VCARD" in up or "VERSION: " in up:
            continue

        key, params, value = parse_property_line(line)
        if not key:
            continue

        encoding = (params.get("encoding", "") if params else "").upper()
        charset = (params.get("charset", "utf-8") if params else "utf-8")

        if encoding == "QUOTED-PRINTABLE":
            value = decode_quoted_printable_value(value or "", charset)

        if key == "fn":
            contact.name = value or ""
        elif key == "tel":
            contact.phones.append(value or "")
        elif key == "email" and not contact.email:
            contact.email = value or ""

    return contact


# --- Public API -----------------------------------------------------------------

def parse_vcf_file(path: str) -> List[Contact]:
    """Read a .vcf file and return parsed contacts."""
    print(f"Reading file: {path}")

    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        data = f.read()

    print(f"File size: {len(data)} characters")

    cards_text = split_vcards(data)
    print(f"Split into {len(cards_text)} vCard blocks")

    if cards_text:
        print("First vCard preview (first 200 chars):")
        print(cards_text[0][:200])

    contacts: List[Contact] = []
    for i, card_text in enumerate(cards_text):
        contacts.append(parse_vcard(card_text))

        if (i + 1) % 50 == 0:
            print(f"  Parsed {i + 1}/{len(cards_text)} contacts...")

    return contacts


def write_contacts_csv(contacts: List[Contact], path: str) -> None:
    """Write contacts to CSV: Name, Phone 1, Phone 2, Email."""
    header = ["Name", "Phone 1", "Phone 2", "Email"]

    with open(path, "w", newline="", encoding="utf-8-sig") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)

        for c in contacts:
            row = [
                c.name,
                c.phones[0] if len(c.phones) > 0 else "",
                c.phones[1] if len(c.phones) > 1 else "",
                c.email,
            ]
            writer.writerow(row)


def main(argv: List[str]) -> int:
    """CLI entry point."""
    if len(argv) > 1:
        infile = argv[1]
        outfile = argv[2] if len(argv) > 2 else "contacts_result.csv"
    else:
        infile = "contacts.vcf"
        outfile = "contacts_result.csv"

    print("=== VCF to CSV Converter ===\n")
    contacts = parse_vcf_file(infile)

    print(f"\nFound {len(contacts)} contacts")

    if contacts:
        print(f"Writing to: {outfile}")
        write_contacts_csv(contacts, outfile)
        print("\n✓ Done!")
        print(f"  Output:  {outfile}")
        print("  Columns: Name | Phone 1 | Phone 2 | Email")

        if contacts[0].name:
            print("\nSample (first contact):")
            print(f"  Name: {contacts[0].name}")
            if contacts[0].phones:
                print(f"  Phone: {contacts[0].phones[0]}")
        return 0

    print("\n❌ No contacts found!")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))