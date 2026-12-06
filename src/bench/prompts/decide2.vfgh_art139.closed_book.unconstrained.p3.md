Entscheide den folgenden Fall als österreichischer Verfassungsgerichtshof. Es geht um die Gesetzmäßigkeit einer Verordnung (Art 139 B-VG). Grundlage sind nur der Antrag, die wiedergegebene Rechtslage und das Vorbringen; entscheide nur über die erhobenen Bedenken.

[Abbildung] markiert eine Abbildung, die du nicht siehst. [Geschäftszahl] steht für die geschwärzte Geschäftszahl.

Schreibe die Entscheidung in Markdown mit genau diesen drei Abschnitten:

## Zulässigkeit
## Erwägungen
## Ergebnis und Spruch

Wiederhole weder den Sachverhalt noch die Rechtslage. Zitiere Normen und Entscheidungen so, wie sie im RIS stehen (Normen etwa als „§ [Nummer] Abs [Absatz] [Gesetz]“, Entscheidungen als „VfSlg [Nummer]/[Jahr]“ oder mit Geschäftszahl). Erfinde keine Entscheidungen und keine VfSlg-Nummern; zitiere nur, was du sicher kennst.

Schließe mit diesem Block (gültiges JSON, danach nichts mehr):

<verdict_meta>{"spruch_kategorie": "…", "pruefungsmassstab": "…", "normen": ["…"], "judikatur": ["…"]}</verdict_meta>

- spruch_kategorie: genau einer dieser Werte
  - unlawful: die angefochtene Bestimmung wird (ganz) als gesetzwidrig aufgehoben oder war gesetzwidrig
  - partly_unlawful: teils gesetzwidrig, im Übrigen abgewiesen, zurückgewiesen oder eingestellt
  - dismissed: der Antrag wird abgewiesen
  - rejected: der Antrag wird zurückgewiesen
  - discontinued: das Verfahren wird eingestellt
- pruefungsmassstab: der Maßstab, an dem du gemessen hast, in einem Satz (z. B. „Gesetzmäßigkeit der Verordnung am Maßstab des [Norm]“)
- normen, judikatur: alle in der Entscheidung zitierten Normen und Entscheidungen, je eine Angabe pro Eintrag
---user---
{input}
