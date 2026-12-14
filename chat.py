"""
Chat über einen Kunden.  Aufruf:  ask("C0010", "Welche Events gab es bei dem Kunden?")

Claude bekommt den kompletten Twin-Kontext (Stammdaten, Haus, IoT, Life Events,
Risiken, Predictions, Empfehlungen) als JSON und beantwortet die Frage daraus.
Claude entscheidet nichts, es erklärt nur, was die Regel-Engine berechnet hat.

API-Key:  Datei .env im Projektordner (oder als Umgebungsvariable exportieren), eine der beiden Zeilen:
            ANTHROPIC_API_KEY=sk-ant-...     direkt über Anthropic
            OPENROUTER_API_KEY=sk-or-...     über OpenRouter (Modell: OPENROUTER_MODEL, Standard siehe unten)
          Ein OpenRouter-Key (sk-or-...) unter ANTHROPIC_API_KEY wird ebenfalls erkannt.
In beiden Fällen bekommt das Modell nur den Twin-Kontext des gerade gewählten Kunden.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import asdict
from pathlib import Path

import anthropic

from data_loader import load_customer
from digital_twin import DigitalTwin
from models import IoT

CONFIG = Path(__file__).parent / "config.toml"


def _load_dotenv():
    """Liest .env neben dieser Datei und setzt die Variablen, falls noch nicht gesetzt."""
    env = Path(__file__).parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

MODEL = "claude-opus-5-5"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "anthropic/claude-opus-5.5")   # gleiches Modell über OpenRouter


def _openrouter_key() -> str | None:
    """OpenRouter-Key aus OPENROUTER_API_KEY oder (an sk-or- erkennbar) aus ANTHROPIC_API_KEY."""
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
    return os.environ.get("OPENROUTER_API_KEY") or (anthropic_key if anthropic_key.startswith("sk-or-") else None)


def provider() -> str | None:
    """"openrouter", "anthropic" oder None (kein Key: Dashboard zeigt den regelbasierten Leitfaden)."""
    if _openrouter_key():
        return "openrouter"
    return "anthropic" if os.environ.get("ANTHROPIC_API_KEY") else None


def _openrouter(system: str, messages: list[dict], max_tokens: int = 2048) -> str:
    """Eine Anfrage an OpenRouter (OpenAI-kompatibles Format); System-Prompt enthält den Twin-Kontext."""
    body = {"model": OPENROUTER_MODEL, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}] + messages}
    request = urllib.request.Request(
        OPENROUTER_URL, data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {_openrouter_key()}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"OpenRouter {error.code}: {error.read().decode('utf-8', 'replace')[:300]}") from error
    return data["choices"][0]["message"].get("content") or ""

SYSTEM = """Du bist Assistent für einen Allianz-Kundenberater.
Du bekommst den vollständigen Datenkontext eines Kunden als JSON.
Beantworte Fragen des Beraters kurz und sachlich auf Deutsch, nur aus diesem Kontext.
Erfinde keine Daten. Wenn etwas nicht im Kontext steht, sage das.
Zahlen (Wahrscheinlichkeiten, Beträge) immer mit ihren Treibern begründen, die stehen im Kontext.
Empfehlungen nie als Verkaufsdruck formulieren, sondern als Schutz für den Kunden."""


def build_context(twin: DigitalTwin) -> dict:
    """Alles, was der Twin weiß, als ein JSON-Objekt."""
    return {
        "person": asdict(twin.person) | {"age": twin.person.age},
        "house": asdict(twin.house),
        "iot": asdict(twin.iot),
        "life_events": [asdict(e) for e in twin.customer.life_events],
        "claims": [asdict(c) for c in twin.customer.incidents],
        "risks_12m": {k: asdict(v) for k, v in twin.risks().items()},
        "predicted_events_12m": {k: asdict(v) for k, v in twin.predicted_events().items()},
        "recommendations": [asdict(r) for r in twin.recommendations()],
        "similar_customers_prediction": {k: asdict(v) for k, v in twin.similar_events().items()},
        "regional_trends": {k: {"region": v.region, "label": v.label, "forecast_next_3": v.forecast[:3]}
                            for k, v in twin.regional_trends().items()},
    }


def ask(customer_id: str, prompt: str, history: list | None = None,
        iot: IoT | None = None, contracts: list[str] | None = None) -> str:
    """Eine Frage zu einem Kunden. history = bisherige Nachrichten für Folgefragen."""
    twin = DigitalTwin(load_customer(customer_id, iot=iot, contracts=contracts), config_path=CONFIG)
    context = json.dumps(build_context(twin), default=str, ensure_ascii=False, indent=1)

    messages = list(history or [])
    messages.append({"role": "user", "content": prompt})

    if provider() == "openrouter":
        answer = _openrouter(f"{SYSTEM}\n\nKundenkontext (JSON):\n{context}", messages)
        if history is not None:
            history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}]
        return answer

    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=4096,                            # Thinking-Tokens zählen mit, daher großzügig
        output_config={"effort": "low"},            # Q&A über gegebenen Kontext, kein tiefes Nachdenken nötig
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",                        # bei Safety-Refusal automatisch anderes Modell
        system=[
            {"type": "text", "text": SYSTEM},
            {"type": "text", "text": f"Kundenkontext (JSON):\n{context}",
             "cache_control": {"type": "ephemeral"}},   # Kontext bleibt gleich → gecacht bei Folgefragen
        ],
        messages=messages,
    )

    if response.stop_reason == "refusal":
        return "Die Anfrage wurde vom Modell abgelehnt."
    answer = "".join(b.text for b in response.content if b.type == "text")
    if history is not None:                         # Verlauf fortschreiben
        history.append({"role": "user", "content": prompt})
        history.append({"role": "assistant", "content": answer})
    return answer


REPORT_SYSTEM = """Du bist Assistent für Allianz-Kundenberater. Du bekommst den Datenkontext eines Kunden als JSON.
Erstelle einen knappen Vorbereitungsbericht für das nächste Gespräch, auf {lang}, als Markdown mit genau diesen Abschnitten:
**Situation** (2 Sätze), **Nächste Aktion** (1 Satz, mit Zeitpunkt), **Gesprächseinstieg** (2 Sätze wörtlich, freundlich, kein Verkaufsdruck),
**Drei Fragen** (Liste), **Belege** (Liste der Signale aus dem Kontext, mit Zahlen), **Nicht ansprechen** (1 Satz, falls etwas heikel ist, sonst weglassen).
Maximal 180 Wörter. Erfinde nichts, nutze nur den Kontext. Nenne den Kunden mit Anrede und Nachname."""


def prepare_report(customer_id: str, lang: str = "Deutsch", iot: IoT | None = None,
                   contracts: list[str] | None = None, name: str = "") -> str:
    """Knapper Gesprächsbericht (Markdown) für den Berater, aus dem Twin-Kontext."""
    twin = DigitalTwin(load_customer(customer_id, iot=iot, contracts=contracts), config_path=CONFIG)
    context = build_context(twin)
    context["next_best_action"] = asdict(twin.next_best_action())
    if name:
        context["person"]["name"] = name
    if provider() == "openrouter":
        return _openrouter(REPORT_SYSTEM.format(lang=lang),
                           [{"role": "user", "content": "Kundenkontext (JSON):\n" + json.dumps(context, default=str, ensure_ascii=False)}])
    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=MODEL, max_tokens=4096, output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        system=REPORT_SYSTEM.format(lang=lang),
        messages=[{"role": "user", "content": "Kundenkontext (JSON):\n" + json.dumps(context, default=str, ensure_ascii=False)}],
    )
    if response.stop_reason == "refusal":
        return "Der Bericht konnte nicht erstellt werden."
    return "".join(b.text for b in response.content if b.type == "text")


if __name__ == "__main__":
    cid = sys.argv[1] if len(sys.argv) > 1 else "C0010"
    question = sys.argv[2] if len(sys.argv) > 2 else "Welche Life Events gab es bei dem Kunden und was empfiehlst du?"
    print(ask(cid, question, contracts=["hausrat", "haftpflicht_single"]))
