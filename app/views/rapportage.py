import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from flask import Blueprint, Response, render_template, request
from flask_login import login_required
from sqlalchemy import func

from ..extensions import db
from ..helpers import FormulierFout, beheer_vereist, parse_datum
from ..models import (Categorie, Locatie, Materieel, Onderhoud, Project,
                      Uitgifte)

bp = Blueprint("rapportage", __name__, url_prefix="/rapportage")


def _periode():
    vandaag = date.today()
    try:
        van = parse_datum(request.args.get("van")) or date(vandaag.year, 1, 1)
        tot = parse_datum(request.args.get("tot")) or vandaag
    except FormulierFout:
        van, tot = date(vandaag.year, 1, 1), vandaag
    if tot < van:
        van, tot = tot, van
    return van, tot


def _overlap_dagen(start: datetime, eind: datetime | None, van: date, tot: date) -> int:
    begin = max(start.date(), van)
    einde = min((eind.date() if eind else date.today()), tot)
    return max((einde - begin).days + 1, 0)


@bp.route("/")
@login_required
@beheer_vereist
def index():
    van, tot = _periode()
    van_dt, tot_dt = datetime.combine(van, time.min), datetime.combine(tot, time.max)

    # Bestand per categorie
    per_categorie = (
        db.session.query(Categorie.naam, func.count(Materieel.id), func.sum(Materieel.aankoopwaarde))
        .select_from(Materieel).outerjoin(Categorie)
        .filter(Materieel.status != "afgeschreven")
        .group_by(Categorie.naam).order_by(Categorie.naam).all()
    )
    per_locatie = (
        db.session.query(Locatie.naam, func.count(Materieel.id))
        .select_from(Materieel).outerjoin(Locatie, Materieel.huidige_locatie_id == Locatie.id)
        .filter(Materieel.status != "afgeschreven")
        .group_by(Locatie.naam).order_by(func.count(Materieel.id).desc()).all()
    )
    totaal_waarde = sum((w or Decimal(0)) for _, _, w in per_categorie)

    # Inzet in de periode
    uitgiftes = Uitgifte.query.filter(Uitgifte.uitgifte_op <= tot_dt,
                                      (Uitgifte.retour_op.is_(None)) | (Uitgifte.retour_op >= van_dt)).all()
    periode_dagen = (tot - van).days + 1
    inzet = {}
    per_project = {}
    for u in uitgiftes:
        dagen = _overlap_dagen(u.uitgifte_op, u.retour_op, van, tot)
        r = inzet.setdefault(u.materieel, {"keer": 0, "dagen": 0})
        r["keer"] += 1
        r["dagen"] += dagen
        sleutel = str(u.project) if u.project else "Zonder project"
        p = per_project.setdefault(sleutel, {"keer": 0, "dagen": 0, "huurwaarde": Decimal(0)})
        p["keer"] += 1
        p["dagen"] += dagen
        if u.materieel.huurprijs_per_dag:
            p["huurwaarde"] += u.materieel.huurprijs_per_dag * dagen
    inzet_lijst = sorted(
        ({"item": m, **v, "bezetting": min(100, round(100 * v["dagen"] / periode_dagen))}
         for m, v in inzet.items()), key=lambda r: r["dagen"], reverse=True)

    # Onderhoudskosten in de periode
    kosten = (
        db.session.query(Onderhoud.soort, func.count(Onderhoud.id), func.sum(Onderhoud.kosten))
        .filter(Onderhoud.datum >= van, Onderhoud.datum <= tot)
        .group_by(Onderhoud.soort).all()
    )
    duurste = (
        db.session.query(Materieel, func.sum(Onderhoud.kosten).label("totaal"))
        .join(Onderhoud).filter(Onderhoud.datum >= van, Onderhoud.datum <= tot)
        .group_by(Materieel.id).order_by(func.sum(Onderhoud.kosten).desc()).limit(10).all()
    )
    ongebruikt = (Materieel.query
                  .filter(Materieel.status == "beschikbaar",
                          ~Materieel.id.in_(db.session.query(Uitgifte.materieel_id)
                                            .filter(Uitgifte.uitgifte_op >= datetime.combine(
                                                date.today() - timedelta(days=180), time.min))))
                  .order_by(Materieel.code).limit(50).all())

    return render_template(
        "rapportage/index.html", van=van, tot=tot, per_categorie=per_categorie,
        per_locatie=per_locatie, totaal_waarde=totaal_waarde, inzet=inzet_lijst[:25],
        per_project=sorted(per_project.items(), key=lambda kv: kv[1]["dagen"], reverse=True),
        kosten=kosten, duurste=duurste, ongebruikt=ongebruikt,
        projecten=Project.query.order_by(Project.nummer).all(),
    )


def _csv(naam, kop, rijen):
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf, delimiter=";")
    w.writerow(kop)
    w.writerows(rijen)
    return Response(buf.getvalue(), mimetype="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{naam}-{date.today().isoformat()}.csv"'})


def _d(waarde, fmt="%d-%m-%Y"):
    return waarde.strftime(fmt) if waarde else ""


def _n(waarde):
    return str(waarde).replace(".", ",") if waarde is not None else ""


@bp.route("/uitgiftes.csv")
@login_required
@beheer_vereist
def export_uitgiftes():
    van, tot = _periode()
    rijen = (Uitgifte.query
             .filter(Uitgifte.uitgifte_op >= datetime.combine(van, time.min),
                     Uitgifte.uitgifte_op <= datetime.combine(tot, time.max))
             .order_by(Uitgifte.uitgifte_op).all())
    return _csv("uitgiftes", [
        "Code", "Materieel", "Uitgegeven aan", "Project", "Bestemming", "Uitgegeven op",
        "Uitgegeven door", "Verwacht retour", "Retour op", "Ingenomen door", "Conditie",
        "Uren uit", "Uren in", "Opmerking uit", "Opmerking in",
    ], [[
        u.materieel.code, u.materieel.naam, str(u.ontvanger or ""), str(u.project or ""),
        str(u.bestemming or ""), _d(u.uitgifte_op, "%d-%m-%Y %H:%M"), str(u.uitgegeven_door or ""),
        _d(u.verwacht_retour), _d(u.retour_op, "%d-%m-%Y %H:%M"), str(u.ingenomen_door or ""),
        u.conditie_label, _n(u.urenstand_uit), _n(u.urenstand_in), u.opmerking_uit or "",
        u.opmerking_in or "",
    ] for u in rijen])


@bp.route("/onderhoud.csv")
@login_required
@beheer_vereist
def export_onderhoud():
    van, tot = _periode()
    rijen = (Onderhoud.query.filter(Onderhoud.datum >= van, Onderhoud.datum <= tot)
             .order_by(Onderhoud.datum).all())
    return _csv("onderhoud", [
        "Code", "Materieel", "Soort", "Datum", "Resultaat", "Certificaat", "Uitgevoerd door",
        "Werkplaats", "Omschrijving", "Kosten", "Urenstand", "Geregistreerd door",
    ], [[
        o.materieel.code, o.materieel.naam, o.soort_label, _d(o.datum), o.resultaat_label,
        o.certificaatnummer or "", o.uitgevoerd_door or "", str(o.werkplaats or ""),
        o.omschrijving or "", _n(o.kosten), _n(o.urenstand), str(o.geregistreerd_door or ""),
    ] for o in rijen])
