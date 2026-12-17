"""QR-scanfunctionaliteit.

Elk materieelstuk krijgt een QR-code met daarin een URL naar /q/<token>.
Die URL is met elke telefooncamera te openen; daarnaast is er een
ingebouwde scanner (/scan) voor gebruik binnen de applicatie.
"""
import re
from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from ..extensions import db
from ..helpers import log
from ..models import Materieel, Reservering

bp = Blueprint("scan", __name__)

TOKEN_PATROON = re.compile(r"/q/([A-Za-z0-9_\-]+)")


@bp.route("/q/<token>")
def qr(token):
    item = Materieel.query.filter_by(qr_token=token).first_or_404()
    if not current_user.is_authenticated:
        # Publieke weergave, bijvoorbeeld voor een vinder van het materieel.
        return render_template("scan/publiek.html", item=item)

    if request.args.get("registreer") != "0" and not request.args.get("na"):
        log("gescand", item, via_qr=True)
        db.session.commit()

    vandaag = date.today()
    reservering = (Reservering.query.filter(
        Reservering.materieel_id == item.id, Reservering.geannuleerd.is_(False),
        Reservering.tot >= vandaag).order_by(Reservering.van).first())
    return render_template("scan/item.html", item=item, reservering=reservering)


@bp.route("/scan")
@login_required
def scanner():
    return render_template("scan/scanner.html")


@bp.route("/scan/zoek")
@login_required
def zoek():
    """Verwerk de inhoud van een gescande code of een handmatig ingevoerde code."""
    waarde = (request.args.get("code") or "").strip()
    if not waarde:
        return redirect(url_for("scan.scanner"))
    match = TOKEN_PATROON.search(waarde)
    if match:
        token = match.group(1)
        item = Materieel.query.filter_by(qr_token=token).first()
    else:
        item = Materieel.query.filter(or_(func.upper(Materieel.code) == waarde.upper(),
                                          Materieel.qr_token == waarde,
                                          Materieel.serienummer == waarde)).first()
    if not item:
        flash(f"Geen materieel gevonden voor '{waarde}'.", "fout")
        return redirect(url_for("scan.scanner"))
    return redirect(url_for("scan.qr", token=item.qr_token))
