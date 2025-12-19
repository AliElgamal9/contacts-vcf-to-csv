# contacts-vcf-to-csv

VCF (vCard) to CSV converter that extracts contacts (**Name**, up to **2 phone numbers**, and **Email**) from `.vcf` files with reliable Arabic/English text handling.

This project is intentionally small and dependency-free (standard library only). It focuses on a practical export that works well in Excel/Google Sheets.

---

## Features

- Parses `.vcf` / vCard files and exports a CSV with columns:
  - `Name`
  - `Phone 1`
  - `Phone 2`
  - `Email`
- Handles common vCard formatting details:
  - **Line unfolding** (RFC folded lines: lines beginning with a space or tab continue the previous line)
  - **Quoted-printable decoding** for encoded values (often used for Arabic names)
- Outputs CSV with encoding **UTF-8 with BOM** (`utf-8-sig`) to improve compatibility with Microsoft Excel.
- Includes a simple CLI (command-line interface).
- Can be packaged as a standalone Windows `.exe` (optional).

---

## Requirements for Debugging

- Python **3.9+** recommended (works on most Python 3 versions).
- No external dependencies.

---

## Installation

Clone the repository:

```bash
git clone https://github.com/AliElgamal9/contacts-vcf-to-csv.git
cd contacts-vcf-to-csv
```

---

## Usage

### Using the Windows `.exe`
If you downloaded or built the standalone executable (`vcf_to_csv.exe`), you can run it without installing Python.

#### 1) Open Command Prompt in the EXE folder
- Go to the folder that contains `vcf_to_csv.exe`
- In the address bar, type `cmd` and press **Enter**
  - This opens Command Prompt already pointing to that folder

#### 2) Run the converter

**Basic usage**
```bat
vcf_to_csv.exe input.vcf output.csv
```

**Output file is optional (defaults to `contacts_result.csv`)**
```bat
vcf_to_csv.exe input.vcf
```

**No arguments (defaults to `contacts.vcf` → `contacts_result.csv`)**
```bat
vcf_to_csv.exe
```

### 3) Example
```bat
vcf_to_csv.exe contacts.vcf contacts_result.csv
```

After it finishes, you will find the CSV file in the same folder (unless you provided a different output path).

---

### Using Python

```bash
python vcf_to_csv.py input.vcf output.csv
```

If you omit the output name, it defaults to `contacts_result.csv`:

```bash
python vcf_to_csv.py input.vcf
```

If you run with no arguments, it defaults to:

- Input: `contacts.vcf`
- Output: `contacts_result.csv`

```bash
python vcf_to_csv.py
```

### Output format

The generated CSV contains:

- **Name**: from `FN`
- **Phone 1**, **Phone 2**: first two values from `TEL` entries (if present)
- **Email**: first `EMAIL` entry (if present)

---

## Example

```bash
python vcf_to_csv.py contacts.vcf contacts_result.csv
```

After running, you should have:

- `contacts_result.csv`

Open it with Excel or upload to Google Sheets.

---

## How it works (high level)

1. The script reads the `.vcf` file.
2. It splits it into individual `BEGIN:VCARD ... END:VCARD` blocks.
3. Each block is parsed to extract:
   - `FN` (full name)
   - `TEL` (phone numbers)
   - `EMAIL` (first email only)
4. For fields encoded using `ENCODING=QUOTED-PRINTABLE`, the script decodes them using the given `CHARSET` (defaulting to UTF‑8).
5. The decoded text is sanitized to keep Arabic + English + common punctuation (filters emojis and unsupported symbols).

---

## Limits / Known behavior (important)

This tool is designed for “good enough” exports, not full vCard compliance.

### Data extraction limits
- **Phones**: exports only the first **two** phone numbers found (`Phone 1`, `Phone 2`).
- **Email**: exports only the **first** email found.
- Does **not** export:
  - Address, organization, job title, notes, birthday, URLs, etc.

### Parsing / vCard limits
- Reads the entire file into memory (fine for typical contact files; extremely large files may require a streaming approach).
- Supports line unfolding for:
  - Leading whitespace continuations (RFC folding)
  - Some quoted-printable continuations
- Quoted-printable decoding is implemented with a lightweight approach aligned with the project’s original logic.
  - If your VCF contains complex quoted-printable formatting or is truncated (e.g., ends with an incomplete `=` sequence), you may see replacement characters in output.

### Text sanitization limits
- The sanitizer keeps:
  - Arabic and Basic Latin ranges
  - Digits and common punctuation
- It removes emojis and many other Unicode symbols by design.
  - If you need to preserve more characters (e.g., accented European letters), you can extend the whitelist.

---

## Building a Windows EXE (optional)

Using **PyInstaller**:

```bash
pip install pyinstaller
pyinstaller --onefile vcf_to_csv.py
```

Your executable will be created at:

- `dist/vcf_to_csv.exe`

Run it like:

```bash
dist\vcf_to_csv.exe contacts.vcf contacts_result.csv
```

> Tip: Build the `.exe` on Windows if you want a Windows executable.

---

## Troubleshooting

### Excel shows Arabic characters incorrectly
This project writes CSV as **UTF‑8 with BOM** (`utf-8-sig`), which typically fixes Arabic text display in Excel.
If you still see issues, try:
- Importing the CSV in Excel using **Data → From Text/CSV** and explicitly selecting `UTF-8`.

### Some names end with a missing/incorrect last character
This can happen when the input vCard has a truncated or malformed quoted-printable sequence (often ends with a trailing `=`).
Try re-exporting your contacts from the source app, or open an issue with a small sample `.vcf` (redact private data).

---

## Contributing

Contributions are welcome:
- Improvements to quoted-printable handling
- Better vCard compliance while keeping the tool lightweight
- More export columns (optional, behind flags)
- Tests with sample `.vcf` files (redacted)
