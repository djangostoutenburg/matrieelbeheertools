from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..helpers import (FormulierFout, datum, fout, id_of_none, log,
                       muteren_vereist, tekst, veilige_url)
from ..models import Materieel, Project, Reservering

bp = Blueprint("reserveringen", __name__, url_prefix="/reserveringen")


@bp.route("/")
@login_required
def lijst():
    van = date.today()
    q = Reservering.query.filter(Reservering.geannuleerd.is_(False), Reservering.tot >= van)
    if request.args.get("mijn"):
        q = q.filter(Reservering.gebruiker_id == current_user.id)
    reserveringen = q.order_by(Reservering.van).all()

    # Weekplanning: 14 dagen vooruit
    dagen = [van + timedelta(days=i) for i in range(14)]
    per_materieel = {}
    for r in reserveringen:
        per_materieel.setdefault(r.materieel, []).append(r)
    return render_template("reserveringen/lijst.html", reserveringen=reserveringen,
                           dagen=dagen, per_materieel=per_materieel)


@bp.route("/materieel/<int:id>/nieuw", methods=["GET", "POST"])
@login_required
@muteren_vereist
def nieuw(id):
    item = db.get_or_404(Materieel, id)
    if request.method == "POST":
        try:
            van, tot = datum("van"), datum("tot")
            if not van or not tot:
                raise FormulierFout("Vul een begin- en einddatum in.")
            if tot < van:
                raise FormulierFout("De einddatum ligt voor de begindatum.")
            if van < date.today():
                raise FormulierFout("Een reservering kan niet in het verleden beginnen.")
            if item.status in ("afgeschreven", "vermist"):
                raise FormulierFout(f"{item.code} kan niet worden gereserveerd ({item.status_label}).")
            conflict = Reservering.overlapt(item.id, van, tot)
            if conflict:
                raise FormulierFout(
                    f"Er is al een reservering van {conflict.gebruiker} van "
                    f"{conflict.van.strftime('%d-%m-%Y')} t/m {conflict.tot.strftime('%d-%m-%Y')}.")
            r = Reservering(materieel=item, gebruiker_id=current_user.id, van=van, tot=tot,
                            project_id=id_of_none("project_id"), opmerking=tekst("opmerking"))
            db.session.add(r)
            log("gereserveerd", item, f"{van.strftime('%d-%m-%Y')} t/m {tot.strftime('%d-%m-%Y')}")
            db.session.commit()
            flash(f"{item.code} is gereserveerd.", "succes")
            return redirect(url_for("materieel.detail", id=item.id))
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    return render_template("reserveringen/nieuw.html", item=item,
                           projecten=Project.query.filter_by(actief=True).order_by(Project.nummer).all(),
                           bestaande=item.reserveringen.filter(
                               Reservering.geannuleerd.is_(False),
                               Reservering.tot >= date.today()).all())


@bp.route("/<int:id>/annuleren", methods=["POST"])
@login_required
@muteren_vereist
def annuleren(id):
    r = db.get_or_404(Reservering, id)
    if r.gebruiker_id != current_user.id and not current_user.kan_beheren:
        abort(403)
    r.geannuleerd = True
    log("reservering geannuleerd", r.materieel,
        f"{r.van.strftime('%d-%m-%Y')} t/m {r.tot.strftime('%d-%m-%Y')}")
    db.session.commit()
    flash("Reservering geannuleerd.", "succes")
    return redirect(veilige_url(request.form.get("terug"), url_for("reserveringen.lijst")))
