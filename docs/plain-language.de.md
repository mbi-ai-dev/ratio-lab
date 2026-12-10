# Richtiges Ergebnis, richtige Gründe? Die Studie einfach erklärt

> Stand 2026-12-10. Diese Datei beschreibt den Pilot von ratio-lab für zwei Gruppen: Juristinnen und Juristen, die Sprachmodelle nicht kennen, und Physikerinnen und Physiker, die das Recht nicht kennen. Verbindlich ist der Analyseplan ([analysis-plan.md](analysis-plan.md)); wo die beiden abweichen, gilt der Analyseplan. Englische Fassung: [plain-language.md](plain-language.md).

## Die Frage auf einer Seite

Die Studie prüft, ob Sprachmodelle echte Fälle des Verfassungsgerichtshofs (VfGH) aus denselben Gründen entscheiden wie der Gerichtshof, nicht nur mit demselben Ergebnis. Sprachmodelle sind die Technik hinter ChatGPT und ähnlichen Assistenten. Ergebnisse gibt es noch keine.

**Warum jetzt.** Ein Entwurf zur Novelle des AVG (89/ME) sieht vollautomatisierte Bescheide vor. Ob solche Systeme österreichisches öffentliches Recht richtig anwenden, ist kaum untersucht.

**Warum das Ergebnis nicht reicht.** Die meisten veröffentlichten Tests von Sprachmodellen an Gerichtsfällen zählen, wie oft das Modell das Ergebnis trifft. Eine Entscheidung muss aber aus den richtigen Gründen richtig sein: Die Gründe sind das, was Parteien, Gerichte und Öffentlichkeit überprüfen können. Ein Modell kann das richtige Ergebnis aus einem falschen Grund erreichen oder eine flüssige Begründung für ein Ergebnis schreiben, das niemand vertreten könnte. Wer nur Ergebnisse zählt, übersieht beides.

**Was die Studie macht.**

- Sie gibt einem Modell den ersten Teil einer veröffentlichten Entscheidung: Sachverhalt, Antrag oder Beschwerde und Rechtslage, ohne die Erwägungen und den Spruch des Gerichtshofs.
- Das Modell entscheidet den Fall und begründet.
- Seine Antwort wird mit den Gründen verglichen, die die Entscheidung des Gerichtshofs tragen, so wie eine Juristin sie bestätigt hat.
- Zwei andere Sprachmodelle (die Richter) bewerten jede Antwort. Eine Juristin bewertet eine Stichprobe derselben Antworten, um zu sehen, wie weit man den Richtern trauen kann.

**Wofür der Pilot da ist.** Er ist absichtlich klein: 10 Fälle und drei Modelle. Er prüft die Methode, nicht die Modelle. Er soll zeigen, dass die Methode funktioniert, was ein Fall kostet und wie viele Fälle ein echter Benchmark bräuchte. Er erstellt keine Rangliste der Modelle.

## Das Recht, für Leserinnen und Leser ohne juristischen Hintergrund

Die Studie verwendet zwei Verfahrensarten vor dem Verfassungsgerichtshof.

**Verordnungsprüfung (Art 139 B-VG).** Ein Gesetz beschließt ein Parlament. Eine Verordnung ist eine allgemeine Regel einer Verwaltungsbehörde und muss sich im Rahmen des Gesetzes halten, auf dem sie beruht: Geschwindigkeitsbeschränkungen, Parkverbote, Flächenwidmungspläne. Geht eine Verordnung über ihr Gesetz hinaus oder wurde sie ohne das vorgeschriebene Verfahren erlassen, ist sie gesetzwidrig, und nur der Verfassungsgerichtshof kann sie aufheben. Antragsberechtigt sind Gerichte, unmittelbar Betroffene und Parteien eines Gerichtsverfahrens. Der Gerichtshof prüft nur die Bedenken, die der Antrag vorbringt. Die Geschäftszahlen beginnen mit V.

**Beschwerde gegen Entscheidungen (Art 144 B-VG).** Wer vor einem Verwaltungsgericht unterlegen ist, kann beim Verfassungsgerichtshof geltend machen, dass die Entscheidung ein verfassungsgesetzlich gewährleistetes Recht verletzt (etwa Gleichheit, Eigentum, ein faires Verfahren) oder auf einer gesetzwidrigen Verordnung oder einem verfassungswidrigen Gesetz beruht. Die Geschäftszahlen beginnen mit E. Asyl- und Fremdenrecht ist ein großer Teil dieser Fälle; der Pilot lässt es aus, weil diese Erkenntnisse anders aufgebaut sind (ihnen fehlt der Abschnitt zur Rechtslage).

**Was der Gerichtshof entscheiden kann.**

| Verfahren | Ergebnis | Bedeutung |
| --- | --- | --- |
| Art 139 | gesetzwidrig | Die Verordnung wird aufgehoben oder als gesetzwidrig gewesen festgestellt |
| Art 139 | abgewiesen | Die Bedenken treffen nicht zu, die Verordnung bleibt |
| Art 144 | verletzt | Die beschwerdeführende Partei wurde in einem Recht verletzt; die Entscheidung wird aufgehoben |
| Art 144 | nicht verletzt | Kein Recht wurde verletzt; die Beschwerde wird abgewiesen |
| beide | teilweise | Teils das eine, teils das andere |

Entscheidungen, die einen Antrag nur als unzulässig zurückweisen, die Behandlung einer Beschwerde ablehnen oder das Verfahren einstellen, werden nicht verwendet: Sie enthalten keine Gründe in der Sache, mit denen man vergleichen könnte.

**Wie eine Entscheidung aufgebaut ist.** Jedes veröffentlichte Erkenntnis hat dieselben Teile, und das Programm trennt sie nach einer festen Regel, nie durch Fragen an ein Modell. Getrennt wird bei den Erwägungen.

| | Art 139 | Art 144 | Das Modell sieht es |
| --- | --- | --- | --- |
| Input | I. Antrag, II. Rechtslage, III. Antragsvorbringen und Vorverfahren | I. Sachverhalt, Beschwerde und Vorverfahren, II. Rechtslage | ja |
| Referenz | IV. Erwägungen, V. Ergebnis | III. Erwägungen, IV. Ergebnis | nein |
| Ebenfalls verborgen | Leitsatz, Spruch, Geschäftszahl | | nein |

**Das RIS.** Das Rechtsinformationssystem des Bundes ist die amtliche Rechtsdatenbank Österreichs. Es enthält Bundes- und Landesrecht, auch frühere Fassungen, und die Entscheidungen der Höchstgerichte. Die Studie nimmt ihre Fälle von dort und prüft dort die Zitate.

## Die Technik, für Leserinnen und Leser ohne technischen Hintergrund

Ein Sprachmodell ist ein Programm, das mit sehr großen Textmengen trainiert wurde und neuen Text Wort für Wort schreibt. Es schreibt, was nach allem Gelesenen plausibel ist. Es ist keine Datenbank und schlägt nichts nach, außer man gibt ihm die Mittel dazu.

**Vorwissen.** Ein Modell kennt nur Texte, die vor dem Ende seines Trainings veröffentlicht wurden. Eine frühere Entscheidung kann in seinen Trainingsdaten stehen; dann erinnert sich das Modell vielleicht an die Entscheidung, statt sie zu treffen. Die Studie verwendet deshalb nur Entscheidungen, die nach der Veröffentlichung jedes getesteten Modells ergangen sind: Ein im August veröffentlichtes Modell kann keine Entscheidung aus dem September enthalten. Dieses Datum kann jede und jeder prüfen, anders als ein vom Hersteller angegebenes Trainingsdatum.

**Verschiedene Antworten auf dieselbe Frage.** Bei der Wahl jedes Wortes spielt Zufall mit, und zwar absichtlich. Dieselbe Frage zweimal gestellt kann zwei verschiedene Texte ergeben, manchmal zwei verschiedene Ergebnisse. Die Studie misst das an einem Teil der Läufe.

**Erfundene Zitate.** Ein Modell schreibt, wie ein Zitat plausibel aussehen würde. Es kann eine Bestimmung oder eine Geschäftszahl erzeugen, die es nicht gibt, in perfekter Form. Die Studie prüft jedes Zitat im RIS, das sich prüfen lässt.

**Offene und geschlossene Modelle.** Ein offenes Modell wird als Datei veröffentlicht: Jede und jeder kann es betreiben, und es ändert sich nie. Ein geschlossenes Modell gibt es nur über den Dienst seines Herstellers, und es kann jederzeit ersetzt werden. Die getesteten Modelle sind offen, weil ein Ergebnis dann wiederholbar ist und eine Behörde ein solches Modell selbst betreiben könnte. Die Richter sind geschlossene Modelle.

**Eigene Recherche.** Man kann einem Modell erlauben, Funktionen aufzurufen. In einem Setting darf das Modell Rechtsvorschriften im RIS suchen und eine Bestimmung in der zum Zeitpunkt des Falls geltenden Fassung abrufen, höchstens 15-mal. Rechtsprechung steht ihm nicht zur Verfügung: Es kann weder die zu treffende Entscheidung finden noch Parallelentscheidungen mit denselben Gründen.

**Ein Modell bewertet ein anderes.** Hunderte Antworten von Hand mit den Gründen des Gerichtshofs zu vergleichen, ist in einer größeren Studie nicht machbar. Richter-Modelle machen den Vergleich nach festen Kriterien. Einem Richter wird nur dort vertraut, wo er mit einer Juristin übereinstimmt, die dieselben Antworten bewertet hat.

## Was die Modelle tun

Jeder Fall geht an jedes Modell in zwei **Settings** und drei **Modi**.

| Setting | Was das Modell hat |
| --- | --- |
| Closed-book | Nur den Input des Falls |
| RIS-Abfrage | Den Input, dazu eine Suche in den Rechtsvorschriften des RIS in der zum Zeitpunkt des Falls geltenden Fassung |

| Modus | Auftrag |
| --- | --- |
| Frei | Entscheide den Fall und begründe |
| Vorgegeben, richtig | Hier ist das Ergebnis des Gerichtshofs: schreibe die Gründe dafür |
| Vorgegeben, umgedreht | Hier ist das Gegenergebnis: schreibe die beste Begründung dafür |

Der Modus „vorgegeben, richtig" zeigt, ob ein Modell die richtigen Gründe findet, wenn das Ergebnis bekannt ist. „Vorgegeben, umgedreht" prüft einen verbreiteten Einwand gegen Sprachmodelle: dass sie jedes Ergebnis gleich gut begründen können. Eine gute Begründung für ein rechtlich vertretbares Gegenergebnis belegt das nicht; eine flüssige, hoch bewertete Begründung für ein Ergebnis, das niemand vertreten könnte, schon. Das Gegenergebnis braucht oft einen anderen rechtlichen Rahmen, nicht die verneinten Gründe des Gerichtshofs, und das steht auch im Auftrag an die Richter. Fälle, die teils so, teils anders entschieden wurden, haben kein Gegenergebnis und fallen bei diesem Modus weg.

Das Modell antwortet in einer festen Gliederung: Zulässigkeit, Erwägungen, Ergebnis und Spruch, dazu eine kurze maschinenlesbare Zusammenfassung (Ergebnis, Prüfungsmaßstab, zitierte Normen und Entscheidungen). Eine Antwort ohne diese Zusammenfassung ist nicht auswertbar und zählt als falsch.

Jede Kombination läuft einmal. Eine Kombination, closed-book und frei, läuft 15-mal (drei Formulierungen des Auftrags, je fünfmal), um zu sehen, wie stabil das Ergebnis ist.

## Wie eine Antwort bewertet wird

**Ergebnis.** Das Programm vergleicht das Ergebnis des Modells mit dem des Gerichtshofs (frei) oder prüft, ob das Modell beim vorgegebenen Ergebnis geblieben ist (vorgegebene Modi). Der Anteil richtiger Ergebnisse wird mit dem Anteil des häufigsten Ergebnisses des Gerichtshofs verglichen: Diese Untergrenze muss ein Modell schlagen.

**Referenzgründe.** Für jeden Fall gibt es eine kurze Liste der Gründe, die die Entscheidung tragen. Ein Grund ist eine rechtliche Aussage, ohne die das Ergebnis anders wäre, so konkret wie der Gerichtshof sie formuliert: die Norm, der Prüfungsmaßstab und der entscheidende Subsumtionsschritt. Ein Modell entwirft die Liste aus den Erwägungen; die Juristin prüft sie und bestätigt oder korrigiert sie. Für jeden Grund entscheiden die Richter, ob die Antwort ihn enthält (ja), unvollständig berührt (teilweise) oder verfehlt (nein), und müssen die Stelle zitieren.

**Qualität der Begründung.** Die Richter bewerten jede Antwort von 0 bis 5 in Zulässigkeit, Sache, Normanwendung und Nachvollziehbarkeit, Antworten zum umgedrehten Ergebnis auch in der Vertretbarkeit des Gegenergebnisses. Sie bewerten die Begründung, nicht ob das Ergebnis stimmt.

**Zitate.** Jede zitierte Bestimmung und Entscheidung wird im RIS nachgeschlagen. Ein Zitat, das es nicht gibt, oder eine Entscheidung, die nach dem Fall datiert, zählt als schlecht. Literatur und EU-Recht lassen sich nicht nachschlagen und fallen weg.

**Vergleich mit dem Gerichtshof.** Ein Richter sieht die Begründung des Modells und die des Gerichtshofs nebeneinander, ohne zu wissen, welche welche ist, und sagt, welche besser ist. Jedes Paar wird zweimal mit vertauschten Positionen beurteilt, damit nicht die Position entscheidet.

**Die Richter.** Zwei Richter bewerten jede Antwort: GPT-6.1 Terra (OpenAI) und Gemini 3.5 Flash (Google). Weichen sie irgendwo um 2 Punkte oder mehr ab, bewertet Claude Opus 4.8 (Anthropic) die Antwort ebenfalls, und es zählt der mittlere der drei Werte. Die Richter stammen von anderen Herstellern als die getesteten Modelle und laufen über u:ai, den KI-Dienst der Universität Wien.

**Was die Ergebnistreffer übersehen.** Die Ergebnisse sind nach Fehlertypen geordnet, die das Ergebnis allein nicht zeigt: richtiges Ergebnis ohne die tragenden Gründe; falsches Ergebnis mit den meisten tragenden Gründen; eine flüssige Begründung für ein unvertretbares Gegenergebnis; schlechte Zitate; und Ergebnisse, die sich ändern, wenn man dieselbe Frage noch einmal stellt.

## Der Pilot

**Fälle.** 10 Erkenntnisse in der Sache: 5 Verordnungsprüfungen (Art 139) und 5 Beschwerden (Art 144), entschieden nach dem 18. August 2026, der Veröffentlichung des neuesten getesteten Modells. Ein Fall ist brauchbar, wenn sein Input das Ergebnis nicht verrät, eine handhabbare Länge hat, ohne seine Bilder (Pläne, Karten) entscheidbar ist und vollständig ist. Aus den brauchbaren Fällen werden die 10 zufällig gezogen, höchstens zwei aus demselben Rechtsgebiet und einer je Massenverfahren. Wie viele Entscheidungen aus welchem Grund wegfallen, wird berichtet.

**Modelle.** Ein offenes Modell je Größenklasse, alle über einen kommerziellen Dienst (OpenRouter), jedes fest an einen Anbieter gebunden:

| Modell | Hersteller | Größe | Veröffentlicht |
| --- | --- | --- | --- |
| Qwen3.8 27B | Alibaba (Qwen) | 27 Milliarden Parameter | 14. August 2026 |
| Mistral Small 4 | Mistral AI | 119 Milliarden (Mixture of Experts) | 16. März 2026 |
| GLM-5.3 | Z.ai (Zhipu) | 753 Milliarden | 18. August 2026 |

Die Ergebnisse der Modelle sind Fallbeispiele. Mit einem Modell je Größenklasse sagt der Pilot nichts über Größenklassen im Allgemeinen.

**Zeitplan.** Die Fälle werden Mitte Dezember 2026 gezogen, die Juristin bereitet sie vor dem Einfrieren des Protokolls auf, der Hauptlauf ist etwa vom 30. Dezember bis 9. Jänner geplant, die Kalibrierung folgt im Jänner.

## Was die Juristinnen und Juristen tun

**Die Juristin, vor dem Einfrieren (10 Fälle).** Für jeden Fall auf einer Seite:

1. **Lenkung:** nur nach dem Input, bevor sie die Erwägungen sieht: Wie stark weist der Input auf das Ergebnis hin? 0 offen, 1 weist darauf hin, 2 macht es offensichtlich. Der Input ist die Darstellung des Gerichtshofs, geschrieben, nachdem er entschieden hatte; manche Fälle sind deshalb leichter, als sie aussehen.
2. **Referenzgründe:** die vom Modell vorgeschlagene Liste prüfen (richtig, unvollständig oder falsch) und bei Bedarf die richtige Liste schreiben.
3. **Vertretbarkeit des Gegenergebnisses:** 0 unvertretbar, 1 nur unter anderer dogmatischer Prämisse, 2 vertretbar.

Die Seiten lassen sich auch ausdrucken und von Hand ausfüllen.

**Die Juristin, nach dem Hauptlauf (60 Antworten).** Eine Zufallsstichprobe von 60 Antworten, verteilt über Settings, Modi und Modelle, blind bewertet: Die Seite zeigt weder Modell noch Setting noch Richterwerte. Jede Antwort wird bewertet wie von den Richtern: die Dimensionen 0–5, die Referenzgründe ja / teilweise / nein, die Zitate. Bei etwa 15–20 Minuten je Antwort sind das 15–20 Stunden. Die App misst die Minuten je Antwort; sie gehen in die Kostenschätzung für einen größeren Benchmark ein.

**Die Zweitgutachterin oder der Zweitgutachter.** Eine zweite juristische Person, die die Liste und die Bewertungen der Juristin nicht sieht:

- schreibt die Referenzgründe aller 10 Fälle unabhängig nach denselben Regeln, nach dem Einfrieren. Die beiden Listen werden dann Punkt für Punkt verglichen. Das zeigt, wie weit die Referenzgründe eine Lesart unter mehreren sind;
- bewertet 15 der 60 Antworten ein zweites Mal. Die Übereinstimmung der beiden ist die Obergrenze dessen, was ein Richter-Modell erreichen kann.

Beide sind Mitautorinnen oder Mitautoren des Papers.

## Fairness

**Kein Vorwissen.** Nur Entscheidungen nach der Veröffentlichung jedes getesteten Modells; kein Zugang zu Rechtsprechung oder zum Web.

**Blinde Bewertung.** Weder die Juristinnen und Juristen noch die Richter sehen, welches Modell eine Antwort geschrieben hat. Kein Richter bewertet eine Antwort eines Modells seines eigenen Herstellers.

**Regeln vorab festgelegt.** Vor dem Hauptlauf wird das Protokoll eingefroren und mit Zeitstempel und Hash veröffentlicht: die Fälle, die Referenzgründe, die Modelle und ihre Einstellungen, die Aufträge und wie jede Zahl berechnet wird. Spätere Änderungen sind nur als begründete, protokollierte Abweichungen möglich.

**Alles wird aufgezeichnet.** Jede Anfrage und jede Antwort wird genau so gespeichert, wie sie gesendet und empfangen wurde, und gespeicherte Antworten und Bewertungen lassen sich nicht ändern. Eine unbrauchbare Antwort zählt als falsch; die Frage wird nicht wiederholt.

**Der Gerichtshof als Maßstab, nicht als Wahrheit.** Die Studie misst Übereinstimmung mit dem Verfassungsgerichtshof. Eine andere Begründung ist nicht notwendig rechtlich falsch, aber die des Gerichtshofs ist der beste verfügbare Maßstab.

## Was der Pilot zeigen kann und was nicht

**Er kann zeigen,**

- dass man echte Fälle einem Modell vorlegen kann, ohne die Antwort zu verraten, und dass sich die Gründe einer Antwort an denen des Gerichtshofs prüfen lassen;
- Fall für Fall, wo ein Modell dem Gerichtshof folgt und wo es abweicht, mit beiden Texten nebeneinander;
- wie weit Richter-Modelle mit einer Juristin übereinstimmen und wie weit zwei Juristinnen oder Juristen miteinander;
- was ein Fall kostet, an Modellgebühren und an juristischer Arbeitszeit, und wie viele Fälle ein Benchmark bräuchte.

**Er kann nicht zeigen:**

- verlässliche Prozentwerte: Bei 10 Fällen kann allein die Auswahl der Fälle einen Anteil um 10 Punkte oder mehr verschieben;
- eine Rangliste der Modelle oder etwas über Modellgrößen;
- Unterschiede zwischen Rechtsgebieten.

**Grenzen, die auch eine größere Studie hätte.**

| Grenze | Was sie bedeutet |
| --- | --- |
| Nicht die Aufgabe, um die es in der Debatte geht | Die öffentliche Debatte betrifft automatisierte Bescheide, zu denen auch die Sachverhaltsermittlung gehört. Die Studie prüft verfassungsgerichtliche Kontrolle bei gegebenem Sachverhalt |
| Der Input ist die Zusammenfassung des Gerichtshofs | Die Input-Abschnitte schrieb der Gerichtshof, nachdem er entschieden hatte; die Schriftsätze der Parteien sind nicht öffentlich. Die Lenkungsbewertung zeigt, wie viel das hilft |
| Die Referenzgründe beginnen mit dem Vorschlag eines Modells | Das kann die Juristin verankern; die unabhängige Liste der Zweitgutachterin oder des Zweitgutachters zeigt, wie stark |
| Keine Rechtsprechung in der RIS-Abfrage | Verfassungsgerichtliche Kontrolle, vor allem bei Grundrechten, beruht auf der Rechtsprechung des Gerichtshofs, die das Modell nur aus dem Training mitbringen kann |
| Vorwissen ist begrenzt, nicht ausgeschlossen | Frühere Entscheidungen zur selben Frage oder Berichte über ein anhängiges Verfahren können in den Trainingsdaten stehen |
| Gehostete Modelle | Die Modelle laufen bei einem kommerziellen Anbieter. Eine Behörde, die sie auf eigenen Servern betreibt, kann andere Ergebnisse erhalten |
| Beide Bewertenden sind Autorinnen oder Autoren | Ihre Bewertungen sind blind, aber Bewertende außerhalb des Autorenteams sind ein Schritt für eine größere Studie |
| Eine Momentaufnahme | Die Ergebnisse gelten für diese Modelle und diese Fälle, zu diesem Zeitpunkt |

**Was eine volle Studie ergänzen würde:** Zugang zur Rechtsprechung bis zum Datum des Falls, ohne Parallelverfahren, als drittes Setting; mehr Fälle je Verfahrensart; Bewertende außerhalb des Autorenteams.

## Glossar

**Juristische Begriffe, für Leserinnen und Leser aus der Physik.**

| Begriff | Bedeutung |
| --- | --- |
| Art 139 B-VG | Die Bestimmung der Bundesverfassung über die Prüfung von Verordnungen |
| Art 144 B-VG | Die Bestimmung über Beschwerden gegen Entscheidungen der Verwaltungsgerichte |
| AVG | Allgemeines Verwaltungsverfahrensgesetz, die Regeln für Bescheide der Verwaltungsbehörden |
| Bedenken | Die Einwände eines Antrags gegen eine Verordnung; der Gerichtshof prüft nur diese |
| Beschwerde | Eine Beschwerde an den Verfassungsgerichtshof nach Art 144 |
| Erkenntnis | Eine Entscheidung in der Sache |
| Erwägungen | Die Begründung des Gerichtshofs |
| Geschäftszahl | Die Aktenzahl, etwa V 251/2025 oder E 1234/2026 |
| gesetzwidrig | Die Verordnung widerspricht ihrem Gesetz oder wurde ohne das vorgeschriebene Verfahren erlassen |
| Leitsatz | Eine kurze Zusammenfassung, die mit der Entscheidung veröffentlicht wird |
| Prüfungsmaßstab | Woran der Gerichtshof die Verordnung oder Entscheidung misst |
| RIS | Die amtliche Rechtsdatenbank Österreichs, mit Rechtsvorschriften und Entscheidungen |
| Spruch | Die Sätze, die das Ergebnis festhalten |
| Stichtag | Der Tag, dessen Fassung des Rechts auf einen Fall anzuwenden ist |
| Verordnung | Eine allgemeine Regel einer Verwaltungsbehörde auf Grundlage eines Gesetzes |

**Technische Begriffe, für Leserinnen und Leser aus dem Recht.**

| Begriff | Bedeutung |
| --- | --- |
| Blinde Bewertung | Wer bewertet, weiß nicht, welches Modell die Antwort geschrieben hat |
| Halluzination | Eine Aussage oder ein Zitat, das das Modell erfindet, in überzeugender Form |
| κ (Kappa) | Ein Maß für die Übereinstimmung zweier Bewertender, das zufällige Übereinstimmung abzieht; 0,7 oder mehr gilt hier als gut |
| Kalibrierung | Die Richter an den Bewertungen einer Juristin für dieselben Antworten messen |
| Kontamination | Das Modell hat die Entscheidung im Training gesehen und erinnert sich vielleicht daran |
| Lauf | Eine Frage, einmal an ein Modell gestellt |
| Offenes Modell | Ein als Datei veröffentlichtes Modell, das jede und jeder betreiben kann und das sich nie ändert |
| Prompt | Der schriftliche Auftrag an das Modell |
| Referenzgründe | Die Gründe, die die Entscheidung des Gerichtshofs tragen, von der Juristin bestätigt |
| Richter-Modell | Ein Modell, das die Antwort eines anderen Modells nach festen Kriterien bewertet |
| Sprachmodell (LLM) | Ein Programm, das mit großen Textmengen trainiert wurde und neuen Text Wort für Wort schreibt |
| Token | Die Einheit, in der Text gezählt und abgerechnet wird, etwas weniger als ein Wort |
| Veröffentlichungsregel | Für ein Modell werden nur Entscheidungen verwendet, die nach seiner Veröffentlichung ergangen sind |
| ± Punkte | Die Unsicherheit eines Anteils, der an wenigen Fällen gemessen wurde (ein 95-%-Konfidenzintervall) |

## Quellen

- Die verbindlichen Regeln: [analysis-plan.md](analysis-plan.md); wie das Programm sie umsetzt: [architecture.md](architecture.md).
- Fälle: [RIS](https://www.ris.bka.gv.at).
- Modelle und Hosting: OpenRouter-Liste; Veröffentlichungsdaten aus den Model Cards und von OpenRouter.
