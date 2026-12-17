"""Hulpfuncties: rechten, logging, formulierverwerking en weergave."""
import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import abort, flash, request, session
from flask_login import current_user

from .extensions import db
from .models import Logboek


# ----------------------------------------------------------------- rechten -- #

def rol_vereist(*rollen):
    """Beperk een view tot bepaalde rollen. Beheerder mag altijd."""
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                from .extensions import login_manager
                return login_manager.unauthorized()
            if current_user.rol != "beheerder" and current_user.rol not in rollen:
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator


beheer_vereist = rol_vereist("magazijn")
muteren_vereist = rol_vereist("magazijn", "medewerker")


# ----------------------------------------------------------------- logboek -- #

def log(actie, materieel=None, details=None, via_qr=False):
    regel = Logboek(
        gebruiker_id=current_user.id if current_user.is_authenticated else None,
        materieel_id=materieel.id if materieel is not None else None,
        actie=actie,
        details=details,
        via_qr=via_qr or request.values.get("bron") == "qr",
    )
    db.session.add(regel)
    return regel


# -------------------------------------------------------------------- CSRF -- #

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def csrf_controle():
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        from flask import current_app
        if not current_app.config.get("WTF_CSRF_ENABLED", True):
            return
        token = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
        if not token or token != session.get("_csrf"):
            abort(400, description="Formulier verlopen. Laad de pagina opnieuw.")


# ------------------------------------------------------- formulierwaarden -- #

def tekst(naam, standaard=None):
    waarde = request.form.get(naam, "")
    waarde = waarde.strip()
    return waarde or standaard


def geheel_getal(naam):
    waarde = tekst(naam)
    if waarde is None:
        return None
    try:
        return int(waarde)
    except ValueError:
        raise FormulierFout(f"'{waarde}' is geen geldig geheel getal.")


def decimaal(naam):
    waarde = tekst(naam)
    if waarde is None:
        return None
    waarde = waarde.replace("€", "").replace(" ", "")
    if "," in waarde:
        waarde = waarde.replace(".", "").replace(",", ".")
    try:
        return Decimal(waarde)
    except InvalidOperation:
        raise FormulierFout(f"'{waarde}' is geen geldig bedrag of getal.")


def datum(naam):
    waarde = tekst(naam)
    return parse_datum(waarde)


def parse_datum(waarde):
    if not waarde:
        return None
    if isinstance(waarde, date):
        return waarde
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(waarde.strip(), fmt).date()
        except ValueError:
            continue
    raise FormulierFout(f"'{waarde}' is geen geldige datum.")


def vinkje(naam):
    return request.form.get(naam) in ("1", "on", "true", "ja")


def keuze(naam, opties, standaard=None):
    waarde = tekst(naam, standaard)
    if waarde is not None and waarde not in opties:
        raise FormulierFout("Ongeldige keuze.")
    return waarde


def id_of_none(naam):
    waarde = tekst(naam)
    if not waarde:
        return None
    try:
        return int(waarde)
    except ValueError:
        return None


class FormulierFout(ValueError):
    pass


def veilige_url(url, standaard):
    """Alleen relatieve paden binnen de applicatie toestaan als terugverwijzing."""
    if url and url.startswith("/") and not url.startswith("//") and "\\" not in url:
        return url
    return standaard


def fout(melding):
    flash(melding, "fout")


# --------------------------------------------------------------- weergave -- #

def fmt_datum(d):
    if not d:
        return ""
    return d.strftime("%d-%m-%Y")


def fmt_datumtijd(d):
    if not d:
        return ""
    return d.strftime("%d-%m-%Y %H:%M")


def fmt_euro(bedrag):
    if bedrag is None:
        return ""
    s = f"{Decimal(bedrag):,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"€ {s}"


def fmt_getal(g):
    if g is None:
        return ""
    s = f"{Decimal(g):,.1f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def iso(d):
    return d.isoformat() if d else ""
