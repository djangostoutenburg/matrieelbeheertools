import csv
import io
from datetime import date

import segno
from flask import (Blueprint, Response, abort, current_app, flash, redirect,
                   render_template, request, url_for)
from flask_login import login_required
from sqlalchemy import func, or_

from ..extensions import db
from ..helpers import (FormulierFout, beheer_vereist, datum, decimaal, fout,
                       geheel_getal, id_of_none, keuze, log, parse_datum, tekst,
                       vinkje)
from ..models import (EIGENDOM, STATUSSEN, Categorie, Locatie, Logboek,
                      Materieel, Relatie)

bp = Blueprint("materieel", __name__, url_prefix="/materieel")

SORTERINGEN = {
    "code": Materieel.code,
    "naam": Materieel.naam,
    "status": Materieel.status,
    "keuring": Materieel.volgende_keuring,
    "gewijzigd": Materieel.gewijzigd_op.desc(),
}


def qr_url(item):
    basis = current_app.config["PUBLIC_BASE_URL"]
    pad = url_for("scan.qr", token=item.qr_token)
    if basis:
        return basis + pad
    return url_for("scan.qr", token=item.qr_token, _external=True)


def gefilterde_query(args):
    q = Materieel.query
    zoek = args.get("q", "").strip()
    if zoek:
        patroon = f"%{zoek}%"
        q = q.filter(or_(Materieel.code.ilike(patroon), Materieel.naam.ilike(patroon),
                         Materieel.merk.ilike(patroon), Materieel.model.ilike(patroon),
                         Materieel.serienummer.ilike(patroon), Materieel.kenteken.ilike(patroon)))
    status = args.get("status")
    if status:
        q = q.filter(Materieel.status == status)
    elif not args.get("ook_afgeschreven"):
        q = q.filter(Materieel.status != "afgeschreven")
    if args.get("categorie"):
        q = q.filter(Materieel.categorie_id == args.get("categorie", type=int))
    if args.get("locatie"):
        q = q.filter(Materieel.huidige_locatie_id == args.get("locatie", type=int))
    if args.get("eigendom"):
        q = q.filter(Materieel.eigendom == args.get("eigendom"))
    if args.get("keuring") == "verlopen":
        q = q.filter(Materieel.keuring_verplicht.is_(True),
                     or_(Materieel.volgende_keuring.is_(None),
                         Materieel.volgende_keuring < date.today()))
    return q


@bp.route("/")
@login_required
def lijst():
    q = gefilterde_query(request.args)
    sortering = request.args.get("sort", "code")
    q = q.order_by(SORTERINGEN.get(sortering, Materieel.code))
    pagina = q.paginate(page=request.args.get("pagina", 1, type=int), per_page=50, error_out=False)
    return render_template(
        "materieel/lijst.html", pagina=pagina, sortering=sortering,
        categorieen=Categorie.query.order_by(Categorie.naam).all(),
        locaties=Locatie.query.filter_by(actief=True).order_by(Locatie.naam).all(),
    )


@bp.route("/<int:id>")
@login_required
def detail(id):
    item = db.get_or_404(Materieel, id)
    logboek = (Logboek.query.filter_by(materieel_id=item.id)
               .order_by(Logboek.tijdstip.desc()).limit(50).all())
    return render_template("materieel/detail.html", item=item, logboek=logboek,
                           qr_link=qr_url(item))


def _formulier_context(item=None):
    return dict(
        item=item,
        categorieen=Categorie.query.order_by(Categorie.naam).all(),
        locaties=Locatie.query.filter_by(actief=True).order_by(Locatie.naam).all(),
        leveranciers=Relatie.query.filter(Relatie.actief.is_(True),
                                          Relatie.type.in_(["leverancier", "verhuurder"]))
        .order_by(Relatie.naam).all(),
    )


def _vul_uit_formulier(item: Materieel):
    item.naam = tekst("naam")
    if not item.naam:
        raise FormulierFout("Naam is verplicht.")
    code = tekst("code")
    if code:
        code = code.upper()
        bestaand = Materieel.query.filter(func.upper(Materieel.code) == code).first()
        if bestaand and bestaand.id != item.id:
            raise FormulierFout(f"Code {code} is al in gebruik.")
        item.code = code
    item.categorie_id = id_of_none("categorie_id")
    item.merk = tekst("merk")
    item.model = tekst("model")
    item.serienummer = tekst("serienummer")
    item.kenteken = tekst("kenteken")
    item.bouwjaar = geheel_getal("bouwjaar")
    item.thuislocatie_id = id_of_none("thuislocatie_id")
    item.huidige_locatie_id = (id_of_none("huidige_locatie_id") or item.huidige_locatie_id
                               or item.thuislocatie_id)
    item.eigendom = keuze("eigendom", EIGENDOM, "eigen")
    item.leverancier_id = id_of_none("leverancier_id")
    item.aankoopdatum = datum("aankoopdatum")
    item.aankoopwaarde = decimaal("aankoopwaarde")
    item.huurprijs_per_dag = decimaal("huurprijs_per_dag")
    item.garantie_tot = datum("garantie_tot")
    item.keuring_verplicht = vinkje("keuring_verplicht")
    item.keuring_interval_maanden = geheel_getal("keuring_interval_maanden")
    item.laatste_keuring = datum("laatste_keuring")
    item.volgende_keuring = datum("volgende_keuring")
    if item.keuring_verplicht and not item.volgende_keuring:
        item.herbereken_keuring()
    item.onderhoud_interval_maanden = geheel_getal("onderhoud_interval_maanden")
    item.volgend_onderhoud = datum("volgend_onderhoud")
    item.gebruikt_uren = vinkje("gebruikt_uren")
    item.urenstand = decimaal("urenstand")
    item.aantal = geheel_getal("aantal") or 1
    item.opmerkingen = tekst("opmerkingen")

    # Standaardwaarden vanuit de categorie overnemen
    if item.categorie_id and request.form.get("categorie_defaults") == "1":
        cat = db.session.get(Categorie, item.categorie_id)
        if cat and cat.keuring_verplicht and not item.keuring_interval_maanden:
            item.keuring_verplicht = True
            item.keuring_interval_maanden = cat.keuring_interval_maanden


@bp.route("/nieuw", methods=["GET", "POST"])
@login_required
@beheer_vereist
def nieuw():
    item = Materieel()
    if request.method == "POST":
        try:
            _vul_uit_formulier(item)
            if not item.code:
                item.code = Materieel.volgende_code(current_app.config["CODE_PREFIX"])
            item.status = "beschikbaar"
            db.session.add(item)
            db.session.flush()
            log("aangemaakt", item)
            db.session.commit()
            flash(f"{item.code} is toegevoegd. U kunt nu het QR-label afdrukken.", "succes")
            return redirect(url_for("materieel.detail", id=item.id))
        except FormulierFout as e:
            db.session.rollback()
            fout(str(e))
    elif request.args.get("kopie"):
        bron = db.session.get(Materieel, request.args.get("kopie", type=int))
        if bron:
            for veld in ("naam", "categorie_id", "merk", "model", "bouwjaar", "thuislocatie_id",
                         "huidige_locatie_id", "eigendom", "leverancier_id", "aankoopdatum",
                         "aankoopwaarde", "keuring_verplicht", "keuring_interval_maanden",
                         "onderhoud_interval_maanden", "gebruikt_uren", "aantal"):
                setattr(item, veld, getattr(bron, veld))
    return render_template("materieel/formulier.html", **_formulier_context(item), nieuw=True)


@bp.route("/<int:id>/bewerken", methods=["GET", "POST"])
@login_required
@beheer_vereist
def bewerken(id):
    item = db.get_or_404(Materieel, id)
    if request.method == "POST":
        try:
            _vul_uit_formulier(item)
            log("gewijzigd", item)
            db.session.commit()
            flash("Wijzigingen opgeslagen.", "succes")
            return redirect(url_for("materieel.detail", id=item.id))
        except FormulierFout as e:
            db.session.rollback()
            item = db.get_or_404(Materieel, id)
            fout(str(e))
    return render_template("materieel/formulier.html", **_formulier_context(item), nieuw=False)


@bp.route("/<int:id>/status", methods=["POST"])
@login_required
@beheer_vereist
def status_wijzigen(id):
    item = db.get_or_404(Materieel, id)
    nieuwe = request.form.get("status")
    if nieuwe not in STATUSSEN or nieuwe == "uitgegeven":
        abort(400)
    if item.open_uitgifte and nieuwe != "vermist":
        fout("Neem het materieel eerst in voordat u de status wijzigt.")
        return redirect(url_for("materieel.detail", id=item.id))
    oud = item.status_label
    item.status = nieuwe
    item.afgeschreven_op = date.today() if nieuwe == "afgeschreven" else None
    log("status gewijzigd", item, f"{oud} → {item.status_label}. {tekst('toelichting') or ''}".strip())
    db.session.commit()
    flash(f"Status gewijzigd naar {item.status_label}.", "succes")
    return redirect(url_for("materieel.detail", id=item.id))


@bp.route("/<int:id>/verwijderen", methods=["POST"])
@login_required
@beheer_vereist
def verwijderen(id):
    item = db.get_or_404(Materieel, id)
    if item.uitgiftes.count() or item.onderhoud.count():
        fout("Materieel met historie kan niet worden verwijderd. Schrijf het af.")
        return redirect(url_for("materieel.detail", id=item.id))
    Logboek.query.filter_by(materieel_id=item.id).update({"materieel_id": None})
    log("verwijderd", None, f"{item.code} {item.naam}")
    db.session.delete(item)
    db.session.commit()
    flash(f"{item.code} is verwijderd.", "succes")
    return redirect(url_for("materieel.lijst"))


@bp.route("/<int:id>/nieuwe-qr", methods=["POST"])
@login_required
@beheer_vereist
def nieuwe_qr(id):
    """Maak een nieuwe QR-sleutel aan; oude labels werken daarna niet meer."""
    import secrets
    item = db.get_or_404(Materieel, id)
    item.qr_token = secrets.token_urlsafe(9)
    log("QR-code vervangen", item)
    db.session.commit()
    flash("Er is een nieuwe QR-code aangemaakt. Druk een nieuw label af.", "succes")
    return redirect(url_for("materieel.detail", id=item.id))


# ---------------------------------------------------------------- QR-codes -- #

@bp.route("/<int:id>/qr.svg")
@login_required
def qr_svg(id):
    item = db.get_or_404(Materieel, id)
    qr = segno.make(qr_url(item), error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=int(request.args.get("schaal", 6)), border=2,
            xmldecl=False, svgns=True)
    return Response(buf.getvalue(), mimetype="image/svg+xml",
                    headers={"Cache-Control": "private, max-age=3600"})


@bp.route("/<int:id>/qr.png")
@login_required
def qr_png(id):
    item = db.get_or_404(Materieel, id)
    qr = segno.make(qr_url(item), error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=10, border=2)
    return Response(buf.getvalue(), mimetype="image/png", headers={
        "Content-Disposition": f'attachment; filename="QR-{item.code}.png"'})


@bp.route("/labels")
@login_required
def labels():
    ids = request.args.getlist("id", type=int)
    if ids:
        items = Materieel.query.filter(Materieel.id.in_(ids)).order_by(Materieel.code).all()
    else:
        items = gefilterde_query(request.args).order_by(Materieel.code).all()
    formaat = request.args.get("formaat", "a4-24")
    if formaat not in ("a4-24", "a4-12", "los"):
        formaat = "a4-24"

    def qr_data(item):
        return segno.make(qr_url(item), error="m").svg_data_uri(scale=4, border=1)

    return render_template("materieel/labels.html", items=items, formaat=formaat, qr_data=qr_data)


# ---------------------------------------------------------- import/export -- #

EXPORT_VELDEN = [
    ("code", "Code"), ("naam", "Naam"), ("categorie", "Categorie"), ("merk", "Merk"),
    ("model", "Type/model"), ("serienummer", "Serienummer"), ("kenteken", "Kenteken"),
    ("bouwjaar", "Bouwjaar"), ("status", "Status"), ("thuislocatie", "Thuislocatie"),
    ("huidige_locatie", "Huidige locatie"), ("eigendom", "Eigendom"),
    ("aankoopdatum", "Aankoopdatum"), ("aankoopwaarde", "Aankoopwaarde"),
    ("keuring_verplicht", "Keuringsplichtig"), ("keuring_interval_maanden", "Keuringsinterval (mnd)"),
    ("laatste_keuring", "Laatste keuring"), ("volgende_keuring", "Volgende keuring"),
    ("urenstand", "Urenstand"), ("aantal", "Aantal"), ("opmerkingen", "Opmerkingen"),
]


def _export_waarde(item, veld):
    if veld == "categorie":
        return item.categorie.naam if item.categorie else ""
    if veld == "thuislocatie":
        return item.thuislocatie.naam if item.thuislocatie else ""
    if veld == "huidige_locatie":
        return item.huidige_locatie.naam if item.huidige_locatie else ""
    if veld == "status":
        return item.status_label
    if veld == "eigendom":
        return item.eigendom_label
    waarde = getattr(item, veld)
    if isinstance(waarde, bool):
        return "ja" if waarde else "nee"
    if isinstance(waarde, date):
        return waarde.strftime("%d-%m-%Y")
    if waarde is None:
        return ""
    return str(waarde).replace(".", ",") if veld in ("aankoopwaarde", "urenstand") else waarde


@bp.route("/export.csv")
@login_required
def export():
    items = gefilterde_query(request.args).order_by(Materieel.code).all()
    buf = io.StringIO()
    buf.write("\ufeff")  # BOM zodat Excel UTF-8 herkent
    w = csv.writer(buf, delimiter=";")
    w.writerow([label for _, label in EXPORT_VELDEN])
    for item in items:
        w.writerow([_export_waarde(item, veld) for veld, _ in EXPORT_VELDEN])
    return Response(buf.getvalue(), mimetype="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="materieel-{date.today().isoformat()}.csv"'})


@bp.route("/importeren", methods=["GET", "POST"])
@login_required
@beheer_vereist
def importeren():
    resultaat = None
    if request.method == "POST":
        bestand = request.files.get("bestand")
        if not bestand or not bestand.filename:
            fout("Kies een CSV-bestand.")
            return redirect(url_for("materieel.importeren"))
        inhoud = bestand.read().decode("utf-8-sig", errors="replace")
        scheiding = ";" if inhoud.split("\n", 1)[0].count(";") >= inhoud.split("\n", 1)[0].count(",") else ","
        lezer = csv.DictReader(io.StringIO(inhoud), delimiter=scheiding)
        labels = {label.lower(): veld for veld, label in EXPORT_VELDEN}
        labels.update({veld: veld for veld, _ in EXPORT_VELDEN})
        status_lookup = {v.lower(): k for k, v in STATUSSEN.items()} | {k: k for k in STATUSSEN}
        eigendom_lookup = {v.lower(): k for k, v in EIGENDOM.items()} | {k: k for k in EIGENDOM}

        toegevoegd, bijgewerkt, fouten = 0, 0, []
        for regelnr, rij in enumerate(lezer, start=2):
            data = {labels.get((k or "").strip().lower()): (v or "").strip()
                    for k, v in rij.items() if labels.get((k or "").strip().lower())}
            if not data.get("naam") and not data.get("code"):
                continue
            try:
                item = None
                if data.get("code"):
                    item = Materieel.query.filter(
                        func.upper(Materieel.code) == data["code"].upper()).first()
                nieuw_item = item is None
                if nieuw_item:
                    if not data.get("naam"):
                        raise FormulierFout("naam ontbreekt")
                    item = Materieel(code=(data.get("code") or "").upper()
                                     or Materieel.volgende_code(current_app.config["CODE_PREFIX"]))
                    db.session.add(item)
                for veld in ("naam", "merk", "model", "serienummer", "kenteken", "opmerkingen"):
                    if data.get(veld):
                        setattr(item, veld, data[veld])
                if data.get("bouwjaar"):
                    item.bouwjaar = int(data["bouwjaar"])
                if data.get("aantal"):
                    item.aantal = int(data["aantal"])
                for veld in ("aankoopwaarde", "urenstand"):
                    if data.get(veld):
                        from decimal import Decimal
                        waarde = data[veld].replace("€", "").replace(" ", "")
                        if "," in waarde:
                            waarde = waarde.replace(".", "").replace(",", ".")
                        setattr(item, veld, Decimal(waarde))
                        if veld == "urenstand":
                            item.gebruikt_uren = True
                for veld in ("aankoopdatum", "laatste_keuring", "volgende_keuring"):
                    if data.get(veld):
                        setattr(item, veld, parse_datum(data[veld]))
                if data.get("keuring_verplicht"):
                    item.keuring_verplicht = data["keuring_verplicht"].lower() in ("ja", "1", "true", "j", "yes")
                if data.get("keuring_interval_maanden"):
                    item.keuring_interval_maanden = int(data["keuring_interval_maanden"])
                if data.get("status"):
                    item.status = status_lookup.get(data["status"].lower(), item.status or "beschikbaar")
                if data.get("eigendom"):
                    item.eigendom = eigendom_lookup.get(data["eigendom"].lower(), "eigen")
                if data.get("categorie"):
                    cat = Categorie.query.filter(func.lower(Categorie.naam) == data["categorie"].lower()).first()
                    if not cat:
                        cat = Categorie(naam=data["categorie"])
                        db.session.add(cat)
                        db.session.flush()
                    item.categorie_id = cat.id
                for veld in ("thuislocatie", "huidige_locatie"):
                    if data.get(veld):
                        loc = Locatie.query.filter(func.lower(Locatie.naam) == data[veld].lower()).first()
                        if not loc:
                            loc = Locatie(naam=data[veld], type="werf")
                            db.session.add(loc)
                            db.session.flush()
                        setattr(item, veld + "_id", loc.id)
                if not item.huidige_locatie_id:
                    item.huidige_locatie_id = item.thuislocatie_id
                if item.keuring_verplicht and not item.volgende_keuring:
                    item.herbereken_keuring()
                db.session.flush()
                log("geïmporteerd" if nieuw_item else "bijgewerkt via import", item)
                if nieuw_item:
                    toegevoegd += 1
                else:
                    bijgewerkt += 1
            except (ValueError, ArithmeticError, FormulierFout) as e:
                db.session.rollback()
                fouten.append(f"Regel {regelnr}: {e}")
                continue
            db.session.commit()
        resultaat = dict(toegevoegd=toegevoegd, bijgewerkt=bijgewerkt, fouten=fouten)
    return render_template("materieel/importeren.html", resultaat=resultaat, velden=EXPORT_VELDEN)
