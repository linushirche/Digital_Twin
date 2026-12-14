# Demo-Drehbuch Berater-Dashboard: Anna

Berater: **Markus**, Kundenberater. Kundin: **Anna Schneider** (C0021), 27, Studentin, Single, Erlangen.
Ihr Signal: Fahrraddiebstahl am 15.07.2026, 3.200 €, Anspruch abgelehnt, weil die Hausrat keinen
Fahrradbaustein hat. Genau der Fall, den Rene als Retention-Signal beschrieben hat. Dauer: etwa 4 Minuten.

Vorbereitung:
- Dashboard starten (`dashboard/`), Portal optional daneben
- `.env` mit `ANTHROPIC_API_KEY` oder `OPENROUTER_API_KEY` im Projektordner (nicht `.env.example`, die ist eingecheckt), sonst erscheint statt des KI-Berichts der regelbasierte Leitfaden
- Beim ersten Öffnen rechnet das Dashboard alle Twins (Spinner, wenige Sekunden)

| # | Klick | Was man sieht | Was man sagt |
|---|---|---|---|
| 1 | Dashboard öffnen | "Guten Morgen, Markus", priorisierte Liste in voller Breite (noch kein Kunde gewählt), Anna Schneider auf Platz 1 in Lila, Kategorie KUNDENBINDUNG, "Diese Woche" | "Markus bekommt keine Kundenliste, sondern eine Reihenfolge: wen muss ich diese Woche anrufen und warum. Ganz oben: Anna." |
| 2 | Auf die Karte zeigen | Begründung in der Karte: "Fahrraddiebstahl am 15.07.2026 über 3200 € abgelehnt: Entscheidung erklären, Alternative anbieten, Kündigungsrisiko senken" | "Kein Vertrieb, sondern Kundenbindung. Ein abgelehnter Schaden ist der häufigste Grund für eine Kündigung. Der Twin hat das erkannt, bevor Anna kündigt." |
| 2b | Annas Karte anklicken | Die Kunden hängen jetzt als Baum unter „Übersicht“ in der Sidebar, Annas Detailansicht nutzt die volle Breite. Ein Klick auf „Übersicht“ führt zurück zur Liste | |
| 3 | Personen-Twin → Abschnitt „Person“; dann „Details“ beim nächsten Schritt aufklappen | Steckbrief mit "Letzter Kontakt: Schadenmeldung 15.07.2026"; in „Details“ unter „Warum sehe ich das?“ die Quellen Kundendaten, Gebäudedaten, Life Events, Schadenhistorie | "Steckbrief wie beim Gebäude. 'Warum sehe ich das?' erklärt die Datenbasis der Empfehlung." |
| 4 | **Nächster Schritt** (oben) | Kundenbindung sichern · Abgelehnten Schadenfall nachfassen. Begründung: Schaden erklären, Alternative anbieten. Rechts: diese Woche, Konfidenz 90 %, Kundennutzen Vertrauen erhalten | "Das Gespräch hat zwei Teile: zuerst erklären, dann eine Lösung anbieten. In dieser Reihenfolge." |
| 5 | Darunter **Details** aufklappen (standardmäßig eingeklappt): **Belege** und **Weitere Themen** | Belege: Schadenfall, Umzug, Autokauf, Einbruchtrend Bayern, ähnliche Kunden. Weitere Themen: Fahrradbaustein, Einbruchschutz, Hausrat-Summe | "Jede Empfehlung kommt mit Belegen und einer Konfidenz. 90 %, weil ein abgelehnter Schaden ein Fakt ist, keine Prognose." |
| 6 | **Gespräch vorbereiten** | Nach etwa 10 Sekunden der KI-Kurzbericht: Situation, nächste Aktion, Gesprächseinstieg wörtlich, drei Fragen, Belege, "Nicht ansprechen" | "Claude fasst den Twin-Kontext in einen Gesprächsleitfaden. Markus liest zwei Minuten und ruft an. Die Entscheidung bleibt bei ihm." |
| 7 | Sidebar-Chat: "Warum wurde Annas Anspruch abgelehnt und was biete ich ihr an?" | Antwort aus dem Kontext: kein Fahrradbaustein, Fahrradbaustein anbieten, Hausrat-Summe prüfen | "Rückfragen gehen direkt an den Twin, ohne Aktensuche." |
| 8 | Umschalter **Personen-Twin** (Standard) | Haftpflicht und Kfz, Lebensereignisse Umzug und Autokauf, Life-Event-Prognosen im Vergleich zum Bestand, Reiter Ähnliche Kunden | "Der Twin der Person: was sich in Annas Leben ändert und wie sie im Vergleich zu 48 anderen Kunden dasteht." |
| 8b | Umschalter **Wohn-Twin** | Gebäudefakten neben der 3D-Nahansicht des Hauses (Knopf „Zur 3D-Twin-Ansicht“), Hausrat und Elementar, der abgelehnte Fahrraddiebstahl unter Schäden, Gefahren-Prognosen; Reiter Regionale Risiken (Heatmap Bayern mit Zeitschieber) und Haus-Twins 3D | "Der Twin des Zuhauses: alles, was auf den Ort wirkt. Der Einbruchtrend in Bayern steigt, das fließt in die Empfehlung ein." |
| 9 | Zurück zur Liste, Platz 2 bis 5 zeigen | Jonas Fischer: Kind geboren und Haushalt verändert, Haushalts-Check. Laura Bauer: Unwetterrisiko gemeldet, Unwetter-Vorsorge. Tim Schmidt: kein Rauchmelder, Altbau | "Dieselbe Logik für jeden Kunden: Kundenbindung vor Prävention vor Lücke vor Cross-Sell, frische Signale zuerst." |

Übergang zur Portal-Demo, falls beide gezeigt werden: Erst Portal (Anna meldet Umzug), dann Dashboard neu laden.
Anna hat dann zwei Signale, abgelehnter Schaden und Umzug, und steht erst recht oben.

Sätze für die Jury:
- "Woher kommt die Priorisierung?" Regeln in `config.toml`, jede mit Bedingung; der Text dazu steht in `texts.toml` (Deutsch und Englisch). Kein Modell entscheidet, Modelle liefern Signale (Risikoscore, Ähnlichkeit, regionaler Trend).
- "Was macht die KI?" Zusammenfassen und formulieren. Zahlen und Entscheidung kommen aus dem Twin.
- "Was ist neu gegenüber Customer 360?" Customer 360 zeigt, was ist. Der Twin sagt, was jetzt zählt und was zu tun ist, mit Belegen.
