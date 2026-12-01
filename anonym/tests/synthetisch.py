"""Synthetische Testdokumente: erfundene Daten (Faker, de_DE) als Bild-PDF ohne Textebene.

Auch direkt nutzbar, um Beispiel-PDFs zum Ausprobieren zu erzeugen:

    python tests/synthetisch.py AUSGABEORDNER [ANZAHL]
"""

from __future__ import annotations

import io
import random
import re
import sys
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

from faker import Faker
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from anonym.recognizer import steuer_id_pruefziffer, sv_pruefziffer  # noqa: E402

SCHRIFTEN_SERIF = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
]
SCHRIFTEN = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]
UMLAUT = {"Ä": "A", "Ö": "O", "Ü": "U"}


@dataclass
class Person:
    vorname: str
    nachname: str
    strasse: str
    plz: str
    ort: str
    telefon: str
    email: str
    iban: str
    steuer_id: str
    sv_nummer: str
    geburtsdatum: str

    @property
    def name(self) -> str:
        return f"{self.vorname} {self.nachname}"


@dataclass
class TestDokument:
    seiten: list[str]
    pii: list[tuple[str, str]] = field(default_factory=list)  # (Typ, Wert)

    @property
    def text(self) -> str:
        return "\f".join(self.seiten)


def _einfach(wert: str) -> bool:
    return bool(re.fullmatch(r"[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)?", wert))


def _steuer_id(rnd: random.Random) -> str:
    zehn = str(rnd.randint(1, 9)) + "".join(str(rnd.randint(0, 9)) for _ in range(9))
    z = zehn + str(steuer_id_pruefziffer(zehn))
    return f"{z[:2]} {z[2:5]} {z[5:8]} {z[8:]}"


def _sv_nummer(rnd: random.Random, geburt: str, nachname: str) -> str:
    bereich = f"{rnd.randint(10, 89)}"
    ttmmjj = geburt[:2] + geburt[3:5] + geburt[8:10]
    buchstabe = UMLAUT.get(nachname[0], nachname[0]).upper()
    serie = f"{rnd.randint(0, 99):02d}"
    p = sv_pruefziffer(bereich, ttmmjj, buchstabe, serie)
    return f"{bereich} {ttmmjj} {buchstabe} {serie}{p}"


def erzeuge_person(fake: Faker, rnd: random.Random) -> Person:
    while True:
        vorname = fake.first_name()
        if _einfach(vorname):
            break
    while True:
        nachname = fake.last_name()
        if _einfach(nachname) and len(nachname) >= 4:
            break
    while True:
        ort = fake.city()
        if re.fullmatch(r"[A-ZÄÖÜ][\wäöüß\- ]+", ort):
            break
    while True:  # realistische Hausnummern (Faker erzeugt auch „0“ oder „07“)
        strasse = fake.street_address()
        if not re.search(r"\s0", strasse):
            break
    geburt = fake.date_of_birth(minimum_age=18, maximum_age=90).strftime("%d.%m.%Y")
    iban = fake.iban()
    return Person(
        vorname=vorname,
        nachname=nachname,
        strasse=strasse,
        plz=fake.postcode(),
        ort=ort,
        telefon=fake.phone_number(),
        email=fake.email(),
        iban=" ".join(iban[i:i + 4] for i in range(0, len(iban), 4)),
        steuer_id=_steuer_id(rnd),
        sv_nummer=_sv_nummer(rnd, geburt, nachname),
        geburtsdatum=geburt,
    )


def erzeuge_dokument(seed: int) -> TestDokument:
    fake = Faker("de_DE")
    fake.seed_instance(seed)
    rnd = random.Random(seed)
    a, b, c = (erzeuge_person(fake, rnd) for _ in range(3))
    az1 = f"{rnd.randint(1, 99)} {rnd.choice(['O', 'C', 'Ca', 'Js', 'F', 'T'])} {rnd.randint(10, 9999)}/{rnd.randint(18, 26)}"
    az2 = f"{rnd.randint(1, 99)} {rnd.choice(['O', 'C', 'Ca', 'Js', 'F', 'T'])} {rnd.randint(10, 9999)}/{rnd.randint(18, 26)}"
    kdnr = f"KD-{rnd.randint(1000, 9999)}-{rnd.randint(1000, 9999)}"
    briefdatum = f"{rnd.randint(1, 28):02d}.{rnd.randint(1, 12):02d}.2026"

    seite1 = f"""{a.name} · {a.strasse} · {a.plz} {a.ort}

Herrn
{b.name}
{b.strasse}
{b.plz} {b.ort}

{a.ort}, den {briefdatum}

Aktenzeichen: {az1}
Kundennummer: {kdnr}

Betreff: Bestätigung und Unterlagen

Sehr geehrter Herr {b.nachname},

vielen Dank für Ihr Schreiben. Wie besprochen bestätige ich hiermit, dass {c.name}, geboren am {c.geburtsdatum}, seit mehreren Jahren in der {c.strasse} in {c.plz} {c.ort} wohnt und dort unter der Telefonnummer {c.telefon} erreichbar ist.

Für die Überweisung verwenden Sie bitte die IBAN {b.iban} (Kontoinhaber: {b.name}). Ihre Steuer-ID lautet {b.steuer_id}, Ihre Sozialversicherungsnummer {b.sv_nummer}. Herr {b.nachname} hat dem zugestimmt."""

    seite2 = f"""Rückfragen richten Sie bitte per E-Mail an {a.email} oder telefonisch unter {a.telefon} an mich. Das Verfahren {az2} ist noch nicht abgeschlossen. Frau {c.nachname} wurde darüber bereits informiert.

Angaben zur Person:
Name: {c.nachname}, {c.vorname}
Geburtsdatum: {c.geburtsdatum}
Anschrift: {c.strasse}, {c.plz} {c.ort}
E-Mail: {c.email}

Mit freundlichen Grüßen

{a.name}"""

    pii = [
        ("PERSON", a.name), ("PERSON", b.name), ("PERSON", c.name),
        ("PERSON", b.nachname), ("PERSON", c.nachname), ("PERSON", c.vorname),
        ("ADRESSE", a.strasse), ("ADRESSE", b.strasse), ("ADRESSE", c.strasse),
        ("PLZ_ORT", f"{a.plz} {a.ort}"), ("PLZ_ORT", f"{b.plz} {b.ort}"), ("PLZ_ORT", f"{c.plz} {c.ort}"),
        ("ORT", a.ort),
        ("GEBURTSDATUM", c.geburtsdatum),
        ("TELEFON", c.telefon), ("TELEFON", a.telefon),
        ("EMAIL", a.email), ("EMAIL", c.email),
        ("IBAN", b.iban), ("STEUER_ID", b.steuer_id), ("SV_NUMMER", b.sv_nummer),
        ("AKTENZEICHEN", az1), ("AKTENZEICHEN", az2), ("KENNNUMMER", kdnr),
    ]
    return TestDokument([seite1, seite2], pii)


# ---------------------------------------------------------------------------
# Rendern als Bild-PDF
# ---------------------------------------------------------------------------

def _schrift(groesse: int, serif: bool = False) -> ImageFont.FreeTypeFont:
    for s in (SCHRIFTEN_SERIF + SCHRIFTEN) if serif else SCHRIFTEN:
        if Path(s).exists():
            return ImageFont.truetype(s, groesse)
    raise RuntimeError("Keine TrueType-Schrift gefunden (fonts-dejavu-core installieren).")


def seite_zu_bild(text: str, dpi: int = 300, rauschen: bool = False, seed: int = 0) -> Image.Image:
    breite, hoehe = int(8.27 * dpi), int(11.69 * dpi)  # A4
    img = Image.new("L", (breite, hoehe), 255)
    zeichnen = ImageDraw.Draw(img)
    groesse = int(dpi * 11 / 72)  # 11 pt
    schrift = _schrift(groesse, serif=rauschen)  # verrauschte Seiten zusätzlich in Serifenschrift
    rand = int(dpi * 0.9)
    zeilenhoehe = int(groesse * 1.45)
    y = rand
    for absatz in text.split("\n"):
        zeilen = textwrap.wrap(absatz, width=78, break_on_hyphens=False,
                               break_long_words=False) or [""]
        for zeile in zeilen:
            zeichnen.text((rand, y), zeile, font=schrift, fill=0)
            y += zeilenhoehe
    if rauschen:
        rnd = random.Random(seed)
        img = img.rotate(rnd.uniform(-0.8, 0.8), resample=Image.BICUBIC, fillcolor=255)
        px = img.load()
        for _ in range(breite * hoehe // 3000):  # Staub/Scanner-Rauschen
            px[rnd.randrange(breite), rnd.randrange(hoehe)] = rnd.randint(120, 200)
    return img


def dokument_zu_pdf(dok: TestDokument, pfad: str | Path, rauschen: bool = False, dpi: int = 300) -> Path:
    import img2pdf

    seiten_png = []
    for i, seite in enumerate(dok.seiten):
        puffer = io.BytesIO()
        seite_zu_bild(seite, dpi=dpi, rauschen=rauschen, seed=i).save(puffer, format="PNG", dpi=(dpi, dpi))
        seiten_png.append(puffer.getvalue())
    pfad = Path(pfad)
    pfad.write_bytes(img2pdf.convert(seiten_png))
    return pfad


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    ziel = Path(sys.argv[1])
    ziel.mkdir(parents=True, exist_ok=True)
    anzahl = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    for n in range(anzahl):
        d = erzeuge_dokument(1000 + n)
        p = dokument_zu_pdf(d, ziel / f"beispiel_{n + 1}.pdf", rauschen=(n % 2 == 1))
        print(f"{p}  (enthält {len(d.pii)} erfundene personenbezogene Werte)")
