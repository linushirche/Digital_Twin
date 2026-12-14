"""
Haus-Twins mit digitalem Blitzableiter, Demo-Umgebung Erlangen.  Nur numpy.

    from house_twins import load_houses, live_state
    from sensor_feed import ensure, load_reports
    houses = load_houses(participation=0.45)
    reports = load_reports(houses, ensure())     # Eingang der Blitzableiter (generated_demodata/lightning_reports.csv)
    state = live_state(houses, reports, minute=18)
    state.p_now[i]          -> Wahrscheinlichkeit, dass Haus i in den nächsten 10 Minuten getroffen wird

Idee
  1. Jedes Gebäude ist ein Haus-Twin. Grundriss aus OpenStreetMap (generated_demodata/erlangen_buildings.json),
     Länge und Breite aus dem kleinsten umschließenden Rechteck, Höhe aus den Geschossen
     (Kundendaten aus houses.csv, sonst OSM building:levels, sonst Annahme je Gebäudetyp).
     In der Realität liefert der Kunde die Maße; die Rechnung bleibt gleich.
  2. Fangfläche nach IEC 62305-2 (Blitzschutz-Norm): Ae = L·B + 6·H·(L+B) + 9·π·H².
     Hohe und große Häuser ziehen Blitze an; so gehen die Hausmaße direkt ins Risiko ein.
  3. Nur Allianz-Kunden haben einen digitalen Blitzableiter. Er meldet Einschläge in sein Haus (Zeit, Stromstärke).
     Allianz-Häuser: die Demo-Kunden aus customers.csv plus ein fester Anteil der übrigen Wohngebäude (Kunden ohne
     Detailprofil im Prototyp). Gewerbe, öffentliche Gebäude und Nicht-Kunden melden nichts, bekommen aber ein Risiko.
     Andere Einschläge sieht niemand: das Lagebild entsteht nur aus den Meldungen der Teilnehmer. Die Meldungen
     kommen aus einer Datei (sensor_feed.py schreibt sie aus der Simulation, in echt wäre das der IoT-Eingang).
  4. Live-Dichte an jedem Haus: Gamma-Poisson-Schätzer über die Sensoren im Umkreis
        rho(x) = (A + Σ w_j · Treffer_j) / (B + Σ w_j · Ae_j · Fenster),   w_j = exp(-d_j² / 2σ²)
     Treffer geteilt durch beobachtete Fangfläche mal Zeit. Mehr Teilnehmer = mehr Beobachtung = sichereres Bild.
     Ohne Meldungen bleibt rho bei der Grundrate (A/B).
  5. Einschlag-Wahrscheinlichkeit in den nächsten T Minuten: P = 1 - exp(-∫ rho · Ae dt).
     Schaden: P_Schaden = P · P_B mit P_B = 0,2 bei Blitzableiter (Schutzklasse IV), 1,0 ohne.
  6. Prognose: Zugbahn aus den gemeldeten Einschlägen (gewichtete Regression Ort ~ Zeit);
     das Dichtefeld wird mit der Zugbahn verschoben: rho(x, t+Δ) = rho(x - v·Δ, t).

Die Gewitterzelle ist simuliert (deterministisch über SEED) und für die Demo verdichtet und verlangsamt.
Alle Annahmen stehen als Konstanten oben in dieser Datei.
"""
from __future__ import annotations

import csv
import json
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

DATA_FOLDER = Path(__file__).parent / "generated_demodata"
BUILDINGS_FILE = DATA_FOLDER / "erlangen_buildings.json"
CITY = "Erlangen"

# ---------- Gebäude ----------
SKIP_OSM_TYPES = {"garage", "garages", "shed", "carport", "roof", "hut", "outbuilding", "greenhouse", "no",
                  "construction", "service", "container", "kiosk", "transformer_tower", "bunker", "ruins"}
MIN_FOOTPRINT_M2 = 30
FLOOR_HEIGHT_M = 3.0
ROOF_HEIGHT_M = 1.5
OSM_TYPES = {
    "apartments": "apartment", "residential": "apartment", "dormitory": "apartment",
    "house": "detached_house", "detached": "detached_house",
    "semidetached_house": "semi_detached", "terrace": "terraced_house",
    "retail": "commercial", "commercial": "commercial", "office": "commercial", "industrial": "commercial",
    "hotel": "commercial", "warehouse": "commercial",
    "public": "public", "school": "public", "church": "public", "university": "public", "civic": "public",
    "kindergarten": "public", "hospital": "public",
}
DEFAULT_FLOORS = {"apartment": 4, "detached_house": 2, "semi_detached": 2, "terraced_house": 3,
                  "commercial": 3, "public": 3}
TYPE_LABELS = {"apartment": "Mehrfamilienhaus", "detached_house": "Einfamilienhaus", "semi_detached": "Doppelhaushälfte",
               "terraced_house": "Reihenhaus", "commercial": "Gewerbe", "public": "Öffentliches Gebäude"}

# Demo-Annahme: Alle Demo-Kunden haben einen digitalen Blitzableiter, außer Anna (C0021): Sie ist Allianz-Kundin
# ohne Sensor und wird allein durch die Meldungen der anderen Kunden gewarnt.
CUSTOMER_SENSORS = {"C0021": False}
RESIDENTIAL = {"apartment", "detached_house", "semi_detached", "terraced_house"}
# Ankerpunkte (Meter vom Mittelpunkt), an denen die Kundenhäuser in der Demo-Umgebung liegen; beide auf der Zugbahn.
CUSTOMER_ANCHORS = {"C0021": (520.0, 330.0), "C0002": (-150.0, -120.0)}
UNKNOWN_ADDRESS = "Adresse unbekannt"
SPREAD_M = (700.0, 520.0)               # übrige Kundenhäuser: Ankerpunkte in diesem Bereich um den Mittelpunkt
ANCHOR_RADIUS_M = 200.0                 # passender Gebäudetyp in diesem Umkreis, sonst nächstes Wohngebäude

DEFAULT_PARTICIPATION = 0.45            # Anteil der übrigen Wohngebäude, die Allianz-Kunden sind (mit Blitzableiter)

# ---------- Gewitter (Simulation) ----------
SEED = 7
DURATION_MIN = 36
STORM_START_M = (-2600.0, -1750.0)      # Startpunkt der Zellmitte, Meter vom Mittelpunkt (Südwesten)
STORM_VELOCITY = (150.0, 100.0)         # m/min nach Osten/Norden, rund 11 km/h (Demo: langsamer als typisch)
STORM_SIGMA_M = 420.0                   # Ausdehnung des Kerns
STORM_PEAK_DENSITY = 24.0               # Erdblitze pro km² und Minute im Kern zur Spitze (Demo: sehr starkes Gewitter,
                                        # so dicht, dass das Kundennetz die Zugbahn ruhig und früh erkennt)
STORM_PEAK_MIN, STORM_LIFE_MIN = 18.0, 9.0
CLOCK_START = (17, 30)                  # Uhrzeit von Minute 0

# ---------- Schätzer und Risiko ----------
WINDOW_MIN = 5.0                        # Meldungen der letzten 5 Minuten bilden das Live-Bild
KERNEL_SIGMA_M = 180.0                  # Reichweite, in der eine Sensormeldung für Nachbarn zählt
PRIOR_HITS = 0.01                       # A: Pseudo-Treffer
BASE_DENSITY = 2e-8                     # Grundrate pro m² und Minute (≈ 0,02 / km² / min), B = A / Grundrate
HORIZON_MIN = 10.0                      # Risiko für die nächsten 10 Minuten
FORECAST_LEAD_MIN = 15.0                # Prognosefenster beginnt in 15 Minuten
TRACK_MIN = 12.0                        # Zugbahn aus Meldungen der letzten 12 Minuten
PROTECTION_FACTOR = 0.2                 # P_B mit Blitzableiter (IEC 62305-2, Schutzklasse IV)
AVG_LIGHTNING_DAMAGE_EUR = 9000         # mittlerer Blitzschaden je Einschlag (Feuer, Überspannung)
ETA_RADIUS_M = 450.0                    # Gewitter "erreicht" ein Haus, wenn die Zellmitte so nah ist
LEVELS = (0.01, 0.05, 0.20)             # Schwellen niedrig / erhöht / hoch / sehr hoch


@dataclass
class Houses:
    """Alle Haus-Twins der Demo-Umgebung als Spalten (Index i = ein Haus)."""
    ids: list[str]
    osm_ids: list[int]
    polygons: list[list[list[float]]]   # [[lon, lat], ...]
    lon: np.ndarray
    lat: np.ndarray
    x: np.ndarray                        # Meter östlich vom Mittelpunkt
    y: np.ndarray                        # Meter nördlich vom Mittelpunkt
    building_type: list[str]
    floors: np.ndarray
    height_m: np.ndarray
    length_m: np.ndarray
    width_m: np.ndarray
    footprint_m2: np.ndarray
    collection_area_m2: np.ndarray
    allianz: np.ndarray                  # bool: Allianz-Kunde (Demo-Kunde oder Kunde ohne Detailprofil)
    has_sensor: np.ndarray               # bool: nur Allianz-Häuser haben einen Blitzableiter
    customer_id: list[str]               # "" wenn kein Kunde
    year: list[int | None]
    address: list[str]
    origin: tuple[float, float]          # (lat, lon) des Mittelpunkts
    source: str

    def __len__(self) -> int:
        return len(self.ids)

    def index_of_customer(self, customer_id: str) -> int | None:
        return self.customer_id.index(customer_id) if customer_id in self.customer_id else None


@dataclass
class Storm:
    """Alle simulierten Erdblitze; hit = Index des getroffenen Hauses oder -1 (Boden)."""
    t: np.ndarray
    x: np.ndarray
    y: np.ndarray
    lon: np.ndarray
    lat: np.ndarray
    current_ka: np.ndarray
    hit: np.ndarray


@dataclass
class LiveState:
    """Lagebild zu einer Minute, nur aus den Meldungen der Blitzableiter berechnet."""
    minute: int
    density_now: np.ndarray              # Erdblitze pro km² und Minute, geschätzt
    p_now: np.ndarray                    # Einschlag in den nächsten HORIZON_MIN Minuten
    p_forecast: np.ndarray               # Einschlag im Fenster ab FORECAST_LEAD_MIN
    p_damage_now: np.ndarray
    expected_damage_eur: np.ndarray
    eta_min: np.ndarray                  # Minuten bis das Gewitter das Haus erreicht, nan = nicht absehbar
    nearby_sensors: np.ndarray           # Sensoren im Umkreis von KERNEL_SIGMA_M
    nearby_reports: np.ndarray           # gemeldete Einschläge im Fenster, im Umkreis
    reported: np.ndarray                 # Indizes der Meldungen im Fenster (in den Meldungen aus sensor_feed)
    unseen: np.ndarray                   # Indizes der nicht gemeldeten Blitze im Fenster (im simulierten Gewitter)
    flashes: np.ndarray                  # Meldungen der letzten Minute (für die Animation)
    velocity: tuple[float, float] | None # m/min
    center_now: tuple[float, float] | None
    center_forecast: tuple[float, float] | None


# ============================================================
# 1. Gebäude laden
# ============================================================

def _local(lon, lat, origin):
    lat0, lon0 = origin
    return (np.asarray(lon) - lon0) * 111_320 * np.cos(np.radians(lat0)), (np.asarray(lat) - lat0) * 110_574


def _to_lonlat(x, y, origin):
    lat0, lon0 = origin
    return lon0 + np.asarray(x) / (111_320 * np.cos(np.radians(lat0))), lat0 + np.asarray(y) / 110_574


def _shoelace(px: np.ndarray, py: np.ndarray) -> float:
    return 0.5 * abs(float(np.dot(px, np.roll(py, -1)) - np.dot(py, np.roll(px, -1))))


def _min_rectangle(px: np.ndarray, py: np.ndarray) -> tuple[float, float]:
    """Länge und Breite des kleinsten umschließenden Rechtecks (rotierende Kanten der konvexen Hülle)."""
    points = sorted(set(zip(px.tolist(), py.tolist())))
    if len(points) < 3:
        return 1.0, 1.0

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in points:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(points):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    hull = np.array(lower[:-1] + upper[:-1])
    best = (np.inf, 1.0, 1.0)
    for i in range(len(hull)):
        dx, dy = hull[(i + 1) % len(hull)] - hull[i]
        angle = np.arctan2(dy, dx)
        c, s = np.cos(-angle), np.sin(-angle)
        rx, ry = hull[:, 0] * c - hull[:, 1] * s, hull[:, 0] * s + hull[:, 1] * c
        w, h = rx.max() - rx.min(), ry.max() - ry.min()
        if w * h < best[0]:
            best = (w * h, max(w, h), min(w, h))
    return float(best[1]), float(best[2])


def collection_area(length: np.ndarray, width: np.ndarray, height: np.ndarray) -> np.ndarray:
    """Äquivalente Fangfläche eines freistehenden Gebäudes nach IEC 62305-2 in m²."""
    return length * width + 6 * height * (length + width) + 9 * np.pi * height ** 2


def _unit(key: str) -> float:
    """Deterministische Zahl in [0, 1) je Schlüssel."""
    return zlib.crc32(key.encode()) / 2 ** 32


def _area_customers() -> list[dict]:
    """Kunden aus customers.csv mit Wohnort CITY, verknüpft mit ihrem Haus aus houses.csv."""
    def rows(name):
        path = DATA_FOLDER / name
        with path.open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))
    houses = {row["Customer_ID"]: row for row in rows("houses.csv")}
    return [{"customer_id": row["customer_id"], **houses[row["customer_id"]]}
            for row in rows("customers.csv") if row["residence_city"] == CITY and row["customer_id"] in houses]


def load_houses(participation: float = DEFAULT_PARTICIPATION) -> Houses:
    """Haus-Twins aus OSM plus Kundendaten. participation = Anteil der übrigen Wohngebäude, die Allianz-Kunden sind."""
    raw = json.loads(BUILDINGS_FILE.read_text(encoding="utf-8"))
    all_lon = np.concatenate([np.array(b["polygon"])[:, 0] for b in raw["buildings"]])
    all_lat = np.concatenate([np.array(b["polygon"])[:, 1] for b in raw["buildings"]])
    origin = (float(all_lat.mean()), float(all_lon.mean()))

    records = []
    for b in raw["buildings"]:
        osm_type = b.get("building", "yes")
        if osm_type in SKIP_OSM_TYPES:
            continue
        ring = np.array(b["polygon"], dtype=float)
        px, py = _local(ring[:, 0], ring[:, 1], origin)
        area = _shoelace(px, py)
        if area < MIN_FOOTPRINT_M2:
            continue
        kind = OSM_TYPES.get(osm_type) or ("detached_house" if area <= 140 else "apartment")
        try:
            floors = int(float(b.get("building:levels", "")))
        except ValueError:
            jitter = 1 if _unit(f"floors{b['osm_id']}") > 0.7 else 0
            floors = DEFAULT_FLOORS[kind] + jitter
        length, width = _min_rectangle(px, py)
        street = b.get("addr:street", "")
        address = f"{street} {b.get('addr:housenumber', '')}".strip() if street else UNKNOWN_ADDRESS
        records.append(dict(osm_id=b["osm_id"], polygon=b["polygon"], cx=float(px[:-1].mean()), cy=float(py[:-1].mean()),
                            kind=kind, floors=max(floors, 1), length=length, width=width, area=area,
                            address=address, customer="", year=None))

    # Kundenhäuser: Gebäude passenden Typs nahe einem festen Ankerpunkt; Geschosse und Baujahr aus houses.csv.
    taken: set[int] = set()
    residential = RESIDENTIAL
    for customer in _area_customers():
        # Ohne festen Anker: fester Zufallspunkt je Kunde im Gebiet, damit sich die Kundenhäuser über die Karte verteilen
        cid = customer["customer_id"]
        anchor = CUSTOMER_ANCHORS.get(cid, ((_unit(f"ax{cid}") - 0.5) * 2 * SPREAD_M[0],
                                            (_unit(f"ay{cid}") - 0.5) * 2 * SPREAD_M[1]))
        wanted = customer["building_type"]

        def distance(i):
            return np.hypot(records[i]["cx"] - anchor[0], records[i]["cy"] - anchor[1])

        free = [i for i in range(len(records)) if i not in taken and records[i]["address"] != UNKNOWN_ADDRESS]
        same_type = [i for i in free if records[i]["kind"] == wanted and distance(i) <= ANCHOR_RADIUS_M]
        best = min(same_type or [i for i in free if records[i]["kind"] in residential], key=distance)
        taken.add(best)
        records[best].update(customer=customer["customer_id"], kind=wanted,
                             floors=int(customer["amount_of_floors"]), year=int(customer["year"]))

    floors = np.array([r["floors"] for r in records], dtype=float)
    height = floors * FLOOR_HEIGHT_M + ROOF_HEIGHT_M
    length = np.array([r["length"] for r in records])
    width = np.array([r["width"] for r in records])
    x = np.array([r["cx"] for r in records])
    y = np.array([r["cy"] for r in records])
    lon, lat = _to_lonlat(x, y, origin)
    # Allianz-Häuser: alle Demo-Kunden plus ein fester Anteil der übrigen Wohngebäude. Nur sie haben Blitzableiter.
    allianz = np.array([bool(r["customer"]) or (r["kind"] in RESIDENTIAL and _unit(f"sensor{r['osm_id']}") < participation)
                        for r in records])
    sensors = np.array([CUSTOMER_SENSORS.get(r["customer"], True) if r["customer"] else bool(a)
                        for r, a in zip(records, allianz)])
    return Houses(
        ids=[f"B{i + 1:04d}" for i in range(len(records))],
        osm_ids=[r["osm_id"] for r in records],
        polygons=[r["polygon"] for r in records],
        lon=lon, lat=lat, x=x, y=y,
        building_type=[r["kind"] for r in records],
        floors=floors.astype(int), height_m=height, length_m=length, width_m=width,
        footprint_m2=np.array([r["area"] for r in records]),
        collection_area_m2=collection_area(length, width, height),
        allianz=allianz,
        has_sensor=sensors,
        customer_id=[r["customer"] for r in records],
        year=[r["year"] for r in records],
        address=[r["address"] for r in records],
        origin=origin, source=raw.get("source", "OpenStreetMap"),
    )


# ============================================================
# 2. Gewitter simulieren (die "Wirklichkeit", die das Netz nur teilweise sieht)
# ============================================================

def storm_center(t: float) -> tuple[float, float]:
    return STORM_START_M[0] + STORM_VELOCITY[0] * t, STORM_START_M[1] + STORM_VELOCITY[1] * t


def strike_rate(t: float) -> float:
    """Erdblitze pro Minute der ganzen Zelle zur Zeit t."""
    intensity = np.exp(-0.5 * ((t - STORM_PEAK_MIN) / STORM_LIFE_MIN) ** 2)
    return STORM_PEAK_DENSITY * 1e-6 * 2 * np.pi * STORM_SIGMA_M ** 2 * intensity


def simulate_storm(houses: Houses, seed: int = SEED) -> Storm:
    """Alle Erdblitze der Zelle; jeder trifft das Haus, in dessen Fangradius er am tiefsten liegt, sonst den Boden."""
    rng = np.random.default_rng(seed)
    t, x, y = [], [], []
    for minute in range(DURATION_MIN):
        n = rng.poisson(strike_rate(minute + 0.5))
        times = minute + rng.random(n)
        for ti in np.sort(times):
            cx, cy = storm_center(ti)
            t.append(ti)
            x.append(cx + rng.normal(0, STORM_SIGMA_M))
            y.append(cy + rng.normal(0, STORM_SIGMA_M))
    t, x, y = np.array(t), np.array(x), np.array(y)
    radius = np.sqrt(houses.collection_area_m2 / np.pi)
    depth = radius[None, :] - np.hypot(x[:, None] - houses.x[None, :], y[:, None] - houses.y[None, :])
    hit = np.where(depth.max(axis=1) > 0, depth.argmax(axis=1), -1)
    lon, lat = _to_lonlat(x, y, houses.origin)
    return Storm(t, x, y, lon, lat, np.round(rng.lognormal(np.log(30), 0.5, len(t)), 1), hit)


# ============================================================
# 3. Lagebild aus den Meldungen
# ============================================================

def _density(px: np.ndarray, py: np.ndarray, houses: Houses, hits: np.ndarray) -> np.ndarray:
    """Geschätzte Blitzdichte (pro m² und Minute) an den Punkten (px, py) aus Sensortreffern im Fenster."""
    sensors = np.flatnonzero(houses.has_sensor)
    d2 = (px[:, None] - houses.x[sensors][None, :]) ** 2 + (py[:, None] - houses.y[sensors][None, :]) ** 2
    w = np.exp(-d2 / (2 * KERNEL_SIGMA_M ** 2))
    exposure = houses.collection_area_m2[sensors] * WINDOW_MIN
    return (PRIOR_HITS + w @ hits[sensors]) / (PRIOR_HITS / BASE_DENSITY + w @ exposure)


def _track(storm: Storm, idx: np.ndarray, minute: float):
    """Zugrichtung und aktuelle Zellmitte aus gemeldeten Einschlägen (gewichtete Regression Ort ~ Zeit)."""
    recent = idx[storm.t[idx] > minute - TRACK_MIN]
    if len(recent) < 4 or np.ptp(storm.t[recent]) < 3:
        return None, (float(storm.x[recent].mean()), float(storm.y[recent].mean())) if len(recent) else None
    t = storm.t[recent] - minute
    w = np.exp(t / 6)                    # jüngere Meldungen zählen mehr
    design = np.column_stack([np.ones_like(t), t]) * np.sqrt(w)[:, None]
    (x0, vx), *_ = np.linalg.lstsq(design, storm.x[recent] * np.sqrt(w), rcond=None)
    (y0, vy), *_ = np.linalg.lstsq(design, storm.y[recent] * np.sqrt(w), rcond=None)
    speed = np.hypot(vx, vy)
    if speed > 600:                      # unplausibel schnell: Richtung behalten, Tempo begrenzen
        vx, vy = vx * 600 / speed, vy * 600 / speed
    return (float(vx), float(vy)), (float(x0), float(y0))


def _probability(houses: Houses, hits: np.ndarray, velocity, start: float, length: float, steps: int = 5) -> np.ndarray:
    """P(Einschlag) im Fenster [start, start+length] Minuten ab jetzt, Dichtefeld mit der Zugbahn verschoben."""
    vx, vy = velocity or (0.0, 0.0)
    offsets = start + (np.arange(steps) + 0.5) * length / steps
    rate = np.mean([_density(houses.x - vx * o, houses.y - vy * o, houses, hits) for o in offsets], axis=0)
    return 1 - np.exp(-rate * houses.collection_area_m2 * length)


def live_state(houses: Houses, reports: Storm, minute: int, truth: Storm | None = None) -> LiveState:
    """Lagebild zur Minute, nur aus den eingegangenen Meldungen (sensor_feed.load_reports) berechnet.

    truth ist das simulierte Gewitter und dient nur der Kennzahl „weitere ohne Sensor unerkannt“; die Rechnung nutzt es nicht.
    """
    known = np.flatnonzero((reports.t <= minute) & (reports.hit >= 0))
    known = known[houses.has_sensor[reports.hit[known]]]               # nur Meldungen aus Sensorhäusern zählen
    in_window = known[reports.t[known] > minute - WINDOW_MIN]
    hits = np.bincount(reports.hit[in_window], minlength=len(houses)).astype(float)

    velocity, center = _track(reports, known, minute)
    density = _density(houses.x, houses.y, houses, hits)
    p_now = _probability(houses, hits, velocity, 0.0, HORIZON_MIN)
    p_forecast = _probability(houses, hits, velocity, FORECAST_LEAD_MIN, HORIZON_MIN) if velocity else p_now.copy()
    p_damage = p_now * np.where(houses.has_sensor, PROTECTION_FACTOR, 1.0)

    eta = np.full(len(houses), np.nan)
    center_forecast = None
    if velocity and center:
        for lead in range(0, 31):
            cx, cy = center[0] + velocity[0] * lead, center[1] + velocity[1] * lead
            close = np.isnan(eta) & (np.hypot(houses.x - cx, houses.y - cy) <= ETA_RADIUS_M)
            eta[close] = lead
        center_forecast = (center[0] + velocity[0] * FORECAST_LEAD_MIN, center[1] + velocity[1] * FORECAST_LEAD_MIN)

    d2 = (houses.x[:, None] - houses.x[None, :]) ** 2 + (houses.y[:, None] - houses.y[None, :]) ** 2
    near = d2 <= KERNEL_SIGMA_M ** 2
    unseen = np.array([], dtype=int)
    if truth is not None:
        window_all = np.flatnonzero((truth.t <= minute) & (truth.t > minute - WINDOW_MIN))
        sensed = (truth.hit[window_all] >= 0) & houses.has_sensor[np.maximum(truth.hit[window_all], 0)]
        unseen = window_all[~sensed]
    return LiveState(
        minute=minute,
        density_now=density * 1e6,
        p_now=p_now, p_forecast=p_forecast, p_damage_now=p_damage,
        expected_damage_eur=np.round(p_damage * AVG_LIGHTNING_DAMAGE_EUR),
        eta_min=eta,
        nearby_sensors=near[:, houses.has_sensor].sum(axis=1),
        nearby_reports=(near * hits[None, :]).sum(axis=1).astype(int),
        reported=in_window,
        unseen=unseen,
        flashes=known[reports.t[known] > minute - 1],
        velocity=velocity, center_now=center, center_forecast=center_forecast,
    )


# ============================================================
# Hilfen für die Anzeige
# ============================================================

def level(p: float) -> int:
    """0 niedrig, 1 erhöht, 2 hoch, 3 sehr hoch."""
    return int(np.searchsorted(LEVELS, p, side="right"))


def clock(minute: float) -> str:
    total = CLOCK_START[0] * 60 + CLOCK_START[1] + int(minute)
    return f"{total // 60 % 24:02d}:{total % 60:02d}"


def heading(velocity: tuple[float, float]) -> str:
    """Himmelsrichtung, in die das Gewitter zieht."""
    names = ["Norden", "Nordosten", "Osten", "Südosten", "Süden", "Südwesten", "Westen", "Nordwesten"]
    angle = (np.degrees(np.arctan2(velocity[0], velocity[1])) + 360) % 360
    return names[int((angle + 22.5) // 45) % 8]


def to_local(houses: Houses, lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Länge/Breite in Meter vom Mittelpunkt der Demo-Umgebung."""
    return _local(lon, lat, houses.origin)


def to_lonlat(houses: Houses, xy: tuple[float, float]) -> tuple[float, float]:
    lon, lat = _to_lonlat(xy[0], xy[1], houses.origin)
    return float(lon), float(lat)


if __name__ == "__main__":
    from sensor_feed import ensure, load_reports
    houses = load_houses()
    storm = simulate_storm(houses)
    reports = load_reports(houses, ensure())
    print(f"{len(houses)} Haus-Twins, {houses.has_sensor.sum()} mit Blitzableiter, {len(storm.t)} Blitze simuliert, "
          f"{(storm.hit >= 0).sum()} in Häuser")
    for cid in filter(None, houses.customer_id):
        i = houses.index_of_customer(cid)
        print(f"  {cid}: {houses.address[i]}, {TYPE_LABELS[houses.building_type[i]]}, "
              f"{houses.length_m[i]:.0f}×{houses.width_m[i]:.0f}×{houses.height_m[i]:.0f} m, "
              f"Fangfläche {houses.collection_area_m2[i]:,.0f} m², Sensor {houses.has_sensor[i]}")
    for minute in (6, 10, 14, 18, 22, 26):
        s = live_state(houses, reports, minute, truth=storm)
        v = f"{heading(s.velocity)} {np.hypot(*s.velocity) * 0.06:.0f} km/h" if s.velocity else "unbekannt"
        print(f"{clock(minute)}  Meldungen {len(s.reported):3d}  ungesehen {len(s.unseen):3d}  "
              f"Häuser ≥5 %: jetzt {(s.p_now >= 0.05).sum():4d}  in 15 min {(s.p_forecast >= 0.05).sum():4d}  "
              f"max {s.p_now.max():.0%}  Zug {v}")
