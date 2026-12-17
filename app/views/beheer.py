"""Beheer van stamgegevens: locaties, categorieën, relaties, projecten en gebruikers."""
from datetime import datetime, time

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..helpers import (FormulierFout, beheer_vereist, datum, fout, geheel_getal,
                       id_of_none, keuze, log, parse_datum, rol_vereist, tekst, vinkje)
from ..models import (LOCATIE_TYPES, RELATIE_TYPES, ROLLEN, Categorie,
                      Gebruiker, Locatie, Logboek, Materieel, Project, Relatie,
                      Uitgifte)

bp = Blueprint("beheer", __name__, url_prefix="/beheer")


# Generieke definitie van eenvoudige stamtabellen.
# Veldtypen: tekst, tekstvak, getal, datum, vinkje, keuze, relatie
STAMTABELLEN = {
    "locaties": {
        "model": Locatie, "titel": "Locaties", "enkelvoud": "locatie",
        "uitleg": "Werven, depots, magazijnen, bouwplaatsen en voertuigen waar materieel kan staan.",
        "sortering": Locatie.naam,
        "kolommen": [("naam", "Naam"), ("type_label", "Type"), ("plaats", "Plaats"),
                     ("contactpersoon", "Contactpersoon")],
        "velden": [
            ("naam", "Naam", "tekst", True), ("type", "Type", "keuze", LOCATIE_TYPES),
            ("adres", "Adres", "tekst", False), ("postcode", "Postcode", "tekst", False),
            ("plaats", "Plaats", "tekst", False), ("contactpersoon", "Contactpersoon", "tekst", False),
            ("telefoon", "Telefoon", "tekst", False), ("opmerkingen", "Opmerkingen", "tekstvak", False),
            ("actief", "Actief", "vinkje", False),
        ],
    },
    "categorieen": {
        "model": Categorie, "titel": "Categorieën", "enkelvoud": "categorie",
        "uitleg": "Indeling van het materieel. Stel hier standaard keuringsintervallen in "
                  "(bijv. NEN 3140 elektrisch gereedschap, hijsmiddelen, valbeveiliging).",
        "sortering": Categorie.naam,
        "kolommen": [("naam", "Naam"), ("omschrijving", "Omschrijving"),
                     ("keuring_tekst", "Keuring"), ("aantal", "Aantal stuks")],
        "velden": [
            ("naam", "Naam", "tekst", True), ("omschrijving", "Omschrijving", "tekst", False),
            ("keuring_verplicht", "Keuringsplichtig", "vinkje", False),
            ("keuring_interval_maanden", "Keuringsinterval (maanden)", "getal", False),
            ("onderhoud_interval_maanden", "Onderhoudsinterval (maanden)", "getal", False),
        ],
    },
    "relaties": {
        "model": Relatie, "titel": "Relaties", "enkelvoud": "relatie",
        "uitleg": "Externe partijen: onderaannemers, opdrachtgevers, gemeenten, verhuurders, "
                  "leveranciers en keuringsinstanties.",
        "sortering": Relatie.naam,
        "kolommen": [("naam", "Naam"), ("type_label", "Type"), ("contactpersoon", "Contactpersoon"),
                     ("telefoon", "Telefoon")],
        "velden": [
            ("naam", "Naam", "tekst", True), ("type", "Type", "keuze", RELATIE_TYPES),
            ("contactpersoon", "Contactpersoon", "tekst", False), ("email", "E-mail", "tekst", False),
            ("telefoon", "Telefoon", "tekst", False), ("adres", "Adres", "tekst", False),
            ("plaats", "Plaats", "tekst", False), ("kvk", "KvK-nummer", "tekst", False),
            ("opmerkingen", "Opmerkingen", "tekstvak", False), ("actief", "Actief", "vinkje", False),
        ],
    },
    "projecten": {
        "model": Project, "titel": "Projecten", "enkelvoud": "project",
        "uitleg": "Werken, bestekken en onderhoudscontracten waarop materieel wordt ingezet.",
        "sortering": Project.nummer.desc(),
        "kolommen": [("nummer", "Nummer"), ("naam", "Naam"), ("opdrachtgever", "Opdrachtgever"),
                     ("werklocatie", "Werklocatie")],
        "velden": [
            ("nummer", "Projectnummer", "tekst", True), ("naam", "Naam", "tekst", True),
            ("opdrachtgever_id", "Opdrachtgever", "relatie", Relatie),
            ("werklocatie", "Werklocatie", "tekst", False),
            ("startdatum", "Startdatum", "datum", False), ("einddatum", "Einddatum", "datum", False),
            ("opmerkingen", "Opmerkingen", "tekstvak", False), ("actief", "Actief", "vinkje", False),
        ],
    },
}


def _definitie(soort):
    definitie = STAMTABELLEN.get(soort)
    if not definitie:
        abort(404)
    return definitie


def _waarde(obj, veld):
    if veld == "keuring_tekst":
        if not obj.keuring_verplicht:
            return "-"
        return f"elke {obj.keuring_interval_maanden} mnd" if obj.keuring_interval_maanden else "ja"
    if veld == "aantal":
        return Materieel.query.filter(Materieel.categorie_id == obj.id,
                                      Materieel.status != "afgeschreven").count()
    waarde = getattr(obj, veld, "")
    return "" if waarde is None else waarde


@bp.route("/")
@login_required
@beheer_vereist
def index():
    tellingen = {soort: d["model"].query.count() for soort, d in STAMTABELLEN.items()}
    tellingen["gebruikers"] = Gebruiker.query.count()
    return render_template("beheer/index.html", tabellen=STAMTABELLEN, tellingen=tellingen)


@bp.route("/<soort>/")
@login_required
@beheer_vereist
def stam_lijst(soort):
    d = _definitie(soort)
    q = d["model"].query
    if hasattr(d["model"], "actief") and not request.args.get("alle"):
        q = q.filter(d["model"].actief.is_(True))
    zoek = request.args.get("q", "").strip()
    if zoek:
        q = q.filter(d["model"].naam.ilike(f"%{zoek}%"))
    return render_template("beheer/stam_lijst.html", soort=soort, d=d,
                           rijen=q.order_by(d["sortering"]).all(), waarde=_waarde)


@bp.route("/<soort>/nieuw", methods=["GET", "POST"])
@bp.route("/<soort>/<int:id>", methods=["GET", "POST"])
@login_required
@beheer_vereist
def stam_formulier(soort, id=None):
    d = _definitie(soort)
    model = d["model"]
    obj = db.get_or_404(model, id) if id else model()
    if id is None and hasattr(model, "actief"):
        obj.actief = True
    if request.method == "POST":
        try:
            for naam, label, type_, extra in d["velden"]:
                if type_ == "tekst" or type_ == "tekstvak":
                    waarde = tekst(naam)
                    if extra is True and not waarde:
                        raise FormulierFout(f"{label} is verplicht.")
                elif type_ == "getal":
                    waarde = geheel_getal(naam)
                elif type_ == "datum":
                    waarde = datum(naam)
                elif type_ == "vinkje":
                    waarde = vinkje(naam)
                elif type_ == "keuze":
                    waarde = keuze(naam, extra, next(iter(extra)))
                elif type_ == "relatie":
                    waarde = id_of_none(naam)
                setattr(obj, naam, waarde)
            # Uniciteit controleren
            for uniek in ("naam", "nummer"):
                kolom = getattr(model, uniek, None)
                if kolom is not None and getattr(model.__table__.c, uniek).unique:
                    dubbel = model.query.filter(func.lower(kolom) == getattr(obj, uniek).lower(),
                                                model.id != (obj.id or 0)).first()
                    if dubbel:
                        raise FormulierFout(f"Er bestaat al een {d['enkelvoud']} met deze {uniek}.")
            db.session.add(obj)
            db.session.flush()
            log(f"{d['enkelvoud']} {'gewijzigd' if id else 'aangemaakt'}", None, str(obj))
            db.session.commit()
            flash(f"{d['enkelvoud'].capitalize()} opgeslagen.", "succes")
            return redirect(url_for("beheer.stam_lijst", soort=soort))
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    keuzes = {naam: extra.query.filter_by(actief=True).order_by(extra.naam).all()
              for naam, _, type_, extra in d["velden"] if type_ == "relatie"}
    return render_template("beheer/stam_formulier.html", soort=soort, d=d, obj=obj, keuzes=keuzes)


@bp.route("/<soort>/<int:id>/verwijderen", methods=["POST"])
@login_required
@rol_vereist("beheerder")
def stam_verwijderen(soort, id):
    d = _definitie(soort)
    obj = db.get_or_404(d["model"], id)
    in_gebruik = {
        "locaties": lambda: Materieel.query.filter(
            (Materieel.thuislocatie_id == id) | (Materieel.huidige_locatie_id == id)).count(),
        "categorieen": lambda: Materieel.query.filter_by(categorie_id=id).count(),
        "relaties": lambda: Uitgifte.query.filter_by(relatie_id=id).count()
        + Materieel.query.filter_by(leverancier_id=id).count()
        + Project.query.filter_by(opdrachtgever_id=id).count(),
        "projecten": lambda: Uitgifte.query.filter_by(project_id=id).count(),
    }[soort]()
    if in_gebruik:
        if hasattr(obj, "actief"):
            obj.actief = False
            db.session.commit()
            flash(f"Deze {d['enkelvoud']} is nog in gebruik en is daarom op inactief gezet.", "info")
        else:
            fout(f"Deze {d['enkelvoud']} is nog in gebruik en kan niet worden verwijderd.")
        return redirect(url_for("beheer.stam_lijst", soort=soort))
    log(f"{d['enkelvoud']} verwijderd", None, str(obj))
    db.session.delete(obj)
    db.session.commit()
    flash(f"{d['enkelvoud'].capitalize()} verwijderd.", "succes")
    return redirect(url_for("beheer.stam_lijst", soort=soort))


# -------------------------------------------------------------- gebruikers -- #

@bp.route("/gebruikers/")
@login_required
@rol_vereist("beheerder")
def gebruikers():
    alle = request.args.get("alle")
    q = Gebruiker.query
    if not alle:
        q = q.filter_by(actief=True)
    return render_template("beheer/gebruikers.html", gebruikers=q.order_by(Gebruiker.naam).all())


@bp.route("/gebruikers/nieuw", methods=["GET", "POST"])
@bp.route("/gebruikers/<int:id>", methods=["GET", "POST"])
@login_required
@rol_vereist("beheerder")
def gebruiker_formulier(id=None):
    gebruiker = db.get_or_404(Gebruiker, id) if id else Gebruiker(actief=True, rol="medewerker")
    if request.method == "POST":
        try:
            gebruiker.naam = tekst("naam")
            gebruiker.email = (tekst("email") or "").lower()
            if not gebruiker.naam or not gebruiker.email or "@" not in gebruiker.email:
                raise FormulierFout("Naam en een geldig e-mailadres zijn verplicht.")
            dubbel = Gebruiker.query.filter(func.lower(Gebruiker.email) == gebruiker.email,
                                            Gebruiker.id != (gebruiker.id or 0)).first()
            if dubbel:
                raise FormulierFout("Dit e-mailadres is al in gebruik.")
            gebruiker.telefoon = tekst("telefoon")
            gebruiker.personeelsnummer = tekst("personeelsnummer")
            gebruiker.functie = tekst("functie")
            gebruiker.standaard_locatie_id = id_of_none("standaard_locatie_id")
            nieuwe_rol = keuze("rol", ROLLEN, "medewerker")
            nieuw_actief = vinkje("actief")
            if gebruiker.id == current_user.id and (nieuwe_rol != "beheerder" or not nieuw_actief):
                raise FormulierFout("U kunt uw eigen beheerdersrechten niet intrekken.")
            gebruiker.rol = nieuwe_rol
            gebruiker.actief = nieuw_actief
            wachtwoord = request.form.get("wachtwoord", "")
            if wachtwoord:
                if len(wachtwoord) < 8:
                    raise FormulierFout("Het wachtwoord moet minimaal 8 tekens bevatten.")
                gebruiker.set_wachtwoord(wachtwoord)
            elif not gebruiker.id:
                raise FormulierFout("Stel een wachtwoord in voor de nieuwe gebruiker.")
            db.session.add(gebruiker)
            db.session.flush()
            log("gebruiker " + ("gewijzigd" if id else "aangemaakt"), None,
                f"{gebruiker.naam} ({gebruiker.rol_label})")
            db.session.commit()
            flash("Gebruiker opgeslagen.", "succes")
            return redirect(url_for("beheer.gebruikers"))
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    return render_template("beheer/gebruiker_formulier.html", gebruiker=gebruiker,
                           locaties=Locatie.query.filter_by(actief=True).order_by(Locatie.naam).all())


# ----------------------------------------------------------------- logboek -- #

@bp.route("/logboek")
@login_required
@beheer_vereist
def logboek():
    q = Logboek.query
    if request.args.get("gebruiker"):
        q = q.filter(Logboek.gebruiker_id == request.args.get("gebruiker", type=int))
    if request.args.get("actie"):
        q = q.filter(Logboek.actie == request.args.get("actie"))
    try:
        van = parse_datum(request.args.get("van"))
        tot = parse_datum(request.args.get("tot"))
    except FormulierFout:
        van = tot = None
    if van:
        q = q.filter(Logboek.tijdstip >= datetime.combine(van, time.min))
    if tot:
        q = q.filter(Logboek.tijdstip <= datetime.combine(tot, time.max))
    pagina = q.order_by(Logboek.tijdstip.desc()).paginate(
        page=request.args.get("pagina", 1, type=int), per_page=100, error_out=False)
    acties = [a for (a,) in db.session.query(Logboek.actie).distinct().order_by(Logboek.actie)]
    return render_template("beheer/logboek.html", pagina=pagina, acties=acties,
                           gebruikers=Gebruiker.query.order_by(Gebruiker.naam).all())
