BANNER = \
"""
# ----------------------------------------------------------------------
# PTS | Paulo Trigo Silva
# mLDm | TeP_02
# data cleaning | v06
# ----------------------------------------------------------------------
"""

# --------------------------------------------------------------------------------
# imports

import argparse
import csv
import unicodedata
from collections import Counter
from pathlib import Path


# --------------------------------------------------------------------------------
# configuration

PROJECT_DIR = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_DIR / "01_input"
OUTPUT_DIR = PROJECT_DIR / "03_output"
INPUT_FILE = INPUT_DIR / "_mLDm_00_ecommerce_sample.csv"
TEXT_FIELDS = ("product_gui", "company")


# --------------------------------------------------------------------------------
# text normalization tools

def remove_accents(value):
  """remove combining accents without converting the text to ASCII"""

  value = unicodedata.normalize("NFD", value)
  value = "".join(char for char in value if not unicodedata.combining(char))
  return unicodedata.normalize("NFC", value)


def normalize_whitespace(value):
  """remove outer whitespace and reduce internal whitespace to single spaces"""

  return " ".join(value.split())


def normalize_text(value):
  """build a normalized text label for analytical comparisons"""

  value = normalize_whitespace(value)
  value = remove_accents(value)
  value = value.lower()

  # optional transformations used in the former Orange basket format
  # value = value.replace(" ", "")
  # value = value.replace("=", "+")
  # value = value.replace('"', "$")

  return value


# --------------------------------------------------------------------------------
# clean an event

def clean_event(event):
  """apply the cleaning policy to a single event"""

  cleaned_event = event.copy()

  # remove outer whitespace while preserving the original commercial labels
  for field in TEXT_FIELDS:
    cleaned_event[field] = event[field].strip()

  # example of additional normalization for a specific analytical question
  # cleaned_event["company"] = normalize_text(cleaned_event["company"])

  # do not normalize the entire product_gui value indiscriminately
  # it may contain a product code, a description, an event type or a URL
  # normalize extracted text labels when building the analytical dataset

  return cleaned_event


# --------------------------------------------------------------------------------
# clean the dataset

def clean_dataset(input_file, output_file):
  """read, clean and write the events without filtering them"""

  if input_file.resolve() == output_file.resolve():
    raise ValueError("PTS | input and output files must be different")

  output_file.parent.mkdir(parents=True, exist_ok=True)

  num_events = 0
  num_changed_events = 0
  changed = Counter()
  missing_before = Counter()
  missing_after = Counter()

  with input_file.open(encoding="utf-8-sig", newline="") as source:
    reader = csv.DictReader(source)
    fields = reader.fieldnames or []

    if not set(TEXT_FIELDS).issubset(fields) or len(fields) != len(set(fields)):
      raise ValueError("PTS | unexpected input schema")

    with output_file.open("w", encoding="utf-8", newline="") as destination:
      writer = csv.DictWriter(destination, fieldnames=fields, quoting=csv.QUOTE_ALL)
      writer.writeheader()

      for event in reader:
        if None in event or None in event.values():
          raise ValueError(f"PTS | invalid CSV record at line {reader.line_num}")

        cleaned_event = clean_event(event)
        writer.writerow(cleaned_event)

        # compare the original and cleaned events
        num_events += 1
        if cleaned_event != event:
          num_changed_events += 1

        for field in fields:
          if cleaned_event[field] != event[field]:
            changed[field] += 1
          if not event[field].strip():
            missing_before[field] += 1
          if not cleaned_event[field].strip():
            missing_after[field] += 1

  print(f"PTS | input events: {num_events}")
  print(f"PTS | output events: {num_events}")
  print(f"PTS | changed events: {num_changed_events}")

  for field in fields:
    if changed[field]:
      print(f"PTS | {field} values cleaned: {changed[field]}")
    if missing_before[field] or missing_after[field]:
      print(f"PTS | {field} missing or blank: {missing_before[field]} -> {missing_after[field]}")

  print(f"PTS | cleaned dataset: {output_file}")


# --------------------------------------------------------------------------------
# main

if __name__ == "__main__":
  parser = argparse.ArgumentParser(description="clean the TeP_02 dataset")
  parser.add_argument("input_file", nargs="?", type=Path, default=INPUT_FILE)
  parser.add_argument("output_file", nargs="?", type=Path)
  args = parser.parse_args()

  input_file = args.input_file
  output_file = args.output_file or OUTPUT_DIR / f"{input_file.stem}_clean.csv"

  clean_dataset(input_file, output_file)
