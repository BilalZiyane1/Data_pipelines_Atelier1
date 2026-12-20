"""Étape 7 : lire. Un lecteur par format ; tous rendent la même table « longue »."""
import json
import re
import unicodedata
from datetime import date
from fnmatch import fnmatch

import pandas as pd
import pdfplumber

COLUMNS = ["series_id", "period", "value", "unit"]
MONTHS = {"janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
          "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12}
SIX_NUMBERS = re.compile(r"^(?P<label>.*?)\s*(?P<nums>(?:-?\d+,\d\s+){5}-?\d+,\d)$")


def ascii_fold(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()

def french_month(text):
    """'Février 2026 فبراير' -> date(2026, 2, 1)"""
    m = re.search(r"([A-Za-zÀ-ÿ]+)\s+(\d{4})", str(text))
    month = MONTHS.get(ascii_fold(m.group(1)).lower()) if m else None
    return date(int(m.group(2)), month, 1) if month else None

def to_frame(rows):
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["period"] = pd.to_datetime(df["period"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df

def read_json(path, spec):
    rule = next((r for r in spec["files"] if fnmatch(path.name, r["match"])), None)
    records = json.loads(path.read_bytes())
    if rule["records"]:
        records = records[int(rule["records"])]
    rows = []
    for rec in records or []:
        if rec.get(rule["value"]) is None:          # année sans valeur
            continue
        period = str(rec[rule["period"]])
        rows.append({"series_id": rule["series"].format(**rec),
                     "period": date(int(period), 1, 1) if len(period) == 4 else date.fromisoformat(period[:10]),
                     "value": rec[rule["value"]], "unit": rule["unit"].format(**rec)})
    return to_frame(rows)

def read_excel(path, spec):
    sheet = pd.read_excel(path, sheet_name=spec["sheet"], header=None, dtype=object)
    starts = [i for i, cell in enumerate(sheet[0]) if str(cell).upper().startswith(spec["header_contains"])]
    if not starts:
        raise ValueError("ligne d'en-tête introuvable")
    header = sheet.iloc[starts[0]]
    months = {col: french_month(header[col]) for col in sheet.columns if french_month(header[col])}
    rows = []
    for _, line in sheet.iloc[starts[0] + 1:].iterrows():
        label = str(line[0]).strip()
        code = re.match(r"^(\d+)\.", label)
        code = code.group(1) if code else ("TOTAL" if label.lower() == "total" else None)
        if code is None:
            continue                                # ligne vide ou note de bas de tableau
        for col, month in months.items():
            if isinstance(line[col], (int, float)):
                rows.append({"series_id": spec["series_prefix"] + code, "period": month,
                             "value": line[col], "unit": spec["unit"]})
    return to_frame(rows)

def table_rows(text, title):
    """Lignes « libellé + six nombres » sous un titre, jusqu'à la ligne « Source »."""
    inside, pending = False, ""
    for line in text.splitlines():
        line = line.strip()
        if title in line:
            inside = True
        elif inside and line.startswith("Source"):
            inside = False
        elif inside:
            m = SIX_NUMBERS.match(line)
            if not m:
                pending = line                      # libellé coupé sur deux lignes
                continue
            yield (m.group("label") or pending), [float(n.replace(",", ".")) for n in m.group("nums").split()]
            
def read_pdf(path, spec):
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    month = french_month(re.search(spec["period_pattern"], text, re.IGNORECASE).group(1))
    rows = []
    for table in spec["tables"]:
        for label, numbers in table_rows(text, table["start"]):
            code = re.match(r"^(\d{2}) -", label)
            key = code.group(1) if code else re.sub(r"[^A-Z0-9]+", "_", ascii_fold(label).upper()).strip("_")
            for offset, value in zip(table["month_offsets"], numbers):
                m = month.year * 12 + month.month - 1 + offset
                rows.append({"series_id": table["prefix"] + key, "period": date(m // 12, m % 12 + 1, 1),
                             "value": value, "unit": spec["unit"]})
    return to_frame(rows)

READERS = {"json": read_json, "excel": read_excel, "pdf": read_pdf}


def read_file(card, path):
    return READERS[card["read"]["format"]](path, card["read"])


def should_read(card, path):
    return fnmatch(path.name, card["read"].get("only_files", "*"))