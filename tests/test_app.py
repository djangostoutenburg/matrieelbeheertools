from datetime import date, timedelta

from app.extensions import db
from app.models import Gebruiker, Logboek, Materieel, Melding, Reservering, Uitgifte

from .conftest import inloggen


def beschikbaar_item():
    return Materieel.query.filter_by(status="beschikbaar").filter(
        (Materieel.keuring_verplicht.is_(False))).first()


def test_inloggen_vereist(client):
    r = client.get("/")
    assert r.status_code == 302
    assert "/inloggen" in r.headers["Location"]


def test_onjuist_wachtwoord(client):
    r = inloggen(client, "beheer@voorbeeld.nl", "fout")
    assert "Onjuist" in r.get_data(as_text=True)


def test_alle_paginas_beheerder(beheerder, app):
    item = Materieel.query.first()
    melding = Melding.query.first()
    paginas = [
        "/", "/materieel/", "/materieel/?status=uitgegeven", "/materieel/?keuring=verlopen",
        "/materieel/?q=stihl&sort=naam", f"/materieel/{item.id}",
        *[f"/materieel/{item.id}?tab={t}" for t in ("uitgiftes", "onderhoud", "meldingen", "reserveringen")],
        f"/materieel/{item.id}/bewerken", "/materieel/nieuw", f"/materieel/nieuw?kopie={item.id}",
        f"/materieel/{item.id}/qr.svg", f"/materieel/{item.id}/qr.png",
        "/materieel/labels", "/materieel/labels?formaat=a4-12", f"/materieel/labels?id={item.id}&formaat=los",
        "/materieel/export.csv", "/materieel/importeren",
        "/uitgifte/", "/uitgifte/?filter=te-laat", "/uitgifte/?filter=alle", "/uitgifte/snel",
        "/onderhoud/", "/onderhoud/?dagen=90", f"/onderhoud/materieel/{item.id}/registreren",
        "/meldingen/", "/meldingen/?status=alle", f"/meldingen/{melding.id}",
        f"/meldingen/materieel/{item.id}/nieuw",
        "/reserveringen/", f"/reserveringen/materieel/{item.id}/nieuw",
        "/scan", f"/q/{item.qr_token}", f"/scan/zoek?code={item.code}",
        "/beheer/", "/beheer/locaties/", "/beheer/categorieen/", "/beheer/relaties/", "/beheer/projecten/",
        "/beheer/locaties/nieuw", "/beheer/projecten/1", "/beheer/gebruikers/", "/beheer/gebruikers/1",
        "/beheer/gebruikers/nieuw", "/beheer/logboek", "/beheer/logboek?van=2020-01-01&tot=2030-01-01",
        "/rapportage/", "/rapportage/uitgiftes.csv", "/rapportage/onderhoud.csv", "/profiel",
    ]
    for pad in paginas:
        r = beheerder.get(pad)
        assert r.status_code in (200, 302), f"{pad} gaf {r.status_code}"


def test_qr_publiek_zonder_login(client, app):
    item = Materieel.query.first()
    r = client.get(f"/q/{item.qr_token}")
    assert r.status_code == 200
    tekst = r.get_data(as_text=True)
    assert item.code in tekst
    assert "Inloggen om te registreren" in tekst
    # Geen gevoelige gegevens publiek
    assert "Aankoopwaarde" not in tekst


def test_qr_onbekend(client):
    assert client.get("/q/bestaatniet").status_code == 404


def test_scan_zoek_met_url(beheerder, app):
    item = Materieel.query.first()
    r = beheerder.get(f"/scan/zoek?code=https://elders.nl/q/{item.qr_token}")
    assert r.status_code == 302
    assert f"/q/{item.qr_token}" in r.headers["Location"]


def test_uitgifte_en_inname_cyclus(beheerder, app):
    item = beschikbaar_item()
    medewerker = Gebruiker.query.filter_by(rol="medewerker").first()
    r = beheerder.post(f"/uitgifte/materieel/{item.id}", data={
        "medewerker_id": medewerker.id, "verwacht_retour": (date.today() + timedelta(days=3)).isoformat(),
    })
    assert r.status_code == 302
    db.session.refresh(item)
    assert item.status == "uitgegeven"
    assert item.open_uitgifte.medewerker_id == medewerker.id

    # Dubbele uitgifte niet mogelijk
    r = beheerder.post(f"/uitgifte/materieel/{item.id}", data={"medewerker_id": medewerker.id},
                       follow_redirects=True)
    assert "al uitgegeven" in r.get_data(as_text=True) or "kan niet worden uitgegeven" in r.get_data(as_text=True)

    r = beheerder.post(f"/uitgifte/materieel/{item.id}/innemen", data={"conditie": "goed"})
    assert r.status_code == 302
    db.session.refresh(item)
    assert item.status == "beschikbaar"
    assert item.open_uitgifte is None


def test_inname_beschadigd_maakt_melding(beheerder, app):
    item = beschikbaar_item()
    beheerder.post(f"/uitgifte/materieel/{item.id}", data={"medewerker_id": 3})
    beheerder.post(f"/uitgifte/materieel/{item.id}/innemen",
                   data={"conditie": "beschadigd", "opmerking": "Kap gebroken"})
    db.session.refresh(item)
    assert item.status == "defect"
    assert Melding.query.filter_by(materieel_id=item.id, omschrijving="Kap gebroken").count() == 1


def test_medewerker_neemt_mee_via_qr(medewerker, app):
    item = beschikbaar_item()
    gebruiker = Gebruiker.query.filter_by(email="medewerker@voorbeeld.nl").first()
    r = medewerker.post(f"/uitgifte/materieel/{item.id}", data={"bron": "qr", "medewerker_id": 1})
    assert r.status_code == 302
    assert f"/q/{item.qr_token}" in r.headers["Location"]
    db.session.refresh(item)
    # Medewerker kan alleen op eigen naam uitgeven
    assert item.open_uitgifte.medewerker_id == gebruiker.id
    log = Logboek.query.filter_by(materieel_id=item.id, actie="uitgegeven").order_by(Logboek.id.desc()).first()
    assert log.via_qr


def test_medewerker_geen_beheer(medewerker):
    assert medewerker.get("/beheer/").status_code == 403
    assert medewerker.get("/materieel/nieuw").status_code == 403
    assert medewerker.get("/rapportage/").status_code == 403


def test_medewerker_kan_ander_zijn_uitgifte_niet_innemen(medewerker, app):
    andermans = Uitgifte.query.filter(Uitgifte.retour_op.is_(None)).join(Gebruiker, Uitgifte.medewerker_id == Gebruiker.id) \
        .filter(Gebruiker.email != "medewerker@voorbeeld.nl").first()
    if andermans:
        r = medewerker.post(f"/uitgifte/materieel/{andermans.materieel_id}/innemen", data={"conditie": "goed"})
        assert r.status_code == 403


def test_verlopen_keuring_blokkeert_uitgifte(beheerder, app):
    item = beschikbaar_item()
    item.keuring_verplicht = True
    item.volgende_keuring = date.today() - timedelta(days=1)
    db.session.commit()
    r = beheerder.post(f"/uitgifte/materieel/{item.id}", data={"medewerker_id": 3}, follow_redirects=True)
    assert "verlopen" in r.get_data(as_text=True)
    db.session.refresh(item)
    assert item.status == "beschikbaar"


def test_keuring_registreren_zet_volgende_datum(beheerder, app):
    item = beschikbaar_item()
    item.keuring_verplicht = True
    item.keuring_interval_maanden = 12
    item.volgende_keuring = date.today() - timedelta(days=5)
    db.session.commit()
    vandaag = date.today()
    r = beheerder.post(f"/onderhoud/materieel/{item.id}/registreren", data={
        "soort": "keuring", "datum": vandaag.isoformat(), "resultaat": "goedgekeurd", "kosten": "35,00"})
    assert r.status_code == 302
    db.session.refresh(item)
    assert item.laatste_keuring == vandaag
    assert item.volgende_keuring > vandaag + timedelta(days=360)
    assert item.keuring_status == "ok"


def test_afgekeurd_zet_defect(beheerder, app):
    item = beschikbaar_item()
    beheerder.post(f"/onderhoud/materieel/{item.id}/registreren", data={
        "soort": "keuring", "datum": date.today().isoformat(), "resultaat": "afgekeurd"})
    db.session.refresh(item)
    assert item.status == "defect"


def test_materieel_aanmaken_en_bewerken(beheerder, app):
    r = beheerder.post("/materieel/nieuw", data={
        "naam": "Testmaaier", "merk": "Honda", "aankoopwaarde": "1.250,50",
        "keuring_verplicht": "1", "keuring_interval_maanden": "12",
        "laatste_keuring": date.today().isoformat()})
    assert r.status_code == 302
    item = Materieel.query.filter_by(naam="Testmaaier").one()
    assert item.code.startswith("MB-")
    assert str(item.aankoopwaarde) == "1250.50"
    assert item.volgende_keuring is not None

    r = beheerder.post(f"/materieel/{item.id}/bewerken", data={"naam": "Testmaaier 2", "code": item.code})
    assert r.status_code == 302
    db.session.refresh(item)
    assert item.naam == "Testmaaier 2"


def test_dubbele_code_geweigerd(beheerder, app):
    bestaand = Materieel.query.first()
    r = beheerder.post("/materieel/nieuw", data={"naam": "X", "code": bestaand.code.lower()},
                       follow_redirects=True)
    assert "al in gebruik" in r.get_data(as_text=True)


def test_reservering_overlap(beheerder, app):
    item = beschikbaar_item()
    van = date.today() + timedelta(days=30)
    r1 = beheerder.post(f"/reserveringen/materieel/{item.id}/nieuw",
                        data={"van": van.isoformat(), "tot": (van + timedelta(days=2)).isoformat()})
    assert r1.status_code == 302
    r2 = beheerder.post(f"/reserveringen/materieel/{item.id}/nieuw",
                        data={"van": (van + timedelta(days=1)).isoformat(),
                              "tot": (van + timedelta(days=4)).isoformat()}, follow_redirects=True)
    assert "al een reservering" in r2.get_data(as_text=True)
    assert Reservering.query.filter_by(materieel_id=item.id, van=van).count() == 1


def test_snelle_uitgifte(beheerder, app):
    items = Materieel.query.filter_by(status="beschikbaar", keuring_verplicht=False).limit(3).all()
    codes = "\n".join([items[0].code, items[1].code.lower(), f"https://x/q/{items[2].qr_token}", "ONBEKEND-1"])
    r = beheerder.post("/uitgifte/snel", data={"codes": codes, "medewerker_id": 3}, follow_redirects=True)
    tekst = r.get_data(as_text=True)
    assert "3 stuk(s) uitgegeven" in tekst
    assert "onbekende code" in tekst


def test_csv_import(beheerder, app):
    import io
    csv = "Code;Naam;Categorie;Merk;Aankoopwaarde;Thuislocatie;Keuringsplichtig;Laatste keuring\n" \
          "IMP-1;Bladblazer;Nieuwe categorie;Echo;499,00;Nieuwe werf;ja;01-03-2026\n" \
          ";Kruiwagen;;;;;;\n" \
          "IMP-3;;;;;;;\n"
    r = beheerder.post("/materieel/importeren", data={"bestand": (io.BytesIO(csv.encode()), "import.csv")},
                       content_type="multipart/form-data")
    tekst = r.get_data(as_text=True)
    assert "2 toegevoegd" in tekst
    item = Materieel.query.filter_by(code="IMP-1").one()
    assert item.categorie.naam == "Nieuwe categorie"
    assert item.thuislocatie.naam == "Nieuwe werf"
    assert item.keuring_verplicht


def test_csrf_actief(app):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    r = client.post("/inloggen", data={"email": "beheer@voorbeeld.nl", "wachtwoord": "welkom123"})
    assert r.status_code == 400


def test_open_redirect_geblokkeerd(client):
    r = client.post("/inloggen?next=https://kwaadaardig.nl",
                    data={"email": "beheer@voorbeeld.nl", "wachtwoord": "welkom123"})
    assert "kwaadaardig" not in r.headers["Location"]


def test_paginas_medewerker_en_lezer(client, app):
    item = Materieel.query.filter(Materieel.status == "uitgegeven").first()
    for email in ("medewerker@voorbeeld.nl", "l.degroot@voorbeeld.nl"):
        client.get("/")  # sessie aanmaken
        inloggen(client, email)
        for pad in ["/", "/materieel/", f"/materieel/{item.id}", f"/q/{item.qr_token}", "/uitgifte/",
                    "/uitgifte/?filter=mijn", "/onderhoud/", "/meldingen/", "/reserveringen/", "/scan", "/profiel"]:
            r = client.get(pad)
            assert r.status_code == 200, f"{email} {pad} gaf {r.status_code}"
        client.post("/uitloggen")
    # Lezer mag niets muteren
    inloggen(client, "l.degroot@voorbeeld.nl")
    assert client.get(f"/uitgifte/materieel/{item.id}").status_code == 403
    assert client.get(f"/meldingen/materieel/{item.id}/nieuw").status_code == 403
