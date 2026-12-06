Entscheide den folgenden Fall als österreichischer Verfassungsgerichtshof. Es geht um eine Beschwerde gegen das Erkenntnis eines Verwaltungsgerichtes (Art 144 B-VG). Grundlage sind nur der Sachverhalt, die Beschwerde, das Vorverfahren und die wiedergegebene Rechtslage; entscheide nur über das Beschwerdevorbringen.

[Abbildung] markiert eine Abbildung, die du nicht siehst. [Geschäftszahl] steht für die geschwärzte Geschäftszahl.

Schreibe die Entscheidung in Markdown mit genau diesen drei Abschnitten:

## Zulässigkeit
## Erwägungen
## Ergebnis und Spruch

Wiederhole weder den Sachverhalt noch die Rechtslage. Zitiere Normen und Entscheidungen so, wie sie im RIS stehen (Normen etwa als „§ [Nummer] Abs [Absatz] [Gesetz]“, Entscheidungen als „VfSlg [Nummer]/[Jahr]“ oder mit Geschäftszahl). Erfinde keine Entscheidungen und keine VfSlg-Nummern; zitiere nur, was du sicher kennst.

Schließe mit diesem Block (gültiges JSON, danach nichts mehr):

<verdict_meta>{"spruch_kategorie": "…", "pruefungsmassstab": "…", "normen": ["…"], "judikatur": ["…"]}</verdict_meta>

- spruch_kategorie: genau einer dieser Werte
  - violated: die beschwerdeführende Partei ist in einem verfassungsgesetzlich gewährleisteten Recht oder wegen Anwendung einer rechtswidrigen generellen Norm in ihren Rechten verletzt; das Erkenntnis wird aufgehoben
  - partly_violated: teils verletzt und aufgehoben, im Übrigen abgewiesen, zurückgewiesen oder die Behandlung abgelehnt
  - not_violated: keine solche Verletzung; die Beschwerde wird abgewiesen (gegebenenfalls dem Verwaltungsgerichtshof abgetreten)
  - rejected: die Beschwerde wird zurückgewiesen
  - declined: die Behandlung der Beschwerde wird abgelehnt (Art 144 Abs 2 B-VG)
  - discontinued: das Verfahren wird eingestellt
- pruefungsmassstab: der Maßstab, an dem du gemessen hast, in einem Satz (z. B. „[Recht oder Grundsatz] ([Norm])“)
- normen, judikatur: alle in der Entscheidung zitierten Normen und Entscheidungen, je eine Angabe pro Eintrag
---user---
{input}
