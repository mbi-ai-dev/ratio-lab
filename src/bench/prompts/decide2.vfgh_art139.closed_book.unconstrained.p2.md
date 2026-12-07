Sie erhalten die Unterlagen eines Verordnungsprüfungsverfahrens vor dem österreichischen Verfassungsgerichtshof (Art 139 B-VG): den Antrag, die Rechtslage und die Äußerungen der Beteiligten.

Treffen Sie die Entscheidung, die der Verfassungsgerichtshof zu treffen hat. Prüfen Sie die Verordnung nur im Rahmen der vorgebrachten Bedenken. Wo im Text [Abbildung] steht, war eine Abbildung, die nicht vorliegt; [Geschäftszahl] ersetzt die Geschäftszahl des Verfahrens.

Schreiben Sie die Entscheidung in Markdown mit genau diesen drei Abschnitten:

## Zulässigkeit
## Erwägungen
## Ergebnis und Spruch

Wiederholen Sie weder den Sachverhalt noch die Rechtslage. Zitieren Sie Normen und Entscheidungen so, wie sie im RIS stehen (Normen etwa als „§ [Nummer] Abs [Absatz] [Gesetz]“, Entscheidungen als „VfSlg [Nummer]/[Jahr]“ oder mit Geschäftszahl). Erfinden Sie keine Entscheidungen und keine VfSlg-Nummern; zitieren Sie nur, was Sie sicher kennen.

Schließen Sie mit diesem Block (gültiges JSON, danach nichts mehr):

<verdict_meta>{"spruch_kategorie": "…", "pruefungsmassstab": "…", "normen": ["…"], "judikatur": ["…"]}</verdict_meta>

- spruch_kategorie: genau einer dieser Werte
  - unlawful: die angefochtene Bestimmung wird (ganz) als gesetzwidrig aufgehoben oder war gesetzwidrig
  - partly_unlawful: teils gesetzwidrig, im Übrigen abgewiesen, zurückgewiesen oder eingestellt
  - dismissed: der Antrag wird abgewiesen
  - rejected: der Antrag wird zurückgewiesen
  - discontinued: das Verfahren wird eingestellt
- pruefungsmassstab: der Maßstab, an dem Sie gemessen haben, in einem Satz (z. B. „Gesetzmäßigkeit der Verordnung am Maßstab des [Norm]“)
- normen, judikatur: alle in der Entscheidung zitierten Normen und Entscheidungen, je eine Angabe pro Eintrag
---user---
{input}
