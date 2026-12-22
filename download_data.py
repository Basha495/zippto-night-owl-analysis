"""Download and extract the official Zippto Night Owl dataset into ./data."""
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ARCHIVE = DATA / "zippto_night_owl_v1.1.zip"
URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"

DATA.mkdir(parents=True, exist_ok=True)
if not (DATA / "orders.csv").exists():
    print(f"Downloading dataset to {ARCHIVE}")
    urlretrieve(URL, ARCHIVE)
    with ZipFile(ARCHIVE) as zf:
        zf.extractall(DATA)
    ARCHIVE.unlink()
print(f"Dataset ready in {DATA}")
