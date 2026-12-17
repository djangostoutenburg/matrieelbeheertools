"""Datamodel voor het materieelbeheersysteem."""
import secrets
from datetime import date, datetime

from flask_login import UserMixin
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def nu():
    return datetime.now().replace(microsecond=0)


def add_months(d: date, months: int) -> date:
    """Tel een aantal maanden bij een datum op (dag wordt afgekapt op maandeinde)."""
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    dagen = [31, 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28,
             31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, dagen))


# --------------------------------------------------------------------------- #
# Keuzelijsten
# --------------------------------------------------------------------------- #

ROLLEN = {
    "beheerder": "Beheerder",
    "magazijn": "Magazijn / werkvoorbereiding",
    "medewerker": "Medewerker buitendienst",
    "lezer": "Alleen inzien",
}

STATUSSEN = {
    "beschikbaar": "Beschikbaar",
    "uitgegeven": "Uitgegeven",
    "gereserveerd": "Gereserveerd",
    "onderhoud": "In onderhoud",
    "defect": "Defect",
    "vermist": "Vermist",
    "afgeschreven": "Afgeschreven",
}

LOCATIE_TYPES = {
    "werf": "Gemeentewerf",
    "depot": "Depot / bedrijfsterrein",
    "magazijn": "Magazijn",
    "bouwplaats": "Bouwplaats / project",
    "voertuig": "Voertuig / bus",
    "extern": "Externe locatie",
}

RELATIE_TYPES = {
    "onderaannemer": "Onderaannemer",
    "opdrachtgever": "Opdrachtgever",
    "gemeente": "Gemeente / overheid",
    "verhuurder": "Verhuurder",
    "leverancier": "Leverancier / dealer",
    "werkplaats": "Werkplaats / keuringsinstantie",
    "overig": "Overig",
}

EIGENDOM = {
    "eigen": "Eigendom",
    "huur": "Huur",
    "lease": "Lease",
    "bruikleen": "Bruikleen",
}

ONDERHOUD_SOORTEN = {
    "keuring": "Keuring",
    "onderhoud": "Periodiek onderhoud",
    "reparatie": "Reparatie",
    "inspectie": "Visuele inspectie",
}

KEURING_RESULTATEN = {
    "goedgekeurd": "Goedgekeurd",
    "afgekeurd": "Afgekeurd",
    "voorwaardelijk": "Goedgekeurd onder voorwaarden",
}

MELDING_ERNST = {
    "laag": "Laag - kan blijven werken",
    "middel": "Middel - beperkt inzetbaar",
    "hoog": "Hoog - niet gebruiken",
}

MELDING_STATUS = {
    "open": "Open",
    "behandeling": "In behandeling",
    "afgehandeld": "Afgehandeld",
}

CONDITIES = {
    "goed": "Goed",
    "vuil": "Vuil / moet gereinigd",
    "beschadigd": "Beschadigd",
    "incompleet": "Incompleet",
}


# --------------------------------------------------------------------------- #
# Stamgegevens
# --------------------------------------------------------------------------- #

class Gebruiker(UserMixin, db.Model):
    __tablename__ = "gebruiker"
    id = db.Column(db.Integer, primary_key=True)
    naam = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    telefoon = db.Column(db.String(40))
    personeelsnummer = db.Column(db.String(40))
    functie = db.Column(db.String(80))
    wachtwoord_hash = db.Column(db.String(256), nullable=False)
    rol = db.Column(db.String(20), nullable=False, default="medewerker")
    actief = db.Column(db.Boolean, nullable=False, default=True)
    standaard_locatie_id = db.Column(db.Integer, db.ForeignKey("locatie.id"))
    laatst_ingelogd = db.Column(db.DateTime)
    aangemaakt_op = db.Column(db.DateTime, default=nu)

    standaard_locatie = db.relationship("Locatie")

    def set_wachtwoord(self, wachtwoord: str):
        self.wachtwoord_hash = generate_password_hash(wachtwoord)

    def check_wachtwoord(self, wachtwoord: str) -> bool:
        return check_password_hash(self.wachtwoord_hash, wachtwoord)

    @property
    def is_active(self):
        return self.actief

    @property
    def rol_label(self):
        return ROLLEN.get(self.rol, self.rol)

    def mag(self, *rollen) -> bool:
        return self.rol in rollen

    @property
    def kan_beheren(self):
        return self.rol in ("beheerder", "magazijn")

    @property
    def kan_muteren(self):
        return self.rol in ("beheerder", "magazijn", "medewerker")

    def __str__(self):
        return self.naam


class Locatie(db.Model):
    __tablename__ = "locatie"
    id = db.Column(db.Integer, primary_key=True)
    naam = db.Column(db.String(120), nullable=False)
    type = db.Column(db.String(20), nullable=False, default="werf")
    adres = db.Column(db.String(200))
    postcode = db.Column(db.String(10))
    plaats = db.Column(db.String(80))
    contactpersoon = db.Column(db.String(120))
    telefoon = db.Column(db.String(40))
    opmerkingen = db.Column(db.Text)
    actief = db.Column(db.Boolean, nullable=False, default=True)

    @property
    def type_label(self):
        return LOCATIE_TYPES.get(self.type, self.type)

    def __str__(self):
        return self.naam


class Categorie(db.Model):
    __tablename__ = "categorie"
    id = db.Column(db.Integer, primary_key=True)
    naam = db.Column(db.String(120), nullable=False, unique=True)
    omschrijving = db.Column(db.String(255))
    keuring_verplicht = db.Column(db.Boolean, default=False)
    keuring_interval_maanden = db.Column(db.Integer)
    onderhoud_interval_maanden = db.Column(db.Integer)

    def __str__(self):
        return self.naam


class Relatie(db.Model):
    """Externe partij: onderaannemer, opdrachtgever, verhuurder, gemeente, ..."""
    __tablename__ = "relatie"
    id = db.Column(db.Integer, primary_key=True)
    naam = db.Column(db.String(160), nullable=False)
    type = db.Column(db.String(20), nullable=False, default="overig")
    contactpersoon = db.Column(db.String(120))
    email = db.Column(db.String(160))
    telefoon = db.Column(db.String(40))
    adres = db.Column(db.String(200))
    plaats = db.Column(db.String(80))
    kvk = db.Column(db.String(20))
    opmerkingen = db.Column(db.Text)
    actief = db.Column(db.Boolean, nullable=False, default=True)

    @property
    def type_label(self):
        return RELATIE_TYPES.get(self.type, self.type)

    def __str__(self):
        return self.naam


class Project(db.Model):
    """Werk / bestek / onderhoudsbestek waarop materieel wordt ingezet."""
    __tablename__ = "project"
    id = db.Column(db.Integer, primary_key=True)
    nummer = db.Column(db.String(40), nullable=False, unique=True)
    naam = db.Column(db.String(160), nullable=False)
    opdrachtgever_id = db.Column(db.Integer, db.ForeignKey("relatie.id"))
    werklocatie = db.Column(db.String(200))
    startdatum = db.Column(db.Date)
    einddatum = db.Column(db.Date)
    actief = db.Column(db.Boolean, nullable=False, default=True)
    opmerkingen = db.Column(db.Text)

    opdrachtgever = db.relationship("Relatie")

    def __str__(self):
        return f"{self.nummer} - {self.naam}"


# --------------------------------------------------------------------------- #
# Materieel
# --------------------------------------------------------------------------- #

class Materieel(db.Model):
    __tablename__ = "materieel"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), nullable=False, unique=True, index=True)
    qr_token = db.Column(db.String(32), nullable=False, unique=True, index=True,
                         default=lambda: secrets.token_urlsafe(9))
    naam = db.Column(db.String(160), nullable=False)
    categorie_id = db.Column(db.Integer, db.ForeignKey("categorie.id"))
    merk = db.Column(db.String(80))
    model = db.Column(db.String(80))
    serienummer = db.Column(db.String(80), index=True)
    kenteken = db.Column(db.String(20))
    bouwjaar = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False, default="beschikbaar", index=True)

    thuislocatie_id = db.Column(db.Integer, db.ForeignKey("locatie.id"))
    huidige_locatie_id = db.Column(db.Integer, db.ForeignKey("locatie.id"))

    eigendom = db.Column(db.String(20), nullable=False, default="eigen")
    leverancier_id = db.Column(db.Integer, db.ForeignKey("relatie.id"))
    aankoopdatum = db.Column(db.Date)
    aankoopwaarde = db.Column(db.Numeric(12, 2))
    huurprijs_per_dag = db.Column(db.Numeric(10, 2))
    garantie_tot = db.Column(db.Date)

    keuring_verplicht = db.Column(db.Boolean, nullable=False, default=False)
    keuring_interval_maanden = db.Column(db.Integer)
    laatste_keuring = db.Column(db.Date)
    volgende_keuring = db.Column(db.Date, index=True)
    onderhoud_interval_maanden = db.Column(db.Integer)
    volgend_onderhoud = db.Column(db.Date)

    gebruikt_uren = db.Column(db.Boolean, nullable=False, default=False)
    urenstand = db.Column(db.Numeric(10, 1))
    aantal = db.Column(db.Integer, nullable=False, default=1)

    opmerkingen = db.Column(db.Text)
    aangemaakt_op = db.Column(db.DateTime, default=nu)
    gewijzigd_op = db.Column(db.DateTime, default=nu, onupdate=nu)
    afgeschreven_op = db.Column(db.Date)

    categorie = db.relationship("Categorie", backref="materieel")
    thuislocatie = db.relationship("Locatie", foreign_keys=[thuislocatie_id])
    huidige_locatie = db.relationship("Locatie", foreign_keys=[huidige_locatie_id])
    leverancier = db.relationship("Relatie")

    uitgiftes = db.relationship("Uitgifte", backref="materieel", lazy="dynamic",
                                order_by="desc(Uitgifte.uitgifte_op)",
                                cascade="all, delete-orphan")
    onderhoud = db.relationship("Onderhoud", backref="materieel", lazy="dynamic",
                                order_by="desc(Onderhoud.datum)",
                                cascade="all, delete-orphan")
    meldingen = db.relationship("Melding", backref="materieel", lazy="dynamic",
                                order_by="desc(Melding.gemeld_op)",
                                cascade="all, delete-orphan")
    reserveringen = db.relationship("Reservering", backref="materieel", lazy="dynamic",
                                    order_by="Reservering.van",
                                    cascade="all, delete-orphan")

    @property
    def status_label(self):
        return STATUSSEN.get(self.status, self.status)

    @property
    def eigendom_label(self):
        return EIGENDOM.get(self.eigendom, self.eigendom)

    @property
    def omschrijving(self):
        delen = [d for d in (self.merk, self.model) if d]
        return " ".join(delen)

    @property
    def open_uitgifte(self):
        return self.uitgiftes.filter(Uitgifte.retour_op.is_(None)).first()

    @property
    def open_meldingen(self):
        return self.meldingen.filter(Melding.status != "afgehandeld").all()

    @property
    def keuring_status(self):
        """'verlopen', 'binnenkort', 'ok' of None (geen keuring)."""
        if not self.keuring_verplicht:
            return None
        if not self.volgende_keuring:
            return "verlopen"
        from flask import current_app
        dagen = (self.volgende_keuring - date.today()).days
        if dagen < 0:
            return "verlopen"
        if dagen <= current_app.config["KEURING_SIGNALERING_DAGEN"]:
            return "binnenkort"
        return "ok"

    @property
    def is_inzetbaar(self):
        return self.status in ("beschikbaar", "gereserveerd") and self.keuring_status != "verlopen"

    @staticmethod
    def volgende_code(prefix: str) -> str:
        laatste = db.session.query(func.max(Materieel.id)).scalar() or 0
        nummer = laatste + 1
        while True:
            code = f"{prefix}-{nummer:05d}"
            if not Materieel.query.filter_by(code=code).first():
                return code
            nummer += 1

    def herbereken_keuring(self):
        if self.keuring_verplicht and self.laatste_keuring and self.keuring_interval_maanden:
            self.volgende_keuring = add_months(self.laatste_keuring, self.keuring_interval_maanden)

    def __str__(self):
        return f"{self.code} {self.naam}"


class Uitgifte(db.Model):
    """Uitgifte (check-out) en inname (check-in) van materieel."""
    __tablename__ = "uitgifte"
    id = db.Column(db.Integer, primary_key=True)
    materieel_id = db.Column(db.Integer, db.ForeignKey("materieel.id"), nullable=False, index=True)

    medewerker_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"))
    relatie_id = db.Column(db.Integer, db.ForeignKey("relatie.id"))
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    bestemming_id = db.Column(db.Integer, db.ForeignKey("locatie.id"))

    uitgifte_op = db.Column(db.DateTime, nullable=False, default=nu)
    uitgegeven_door_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"))
    verwacht_retour = db.Column(db.Date)
    urenstand_uit = db.Column(db.Numeric(10, 1))
    opmerking_uit = db.Column(db.Text)

    retour_op = db.Column(db.DateTime, index=True)
    ingenomen_door_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"))
    retour_locatie_id = db.Column(db.Integer, db.ForeignKey("locatie.id"))
    conditie = db.Column(db.String(20))
    urenstand_in = db.Column(db.Numeric(10, 1))
    opmerking_in = db.Column(db.Text)

    medewerker = db.relationship("Gebruiker", foreign_keys=[medewerker_id])
    relatie = db.relationship("Relatie")
    project = db.relationship("Project")
    bestemming = db.relationship("Locatie", foreign_keys=[bestemming_id])
    uitgegeven_door = db.relationship("Gebruiker", foreign_keys=[uitgegeven_door_id])
    ingenomen_door = db.relationship("Gebruiker", foreign_keys=[ingenomen_door_id])
    retour_locatie = db.relationship("Locatie", foreign_keys=[retour_locatie_id])

    @property
    def ontvanger(self):
        return self.relatie or self.medewerker

    @property
    def is_te_laat(self):
        return self.retour_op is None and self.verwacht_retour and self.verwacht_retour < date.today()

    @property
    def conditie_label(self):
        return CONDITIES.get(self.conditie, self.conditie or "")


class Onderhoud(db.Model):
    """Onderhoud, reparaties en keuringen."""
    __tablename__ = "onderhoud"
    id = db.Column(db.Integer, primary_key=True)
    materieel_id = db.Column(db.Integer, db.ForeignKey("materieel.id"), nullable=False, index=True)
    soort = db.Column(db.String(20), nullable=False, default="onderhoud")
    datum = db.Column(db.Date, nullable=False, default=date.today)
    uitgevoerd_door = db.Column(db.String(160))
    werkplaats_id = db.Column(db.Integer, db.ForeignKey("relatie.id"))
    omschrijving = db.Column(db.Text)
    resultaat = db.Column(db.String(20))
    certificaatnummer = db.Column(db.String(80))
    kosten = db.Column(db.Numeric(10, 2))
    urenstand = db.Column(db.Numeric(10, 1))
    geregistreerd_door_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"))
    geregistreerd_op = db.Column(db.DateTime, default=nu)

    werkplaats = db.relationship("Relatie")
    geregistreerd_door = db.relationship("Gebruiker")

    @property
    def soort_label(self):
        return ONDERHOUD_SOORTEN.get(self.soort, self.soort)

    @property
    def resultaat_label(self):
        return KEURING_RESULTATEN.get(self.resultaat, self.resultaat or "")


class Melding(db.Model):
    """Schade-, defect- of vermissingsmelding."""
    __tablename__ = "melding"
    id = db.Column(db.Integer, primary_key=True)
    materieel_id = db.Column(db.Integer, db.ForeignKey("materieel.id"), nullable=False, index=True)
    soort = db.Column(db.String(20), nullable=False, default="defect")
    ernst = db.Column(db.String(10), nullable=False, default="middel")
    omschrijving = db.Column(db.Text, nullable=False)
    gemeld_door_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"))
    gemeld_op = db.Column(db.DateTime, nullable=False, default=nu)
    status = db.Column(db.String(20), nullable=False, default="open", index=True)
    afhandeling = db.Column(db.Text)
    afgehandeld_door_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"))
    afgehandeld_op = db.Column(db.DateTime)

    gemeld_door = db.relationship("Gebruiker", foreign_keys=[gemeld_door_id])
    afgehandeld_door = db.relationship("Gebruiker", foreign_keys=[afgehandeld_door_id])

    @property
    def ernst_label(self):
        return MELDING_ERNST.get(self.ernst, self.ernst)

    @property
    def status_label(self):
        return MELDING_STATUS.get(self.status, self.status)


class Reservering(db.Model):
    __tablename__ = "reservering"
    id = db.Column(db.Integer, primary_key=True)
    materieel_id = db.Column(db.Integer, db.ForeignKey("materieel.id"), nullable=False, index=True)
    gebruiker_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"), nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    van = db.Column(db.Date, nullable=False)
    tot = db.Column(db.Date, nullable=False)
    opmerking = db.Column(db.String(255))
    geannuleerd = db.Column(db.Boolean, nullable=False, default=False)
    aangemaakt_op = db.Column(db.DateTime, default=nu)

    gebruiker = db.relationship("Gebruiker")
    project = db.relationship("Project")

    @staticmethod
    def overlapt(materieel_id, van, tot, uitgezonderd_id=None):
        q = Reservering.query.filter(
            Reservering.materieel_id == materieel_id,
            Reservering.geannuleerd.is_(False),
            Reservering.van <= tot,
            Reservering.tot >= van,
        )
        if uitgezonderd_id:
            q = q.filter(Reservering.id != uitgezonderd_id)
        return q.first()


class Logboek(db.Model):
    """Audittrail: elke mutatie wordt vastgelegd."""
    __tablename__ = "logboek"
    id = db.Column(db.Integer, primary_key=True)
    tijdstip = db.Column(db.DateTime, nullable=False, default=nu, index=True)
    gebruiker_id = db.Column(db.Integer, db.ForeignKey("gebruiker.id"))
    materieel_id = db.Column(db.Integer, db.ForeignKey("materieel.id", ondelete="SET NULL"), index=True)
    actie = db.Column(db.String(40), nullable=False)
    details = db.Column(db.Text)
    via_qr = db.Column(db.Boolean, nullable=False, default=False)

    gebruiker = db.relationship("Gebruiker")
    materieel = db.relationship("Materieel")
