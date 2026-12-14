"""
Simulierter IoT-Eingang der digitalen Blitzableiter.

In echt meldet jeder Blitzableiter einen Einschlag in sein Haus per Funk (z. B. MQTT über einen IoT-Hub) mit Zeit,
Stromstärke und Sensorkennung. Diese Kommunikation bauen wir nicht nach: Der Simulator schreibt die Meldungen, die
die Sensoren während des simulierten Gewitters senden würden, in eine Datei. Der Haus-Twin (house_twins.live_state)
kennt nur diese Datei, nicht das simulierte Gewitter selbst.

    python sensor_feed.py          # Meldungsdatei neu schreiben und kurz zusammenfassen

Die Datei: generated_demodata/lightning_reports.csv, eine Zeile je gemeldetem Einschlag:
    report_id, received_at (Uhrzeit), minute (seit Gewitterbeginn), sensor_id, house_id, customer_id,
    current_ka (Stromstärke), lon, lat
Wer sie neu erzeugt, bekommt dasselbe Ergebnis (das Gewitter ist deterministisch über house_twins.SEED).
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

import house_twins as ht

REPORTS_FILE = ht.DATA_FOLDER / "lightning_reports.csv"
FIELDS = ["report_id", "received_at", "minute", "sensor_id", "house_id", "customer_id", "current_ka", "lon", "lat"]
# Ändert sich eine dieser Dateien, passen Häuser und Sensoren nicht mehr zur Meldungsdatei: dann neu schreiben.
INPUTS = [Path(ht.__file__), Path(__file__), ht.BUILDINGS_FILE, ht.DATA_FOLDER / "customers.csv",
          ht.DATA_FOLDER / "houses.csv"]


def _received_at(minute: float) -> str:
    seconds = int(round((minute % 1) * 60)) % 60
    return f"{ht.clock(minute)}:{seconds:02d}"


def generate(participation: float = ht.DEFAULT_PARTICIPATION, path: Path = REPORTS_FILE) -> int:
    """Simuliert das Gewitter und schreibt nur das, was die Blitzableiter melden würden. Gibt die Anzahl zurück."""
    houses = ht.load_houses(participation)
    storm = ht.simulate_storm(houses)
    sensed = [k for k in np.argsort(storm.t) if storm.hit[k] >= 0 and houses.has_sensor[storm.hit[k]]]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(FIELDS)
        for n, k in enumerate(sensed, start=1):
            i = int(storm.hit[k])
            writer.writerow([f"R{n:04d}", _received_at(storm.t[k]), f"{storm.t[k]:.5f}", f"LA-{houses.ids[i]}",
                             houses.ids[i], houses.customer_id[i], f"{storm.current_ka[k]:.1f}",
                             f"{storm.lon[k]:.7f}", f"{storm.lat[k]:.7f}"])
    return len(sensed)


def ensure(participation: float = ht.DEFAULT_PARTICIPATION, path: Path = REPORTS_FILE) -> Path:
    """Schreibt die Meldungsdatei, falls sie fehlt oder älter ist als Gebäude, Kunden oder Simulationscode."""
    newest_input = max(p.stat().st_mtime for p in INPUTS if p.exists())
    if not path.exists() or path.stat().st_mtime < newest_input:
        generate(participation, path)
    return path


def load_reports(houses: ht.Houses, path: Path = REPORTS_FILE) -> ht.Storm:
    """Liest den Eingang als Spalten (gleiche Form wie das simulierte Gewitter, hit = Index des meldenden Hauses)."""
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    index = {house_id: i for i, house_id in enumerate(houses.ids)}
    rows = [r for r in rows if r["house_id"] in index and houses.has_sensor[index[r["house_id"]]]]
    lon = np.array([float(r["lon"]) for r in rows])
    lat = np.array([float(r["lat"]) for r in rows])
    x, y = ht.to_local(houses, lon, lat)
    return ht.Storm(
        t=np.array([float(r["minute"]) for r in rows]), x=x, y=y, lon=lon, lat=lat,
        current_ka=np.array([float(r["current_ka"]) for r in rows]),
        hit=np.array([index[r["house_id"]] for r in rows], dtype=int),
    )


if __name__ == "__main__":
    count = generate()
    houses = ht.load_houses()
    reports = load_reports(houses)
    customers = sorted({houses.customer_id[i] for i in reports.hit if houses.customer_id[i]})
    print(f"{count} Meldungen von {len(set(reports.hit.tolist()))} Blitzableitern nach {REPORTS_FILE.name} geschrieben"
          f" ({ht.clock(reports.t.min())} bis {ht.clock(reports.t.max())}); Kundenhäuser darunter: {customers or 'keine'}")
