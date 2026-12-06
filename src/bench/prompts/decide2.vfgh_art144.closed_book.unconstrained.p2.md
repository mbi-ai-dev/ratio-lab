Sie erhalten die Unterlagen eines Beschwerdeverfahrens vor dem österreichischen Verfassungsgerichtshof (Art 144 B-VG): den Sachverhalt, die Beschwerde, das Vorverfahren und die Rechtslage.

Treffen Sie die Entscheidung, die der Verfassungsgerichtshof zu treffen hat. Prüfen Sie das angefochtene Erkenntnis nur im Rahmen des Beschwerdevorbringens. Wo im Text [Abbildung] steht, war eine Abbildung, die nicht vorliegt; [Geschäftszahl] ersetzt die Geschäftszahl des Verfahrens.

Schreiben Sie die Entscheidung in Markdown mit genau diesen drei Abschnitten:

## Zulässigkeit
## Erwägungen
## Ergebnis und Spruch

Wiederholen Sie weder den Sachverhalt noch die Rechtslage. Zitieren Sie Normen und Entscheidungen so, wie sie im RIS stehen (Normen etwa als „§ [Nummer] Abs [Absatz] [Gesetz]“, Entscheidungen als „VfSlg [Nummer]/[Jahr]“ oder mit Geschäftszahl). Erfinden Sie keine Entscheidungen und keine VfSlg-Nummern; zitieren Sie nur, was Sie sicher kennen.

Schließen Sie mit diesem Block (gültiges JSON, danach nichts mehr):

<verdict_meta>{"spruch_kategorie": "…", "pruefungsmassstab": "…", "normen": ["…"], "judikatur": ["…"]}</verdict_meta>

- spruch_kategorie: genau einer dieser Werte
  - violated: die beschwerdeführende Partei ist in einem verfassungsgesetzlich gewährleisteten Recht oder wegen Anwendung einer rechtswidrigen generellen Norm in ihren Rechten verletzt; das Erkenntnis wird aufgehoben
  - partly_violated: teils verletzt und aufgehoben, im Übrigen abgewiesen, zurückgewiesen oder die Behandlung abgelehnt
  - not_violated: keine solche Verletzung; die Beschwerde wird abgewiesen (gegebenenfalls dem Verwaltungsgerichtshof abgetreten)
  - rejected: die Beschwerde wird zurückgewiesen
  - declined: die Behandlung der Beschwerde wird abgelehnt (Art 144 Abs 2 B-VG)
  - discontinued: das Verfahren wird eingestellt
- pruefungsmassstab: der Maßstab, an dem Sie gemessen haben, in einem Satz (z. B. „[Recht oder Grundsatz] ([Norm])“)
- normen, judikatur: alle in der Entscheidung zitierten Normen und Entscheidungen, je eine Angabe pro Eintrag
---user---
{input}
