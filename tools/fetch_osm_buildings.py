"""
Lädt Gebäudegrundrisse für die Haus-Twin-Demo aus OpenStreetMap (Overpass API) und speichert sie
kompakt in generated_demodata/erlangen_buildings.json. Einmal ausführen; die Demo braucht danach kein Internet
(außer für die Hintergrundkarte).

    python tools/fetch_osm_buildings.py                     # Standardausschnitt Erlangen Innenstadt
    python tools/fetch_osm_buildings.py --bbox 49.592 10.997 49.602 11.017

Daten © OpenStreetMap-Mitwirkende, Lizenz ODbL (https://www.openstreetmap.org/copyright).
Die Quelle muss in der Oberfläche genannt werden (macht dashboard/components/house_view.py).
"""
import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "generated_demodata" / "erlangen_buildings.json"
URLS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
DEFAULT_BBOX = (49.592, 10.997, 49.602, 11.017)   # Süd, West, Nord, Ost: Erlangen Innenstadt
KEEP_TAGS = ("building", "building:levels", "addr:street", "addr:housenumber", "height", "roof:shape")


def fetch(bbox: tuple[float, float, float, float]) -> list[dict]:
    query = f'[out:json][timeout:90];way["building"]({",".join(map(str, bbox))});out geom tags;'
    elements, last_error = None, None
    for attempt in range(6):                       # Overpass ist oft kurz überlastet (502/504/429)
        url = URLS[attempt % len(URLS)]
        request = urllib.request.Request(url, data=urllib.parse.urlencode({"data": query}).encode(),
                                         headers={"User-Agent": "digital-twin-demo"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                elements = json.load(response)["elements"]
            break
        except (OSError, ValueError) as error:   # ValueError: Server liefert HTML statt JSON
            last_error = error
            print(f"Versuch {attempt + 1} ({url}) fehlgeschlagen: {error}")
            time.sleep(5 * (attempt + 1))
    if elements is None:
        raise SystemExit(f"Overpass nicht erreichbar: {last_error}")
    buildings = []
    for element in elements:
        ring = [[round(p["lon"], 7), round(p["lat"], 7)] for p in element.get("geometry", [])]
        if len(ring) < 4:
            continue
        buildings.append({"osm_id": element["id"], "polygon": ring,
                          **{k: v for k, v in element.get("tags", {}).items() if k in KEEP_TAGS}})
    return buildings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX, metavar=("S", "W", "N", "E"))
    args = parser.parse_args()
    buildings = fetch(tuple(args.bbox))
    OUT.write_text(json.dumps({"source": "© OpenStreetMap-Mitwirkende, ODbL", "bbox": args.bbox,
                               "buildings": buildings}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(buildings)} Gebäude gespeichert in {OUT}")
