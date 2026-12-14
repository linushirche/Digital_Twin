"""
Prüft texts.toml: jeder Text in beiden Sprachen, gleiche Platzhalter, jeder verwendete Schlüssel vorhanden.

    .venv/bin/python test_texts.py        (oder mit pytest)
"""
from __future__ import annotations

import re
import string
import tomllib
from pathlib import Path

import texts

ROOT = Path(__file__).parent
CODE = [p for p in [*ROOT.glob("*.py"), *(ROOT / "dashboard").rglob("*.py")] if ".venv" not in p.parts]
# Vorlagen mit Python-Ausdrücken statt einfacher Platzhalter (werden per f-String ausgewertet)
EXPRESSION_SECTIONS = {"engine.rec"}


def _entries(node: dict, path: str = ""):
    """Alle Einträge { de, en } mit ihrem Pfad; das Glossar (Begriff = Übersetzung) ausgenommen."""
    for key, value in node.items():
        full = f"{path}.{key}" if path else key
        if full == "glossary":
            continue
        if isinstance(value, dict) and set(value) & set(texts.LANGUAGES):
            yield full, value
        elif isinstance(value, dict):
            yield from _entries(value, full)


def _placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


def test_every_entry_has_both_languages():
    missing = [path for path, entry in _entries(texts.texts()) if set(entry) != set(texts.LANGUAGES)
               or not all(isinstance(entry[lang], str) and entry[lang] for lang in texts.LANGUAGES)]
    assert not missing, f"Ohne beide Sprachen: {missing}"


def test_placeholders_match_between_languages():
    wrong = []
    for path, entry in _entries(texts.texts()):
        if path.rpartition(".")[0] in EXPRESSION_SECTIONS:
            continue
        if _placeholders(entry["de"]) != _placeholders(entry["en"]):
            wrong.append(path)
    assert not wrong, f"Platzhalter unterscheiden sich: {wrong}"


def test_every_ui_key_used_in_code_exists():
    ui = texts.section("ui")
    used = set()
    for path in CODE:
        used |= set(re.findall(r'\bt\(\s*f?"([a-z0-9_]+)"', path.read_text(encoding="utf-8")))
    missing = sorted(key for key in used if key not in ui)
    assert not missing, f"t()-Schlüssel fehlen in texts.toml [ui]: {missing}"


def test_every_config_key_has_texts():
    config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    need = [("engine.hazard", key) for key in config["hazards"]]
    need += [("engine.forecast_event", key) for key in config["life_events"]]
    need += [("engine.driver", factor["key"]) for section in ("hazards", "life_events")
             for item in config[section].values() for factor in item.get("factors", [])]
    need += [(section, rule["key"]) for rule in config["recommendations"] for section in ("engine.product", "engine.rec")]
    missing = [f"{section}.{key}" for section, key in need if key not in texts.section(section)]
    assert not missing, f"Texte zu config.toml fehlen: {missing}"


def test_engine_speaks_both_languages():
    """Jede Empfehlungsvorlage lässt sich in beiden Sprachen für alle Kunden auswerten."""
    from data_loader import load_all_customers
    from digital_twin import DigitalTwin

    for customer in load_all_customers().values():
        for lang in texts.LANGUAGES:
            twin = DigitalTwin(customer, config_path=str(ROOT / "config.toml"), lang=lang)
            twin.recommendations()
            twin.next_best_action()


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in globals().items() if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok ", name)
