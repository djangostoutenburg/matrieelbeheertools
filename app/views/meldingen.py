from flask import (Blueprint, flash, redirect, render_template, request,
                   url_for)
from flask_login import current_user, login_required

from ..extensions import db
from ..helpers import (FormulierFout, beheer_vereist, fout, keuze, log,
                       muteren_vereist, tekst)
from ..models import MELDING_ERNST, MELDING_STATUS, Materieel, Melding, nu

bp = Blueprint("meldingen", __name__, url_prefix="/meldingen")

SOORTEN = {
    "defect": "Defect / storing",
    "schade": "Schade",
    "vermist": "Vermist / gestolen",
    "incompleet": "Incompleet / onderdeel kwijt",
    "veiligheid": "Onveilige situatie",
}


@bp.route("/")
@login_required
def lijst():
    status = request.args.get("status", "open")
    q = Melding.query
    if status == "open":
        q = q.filter(Melding.status != "afgehandeld")
    elif status in MELDING_STATUS:
        q = q.filter(Melding.status == status)
    if not current_user.kan_beheren:
        q = q.filter(Melding.gemeld_door_id == current_user.id)
    pagina = q.order_by(Melding.gemeld_op.desc()).paginate(
        page=request.args.get("pagina", 1, type=int), per_page=50, error_out=False)
    return render_template("meldingen/lijst.html", pagina=pagina, status=status, soorten=SOORTEN)


@bp.route("/materieel/<int:id>/nieuw", methods=["GET", "POST"])
@login_required
@muteren_vereist
def nieuw(id):
    item = db.get_or_404(Materieel, id)
    if request.method == "POST":
        try:
            omschrijving = tekst("omschrijving")
            if not omschrijving:
                raise FormulierFout("Geef een omschrijving van het probleem.")
            melding = Melding(materieel=item, soort=keuze("soort", SOORTEN, "defect"),
                              ernst=keuze("ernst", MELDING_ERNST, "middel"),
                              omschrijving=omschrijving, gemeld_door_id=current_user.id)
            db.session.add(melding)
            if melding.soort == "vermist":
                item.status = "vermist"
            elif melding.ernst == "hoog" and not item.open_uitgifte:
                item.status = "defect"
            log("melding", item, f"{SOORTEN[melding.soort]} ({melding.ernst}): {omschrijving}")
            db.session.commit()
            flash("Melding is geregistreerd. De materieelbeheerder wordt hiervan op de hoogte gebracht "
                  "via het overzicht met open meldingen.", "succes")
            if request.values.get("bron") == "qr":
                return redirect(url_for("scan.qr", token=item.qr_token, na=1))
            return redirect(url_for("materieel.detail", id=item.id))
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    return render_template("meldingen/nieuw.html", item=item, soorten=SOORTEN)


@bp.route("/<int:id>", methods=["GET", "POST"])
@login_required
@beheer_vereist
def afhandelen(id):
    melding = db.get_or_404(Melding, id)
    if request.method == "POST":
        try:
            status = keuze("status", MELDING_STATUS, melding.status)
            melding.status = status
            melding.afhandeling = tekst("afhandeling")
            if status == "afgehandeld":
                melding.afgehandeld_op = nu()
                melding.afgehandeld_door_id = current_user.id
                nieuwe_status = request.form.get("materieel_status")
                if nieuwe_status in ("beschikbaar", "onderhoud", "afgeschreven") \
                        and not melding.materieel.open_uitgifte:
                    melding.materieel.status = nieuwe_status
            elif status == "behandeling" and request.form.get("materieel_status") == "onderhoud" \
                    and not melding.materieel.open_uitgifte:
                melding.materieel.status = "onderhoud"
            log("melding " + MELDING_STATUS[status].lower(), melding.materieel, melding.afhandeling)
            db.session.commit()
            flash("Melding bijgewerkt.", "succes")
            return redirect(url_for("meldingen.lijst"))
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    return render_template("meldingen/afhandelen.html", melding=melding, soorten=SOORTEN)
