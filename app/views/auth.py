from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db
from ..helpers import log
from ..models import Gebruiker, nu

bp = Blueprint("auth", __name__)


def _veilige_volgende(url):
    if not url:
        return None
    delen = urlparse(url)
    if delen.netloc or delen.scheme:
        return None
    return url if url.startswith("/") else None


@bp.route("/inloggen", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        wachtwoord = request.form.get("wachtwoord", "")
        gebruiker = Gebruiker.query.filter(db.func.lower(Gebruiker.email) == email).first()
        if gebruiker and gebruiker.actief and gebruiker.check_wachtwoord(wachtwoord):
            login_user(gebruiker, remember=bool(request.form.get("onthouden")))
            gebruiker.laatst_ingelogd = nu()
            log("inloggen")
            db.session.commit()
            return redirect(_veilige_volgende(request.args.get("next")) or url_for("dashboard.index"))
        flash("Onjuist e-mailadres of wachtwoord.", "fout")
    return render_template("auth/login.html")


@bp.route("/uitloggen", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("U bent uitgelogd.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/profiel", methods=["GET", "POST"])
@login_required
def profiel():
    if request.method == "POST":
        huidig = request.form.get("huidig", "")
        nieuw = request.form.get("nieuw", "")
        herhaal = request.form.get("herhaal", "")
        if not current_user.check_wachtwoord(huidig):
            flash("Het huidige wachtwoord is onjuist.", "fout")
        elif len(nieuw) < 8:
            flash("Het nieuwe wachtwoord moet minimaal 8 tekens bevatten.", "fout")
        elif nieuw != herhaal:
            flash("De wachtwoorden komen niet overeen.", "fout")
        else:
            current_user.set_wachtwoord(nieuw)
            log("wachtwoord gewijzigd")
            db.session.commit()
            flash("Uw wachtwoord is gewijzigd.", "succes")
            return redirect(url_for("auth.profiel"))
    return render_template("auth/profiel.html")
