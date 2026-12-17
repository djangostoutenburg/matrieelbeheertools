from datetime import date, timedelta

from flask import Blueprint, current_app, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from ..extensions import db
from ..models import Logboek, Materieel, Melding, Reservering, Uitgifte

bp = Blueprint("dashboard", __name__)


@bp.route("/")
@login_required
def index():
    vandaag = date.today()
    grens = vandaag + timedelta(days=current_app.config["KEURING_SIGNALERING_DAGEN"])

    per_status = dict(
        db.session.query(Materieel.status, func.count(Materieel.id))
        .group_by(Materieel.status).all()
    )
    actief_totaal = sum(v for k, v in per_status.items() if k != "afgeschreven")

    te_laat = (Uitgifte.query
               .filter(Uitgifte.retour_op.is_(None), Uitgifte.verwacht_retour < vandaag)
               .order_by(Uitgifte.verwacht_retour).limit(10).all())

    keuring_basis = Materieel.query.filter(
        Materieel.keuring_verplicht.is_(True), Materieel.status != "afgeschreven")
    keuring_verlopen = keuring_basis.filter(
        or_(Materieel.volgende_keuring.is_(None), Materieel.volgende_keuring < vandaag)).count()
    keuring_binnenkort = (keuring_basis
                          .filter(Materieel.volgende_keuring >= vandaag,
                                  Materieel.volgende_keuring <= grens)
                          .order_by(Materieel.volgende_keuring).limit(10).all())

    open_meldingen = (Melding.query.filter(Melding.status != "afgehandeld")
                      .order_by(Melding.gemeld_op.desc()).limit(8).all())

    mijn_uitgiftes = (Uitgifte.query
                      .filter(Uitgifte.retour_op.is_(None), Uitgifte.medewerker_id == current_user.id)
                      .order_by(Uitgifte.uitgifte_op.desc()).all())

    reserveringen = (Reservering.query
                     .filter(Reservering.geannuleerd.is_(False),
                             Reservering.tot >= vandaag,
                             Reservering.van <= vandaag + timedelta(days=7))
                     .order_by(Reservering.van).limit(8).all())

    activiteit = Logboek.query.filter(Logboek.materieel_id.isnot(None)) \
        .order_by(Logboek.tijdstip.desc()).limit(12).all()

    return render_template(
        "dashboard.html",
        per_status=per_status, actief_totaal=actief_totaal,
        te_laat=te_laat, te_laat_aantal=Uitgifte.query.filter(
            Uitgifte.retour_op.is_(None), Uitgifte.verwacht_retour < vandaag).count(),
        keuring_verlopen=keuring_verlopen, keuring_binnenkort=keuring_binnenkort,
        open_meldingen=open_meldingen, mijn_uitgiftes=mijn_uitgiftes,
        reserveringen=reserveringen, activiteit=activiteit,
    )


@bp.route("/zoeken")
@login_required
def zoeken():
    q = request.args.get("q", "").strip()
    if not q:
        return redirect(url_for("materieel.lijst"))
    exact = Materieel.query.filter(
        or_(func.upper(Materieel.code) == q.upper(), Materieel.qr_token == q)).first()
    if exact:
        return redirect(url_for("materieel.detail", id=exact.id))
    return redirect(url_for("materieel.lijst", q=q))
