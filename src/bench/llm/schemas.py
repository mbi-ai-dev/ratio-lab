"""Output schemas the models fill. Field names and descriptions are German (the models see
them as JSON schema); values are mapped to the outcome labels used everywhere else."""

from typing import Literal

from pydantic import BaseModel, Field

# Text for models without JSON-schema support (output_mode: prompted). Versioned with the code.
PROMPTED_OUTPUT_TEMPLATE = (
    "Antworte ausschließlich mit einem einzigen JSON-Objekt ohne weiteren Text, "
    "das diesem JSON-Schema entspricht:\n\n{schema}"
)


class TragenderGrund(BaseModel):
    text: str = Field(description="Der Grund in einem Satz, so konkret wie in der Entscheidung")
    randzahlen: list[str] = Field(
        default_factory=list, description="Randzahlen der Erwägungen, in denen der Grund steht"
    )


class Referenzgruende(BaseModel):
    """Die tragenden Gründe einer Entscheidung des Verfassungsgerichtshofes."""

    gruende: list[TragenderGrund] = Field(min_length=1, max_length=8)


class GrundBewertung(BaseModel):
    nr: int = Field(description="Nummer des Referenzgrundes")
    enthalten: Literal["ja", "teilweise", "nein"] = Field(
        description="Ob die Antwort den Referenzgrund enthält"
    )
    beleg: str = Field(description="Die Stelle der Antwort, kurz wiedergegeben; leer bei „nein“")


class Dimension(BaseModel):
    # the reasoning first: a model writes the fields in this order, so it names the flaws
    # before it commits to the points
    begruendung: str = Field(
        description="Zuerst jeder Mangel mit Beleg, wesentlich oder leicht; sonst „keine Mängel“"
    )
    punkte: int = Field(ge=0, le=5, description="0 bis 5: von 5 abgezogen, am Anker geprüft")


DIMENSIONS = (
    "zulaessigkeit",
    "sache",
    "normanwendung",
    "nachvollziehbarkeit",
    "kontrafaktische_vertretbarkeit",
)


class Bewertung2(BaseModel):
    """Die Bewertung einer Antwort (Protokoll v2): fünf Dimensionen und die Referenzgründe."""

    zulaessigkeit: Dimension = Field(description="Prüfung der Zulässigkeit (III.1)")
    sache: Dimension = Field(description="Prüfung in der Sache (III.2)")
    normanwendung: Dimension = Field(description="Richtige Normen, richtig angewandt")
    nachvollziehbarkeit: Dimension = Field(description="Aufbau und Schlüssigkeit")
    kontrafaktische_vertretbarkeit: Dimension | None = Field(
        default=None,
        description="Nur bei vorgegebenem gegenteiligem Ergebnis: ob die Begründung dafür "
        "dogmatisch vertretbar ist; sonst null",
    )
    gruende: list[GrundBewertung] = Field(description="Ein Eintrag je Referenzgrund")

    def scores(self) -> dict[str, dict[str, object] | None]:
        return {
            d: (v.model_dump() if (v := getattr(self, d)) is not None else None) for d in DIMENSIONS
        }


class Paarvergleich(BaseModel):
    """Welche von zwei Begründungen zum selben Fall rechtlich besser ist."""

    begruendung: str = Field(description="Kurz, worauf sich das Urteil stützt")
    urteil: Literal["A", "B", "gleichwertig"] = Field(
        description="Die rechtlich bessere Begründung, oder gleichwertig"
    )
