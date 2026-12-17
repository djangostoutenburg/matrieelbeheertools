from datetime import date, timedelta

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, url_for)
from flask_login import current_user, login_required
from sqlalchemy import or_

from ..extensions import db
from ..helpers import (FormulierFout, beheer_vereist, datum, decimaal, fout,
                       id_of_none, keuze, log, muteren_vereist, tekst)
from ..models import (KEURING_RESULTATEN, ONDERHOUD_SOORTEN, Categorie,
                      Materieel, Melding, Onderhoud, Relatie, add_months, nu)

bp = Blueprint("onderhoud", __name__, url_prefix="/onderhoud")


@bp.route("/")
@login_required
def planning():
    vandaag = date.today()
    horizon = request.args.get("dagen", current_app.config["KEURING_SIGNALERING_DAGEN"], type=int)
    grens = vandaag + timedelta(days=horizon)
    basis = Materieel.query.filter(Materieel.status != "afgeschreven")
    if request.args.get("categorie"):
        basis = basis.filter(Materieel.categorie_id == request.args.get("categorie", type=int))

    keuring_verlopen = (basis.filter(Materieel.keuring_verplicht.is_(True),
                                     or_(Materieel.volgende_keuring.is_(None),
                                         Materieel.volgende_keuring < vandaag))
                        .order_by(Materieel.volgende_keuring).all())
    keuring_binnenkort = (basis.filter(Materieel.keuring_verplicht.is_(True),
                                       Materieel.volgende_keuring >= vandaag,
                                       Materieel.volgende_keuring <= grens)
                          .order_by(Materieel.volgende_keuring).all())
    onderhoud_gepland = (basis.filter(Materieel.volgend_onderhoud.isnot(None),
                                      Materieel.volgend_onderhoud <= grens)
                         .order_by(Materieel.volgend_onderhoud).all())
    in_onderhoud = basis.filter(Materieel.status.in_(["onderhoud", "defect"])) \
        .order_by(Materieel.code).all()
    recent = Onderhoud.query.order_by(Onderhoud.datum.desc(), Onderhoud.id.desc()).limit(25).all()
    return render_template("onderhoud/planning.html", keuring_verlopen=keuring_verlopen,
                           keuring_binnenkort=keuring_binnenkort, onderhoud_gepland=onderhoud_gepland,
                           in_onderhoud=in_onderhoud, recent=recent, horizon=horizon,
                           categorieen=Categorie.query.order_by(Categorie.naam).all())


@bp.route("/materieel/<int:id>/registreren", methods=["GET", "POST"])
@login_required
@muteren_vereist
def registreren(id):
    item = db.get_or_404(Materieel, id)
    open_meldingen = item.open_meldingen
    if request.method == "POST":
        try:
            soort = keuze("soort", ONDERHOUD_SOORTEN, "onderhoud")
            regel = Onderhoud(
                materieel=item, soort=soort, datum=datum("datum") or date.today(),
                uitgevoerd_door=tekst("uitgevoerd_door"), werkplaats_id=id_of_none("werkplaats_id"),
                omschrijving=tekst("omschrijving"), certificaatnummer=tekst("certificaatnummer"),
                kosten=decimaal("kosten"), urenstand=decimaal("urenstand"),
                geregistreerd_door_id=current_user.id,
            )
            if regel.datum > date.today():
                raise FormulierFout("De datum mag niet in de toekomst liggen.")
            if soort == "keuring":
                regel.resultaat = keuze("resultaat", KEURING_RESULTATEN)
                if not regel.resultaat:
                    raise FormulierFout("Geef het resultaat van de keuring op.")
                item.keuring_verplicht = True
                item.laatste_keuring = regel.datum
                volgende = datum("volgende_datum")
                if volgende:
                    item.volgende_keuring = volgende
                else:
                    item.herbereken_keuring()
                if regel.resultaat == "afgekeurd":
                    item.status = "defect"
                elif item.status in ("defect", "onderhoud") and not item.open_uitgifte:
                    item.status = "beschikbaar"
            else:
                volgende = datum("volgende_datum")
                if volgende:
                    item.volgend_onderhoud = volgende
                elif item.onderhoud_interval_maanden and soort == "onderhoud":
                    item.volgend_onderhoud = add_months(regel.datum, item.onderhoud_interval_maanden)
                nieuwe_status = request.form.get("nieuwe_status")
                if nieuwe_status in ("beschikbaar", "onderhoud", "defect") and not item.open_uitgifte:
                    item.status = nieuwe_status
            if regel.urenstand is not None:
                item.urenstand = regel.urenstand
            db.session.add(regel)

            for mid in request.form.getlist("meldingen_afhandelen", type=int):
                melding = db.session.get(Melding, mid)
                if melding and melding.materieel_id == item.id and melding.status != "afgehandeld":
                    melding.status = "afgehandeld"
                    melding.afgehandeld_op = nu()
                    melding.afgehandeld_door_id = current_user.id
                    melding.afhandeling = f"{regel.soort_label} {regel.datum.strftime('%d-%m-%Y')}: " \
                                          f"{regel.omschrijving or ''}".strip()

            details = regel.soort_label
            if regel.resultaat:
                details += f" - {regel.resultaat_label}"
            if regel.omschrijving:
                details += f": {regel.omschrijving}"
            log(soort, item, details)
            db.session.commit()
            flash(f"{regel.soort_label} geregistreerd voor {item.code}.", "succes")
            if request.values.get("bron") == "qr":
                return redirect(url_for("scan.qr", token=item.qr_token, na=1))
            return redirect(url_for("materieel.detail", id=item.id))
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    return render_template("onderhoud/registreren.html", item=item, open_meldingen=open_meldingen,
                           werkplaatsen=Relatie.query.filter(
                               Relatie.actief.is_(True),
                               Relatie.type.in_(["werkplaats", "leverancier", "verhuurder"]))
                           .order_by(Relatie.naam).all(),
                           standaard_soort=request.args.get("soort", "onderhoud"))


@bp.route("/<int:id>/verwijderen", methods=["POST"])
@login_required
@beheer_vereist
def verwijderen(id):
    regel = db.get_or_404(Onderhoud, id)
    item = regel.materieel
    log("onderhoudsregel verwijderd", item, f"{regel.soort_label} {regel.datum.strftime('%d-%m-%Y')}")
    db.session.delete(regel)
    db.session.commit()
    flash("Regel verwijderd.", "succes")
    return redirect(url_for("materieel.detail", id=item.id))
