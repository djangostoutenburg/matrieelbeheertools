from datetime import date

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..helpers import (FormulierFout, datum, decimaal, fout, id_of_none, keuze,
                       log, muteren_vereist, tekst)
from ..models import (CONDITIES, Gebruiker, Locatie, Materieel, Melding,
                      Project, Relatie, Reservering, Uitgifte, nu)

from .scan import TOKEN_PATROON

bp = Blueprint("uitgifte", __name__, url_prefix="/uitgifte")


def _terug(item):
    if request.values.get("bron") == "qr":
        return redirect(url_for("scan.qr", token=item.qr_token, na=1))
    return redirect(url_for("materieel.detail", id=item.id))


def _keuzelijsten():
    return dict(
        medewerkers=Gebruiker.query.filter_by(actief=True).order_by(Gebruiker.naam).all(),
        relaties=Relatie.query.filter_by(actief=True).order_by(Relatie.naam).all(),
        projecten=Project.query.filter_by(actief=True).order_by(Project.nummer).all(),
        locaties=Locatie.query.filter_by(actief=True).order_by(Locatie.naam).all(),
    )


def voer_uitgifte_uit(item: Materieel, medewerker_id, relatie_id, project_id, bestemming_id,
                      verwacht_retour, urenstand, opmerking):
    if item.open_uitgifte:
        raise FormulierFout(f"{item.code} is al uitgegeven.")
    if item.status in ("defect", "afgeschreven", "vermist", "onderhoud"):
        raise FormulierFout(f"{item.code} heeft status '{item.status_label}' en kan niet worden uitgegeven.")
    if item.keuring_status == "verlopen":
        raise FormulierFout(f"De keuring van {item.code} is verlopen. Uitgifte is niet toegestaan.")
    if not medewerker_id and not relatie_id:
        raise FormulierFout("Kies een medewerker of een externe partij.")
    if verwacht_retour and verwacht_retour < date.today():
        raise FormulierFout("De verwachte retourdatum ligt in het verleden.")

    uitgifte = Uitgifte(
        materieel=item, medewerker_id=medewerker_id, relatie_id=relatie_id,
        project_id=project_id, bestemming_id=bestemming_id,
        uitgegeven_door_id=current_user.id, verwacht_retour=verwacht_retour,
        urenstand_uit=urenstand, opmerking_uit=opmerking,
    )
    db.session.add(uitgifte)
    item.status = "uitgegeven"
    if bestemming_id:
        item.huidige_locatie_id = bestemming_id
    if urenstand is not None:
        item.urenstand = urenstand
    db.session.flush()
    ontvanger = uitgifte.ontvanger
    details = f"Aan {ontvanger}"
    if uitgifte.project:
        details += f", project {uitgifte.project}"
    if verwacht_retour:
        details += f", retour verwacht {verwacht_retour.strftime('%d-%m-%Y')}"
    log("uitgegeven", item, details)
    return uitgifte


@bp.route("/materieel/<int:id>", methods=["GET", "POST"])
@login_required
@muteren_vereist
def uitgeven(id):
    item = db.get_or_404(Materieel, id)
    if request.method == "POST":
        try:
            medewerker_id = id_of_none("medewerker_id")
            relatie_id = id_of_none("relatie_id")
            if not current_user.kan_beheren:
                # Medewerkers kunnen alleen aan zichzelf uitgeven.
                medewerker_id, relatie_id = current_user.id, None
            voer_uitgifte_uit(item, medewerker_id, relatie_id, id_of_none("project_id"),
                              id_of_none("bestemming_id"), datum("verwacht_retour"),
                              decimaal("urenstand"), tekst("opmerking"))
            db.session.commit()
            flash(f"{item.code} is uitgegeven.", "succes")
            return _terug(item)
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    vandaag = date.today()
    reservering = (Reservering.query.filter(
        Reservering.materieel_id == item.id, Reservering.geannuleerd.is_(False),
        Reservering.van <= vandaag, Reservering.tot >= vandaag).first())
    return render_template("uitgifte/uitgeven.html", item=item, reservering=reservering,
                           **_keuzelijsten())


@bp.route("/materieel/<int:id>/innemen", methods=["GET", "POST"])
@login_required
@muteren_vereist
def innemen(id):
    item = db.get_or_404(Materieel, id)
    uitgifte = item.open_uitgifte
    if not uitgifte:
        fout(f"{item.code} staat niet als uitgegeven geregistreerd.")
        return redirect(url_for("materieel.detail", id=item.id))
    if not current_user.kan_beheren and uitgifte.medewerker_id != current_user.id:
        abort(403)
    if request.method == "POST":
        try:
            conditie = keuze("conditie", CONDITIES, "goed")
            urenstand = decimaal("urenstand")
            if urenstand is not None and item.urenstand is not None and urenstand < item.urenstand:
                raise FormulierFout("De urenstand kan niet lager zijn dan de vorige stand.")
            uitgifte.retour_op = nu()
            uitgifte.ingenomen_door_id = current_user.id
            uitgifte.retour_locatie_id = id_of_none("retour_locatie_id") or item.thuislocatie_id
            uitgifte.conditie = conditie
            uitgifte.urenstand_in = urenstand
            uitgifte.opmerking_in = tekst("opmerking")
            if urenstand is not None:
                item.urenstand = urenstand
            item.huidige_locatie_id = uitgifte.retour_locatie_id
            item.status = "beschikbaar"
            details = f"Conditie: {CONDITIES[conditie]}"
            if uitgifte.opmerking_in:
                details += f". {uitgifte.opmerking_in}"
            log("ingenomen", item, details)
            if conditie in ("beschadigd", "incompleet"):
                item.status = "defect" if conditie == "beschadigd" else "beschikbaar"
                melding = Melding(materieel=item, soort="schade" if conditie == "beschadigd" else "incompleet",
                                  ernst="hoog" if conditie == "beschadigd" else "middel",
                                  omschrijving=uitgifte.opmerking_in or f"Bij inname: {CONDITIES[conditie]}",
                                  gemeld_door_id=current_user.id)
                db.session.add(melding)
                log("melding aangemaakt", item, "Automatisch bij inname")
            db.session.commit()
            flash(f"{item.code} is ingenomen.", "succes")
            return _terug(item)
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    return render_template("uitgifte/innemen.html", item=item, uitgifte=uitgifte,
                           locaties=Locatie.query.filter_by(actief=True).order_by(Locatie.naam).all())


@bp.route("/")
@login_required
def overzicht():
    filter_ = request.args.get("filter", "open")
    q = Uitgifte.query.join(Materieel)
    if filter_ == "open":
        q = q.filter(Uitgifte.retour_op.is_(None))
    elif filter_ == "te-laat":
        q = q.filter(Uitgifte.retour_op.is_(None), Uitgifte.verwacht_retour < date.today())
    elif filter_ == "mijn":
        q = q.filter(Uitgifte.retour_op.is_(None), Uitgifte.medewerker_id == current_user.id)
    if request.args.get("medewerker"):
        q = q.filter(Uitgifte.medewerker_id == request.args.get("medewerker", type=int))
    if request.args.get("relatie"):
        q = q.filter(Uitgifte.relatie_id == request.args.get("relatie", type=int))
    if request.args.get("project"):
        q = q.filter(Uitgifte.project_id == request.args.get("project", type=int))
    q = q.order_by(Uitgifte.uitgifte_op.desc())
    pagina = q.paginate(page=request.args.get("pagina", 1, type=int), per_page=50, error_out=False)
    return render_template("uitgifte/overzicht.html", pagina=pagina, filter_=filter_,
                           **_keuzelijsten())


@bp.route("/snel", methods=["GET", "POST"])
@login_required
@muteren_vereist
def snel():
    """Meerdere stukken in één keer uitgeven (codes scannen of intypen)."""
    if request.method == "POST":
        codes = [c.strip() for c in (request.form.get("codes") or "").replace(",", "\n").splitlines()
                 if c.strip()]
        medewerker_id = id_of_none("medewerker_id")
        relatie_id = id_of_none("relatie_id")
        if not current_user.kan_beheren:
            medewerker_id, relatie_id = current_user.id, None
        gelukt, mislukt = [], []
        for code in dict.fromkeys(codes):
            match = TOKEN_PATROON.search(code)
            if match:
                item = Materieel.query.filter_by(qr_token=match.group(1)).first()
            else:
                item = Materieel.query.filter(func.upper(Materieel.code) == code.upper()).first()
            if not item:
                mislukt.append(f"{code}: onbekende code")
                continue
            try:
                voer_uitgifte_uit(item, medewerker_id, relatie_id, id_of_none("project_id"),
                                  id_of_none("bestemming_id"), datum("verwacht_retour"),
                                  None, tekst("opmerking"))
                db.session.commit()
                gelukt.append(item.code)
            except FormulierFout as e:
                db.session.rollback()
                mislukt.append(str(e))
        if gelukt:
            flash(f"{len(gelukt)} stuk(s) uitgegeven: {', '.join(gelukt)}.", "succes")
        for m in mislukt:
            fout(m)
        if not mislukt:
            return redirect(url_for("uitgifte.overzicht"))
    return render_template("uitgifte/snel.html", **_keuzelijsten())
