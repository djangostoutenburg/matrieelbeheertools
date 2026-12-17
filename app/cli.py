"""Beheercommando's: `flask --app run <commando>`."""
import random
from datetime import date, datetime, timedelta
from decimal import Decimal

import click

from .extensions import db
from .models import (Categorie, Gebruiker, Locatie, Logboek, Materieel,
                     Melding, Onderhoud, Project, Relatie, Reservering,
                     Uitgifte)


def registreer_commandos(app):

    @app.cli.command("init-db")
    def init_db():
        """Maak de databasetabellen aan."""
        db.create_all()
        click.echo("Database aangemaakt.")

    @app.cli.command("maak-beheerder")
    @click.option("--naam", prompt="Naam")
    @click.option("--email", prompt="E-mailadres")
    @click.password_option("--wachtwoord", prompt="Wachtwoord")
    def maak_beheerder(naam, email, wachtwoord):
        """Maak een beheerdersaccount aan."""
        if Gebruiker.query.filter_by(email=email.lower()).first():
            raise click.ClickException("Dit e-mailadres bestaat al.")
        if len(wachtwoord) < 8:
            raise click.ClickException("Wachtwoord moet minimaal 8 tekens bevatten.")
        g = Gebruiker(naam=naam, email=email.lower(), rol="beheerder", actief=True)
        g.set_wachtwoord(wachtwoord)
        db.session.add(g)
        db.session.commit()
        click.echo(f"Beheerder {naam} aangemaakt.")

    @app.cli.command("demo-data")
    @click.option("--wis", is_flag=True, help="Wis eerst alle bestaande gegevens.")
    def demo_data(wis):
        """Vul de database met voorbeeldgegevens voor een groenbedrijf / gemeentewerf."""
        if wis:
            db.drop_all()
            db.create_all()
        elif Materieel.query.first():
            raise click.ClickException("Er staan al gegevens in de database. Gebruik --wis om te overschrijven.")
        vul_demo_data()
        click.echo("Voorbeeldgegevens geladen.")
        click.echo("  Beheerder:  beheer@voorbeeld.nl / welkom123")
        click.echo("  Magazijn:   magazijn@voorbeeld.nl / welkom123")
        click.echo("  Medewerker: medewerker@voorbeeld.nl / welkom123")


def vul_demo_data():
    rnd = random.Random(42)
    vandaag = date.today()

    locaties = {
        "werf": Locatie(naam="Gemeentewerf Noord", type="werf", adres="Industrieweg 12",
                        postcode="1234 AB", plaats="Voorbeeldstad", contactpersoon="P. de Vries",
                        telefoon="010-1234567"),
        "depot": Locatie(naam="Depot Zuid", type="depot", adres="Havenstraat 4", plaats="Voorbeeldstad"),
        "magazijn": Locatie(naam="Centraal magazijn", type="magazijn", adres="Industrieweg 12a",
                            plaats="Voorbeeldstad"),
        "bus1": Locatie(naam="Bus 12 (VZ-123-B)", type="voertuig"),
        "park": Locatie(naam="Bouwplaats Stadspark", type="bouwplaats", plaats="Voorbeeldstad"),
    }
    db.session.add_all(locaties.values())

    cats = {
        "hand": Categorie(naam="Handgereedschap", omschrijving="Schoppen, harken, snoeischaren"),
        "motor": Categorie(naam="Motorisch handgereedschap",
                           omschrijving="Bosmaaiers, kettingzagen, bladblazers, heggenscharen",
                           onderhoud_interval_maanden=12),
        "accu": Categorie(naam="Accugereedschap", omschrijving="Accu-heggenscharen, -blazers, laders",
                          keuring_verplicht=True, keuring_interval_maanden=12),
        "machine": Categorie(naam="Machines", omschrijving="Maaiers, minigravers, shovels, versnipperaars",
                             onderhoud_interval_maanden=12),
        "aanhanger": Categorie(naam="Aanhangers", keuring_verplicht=True, keuring_interval_maanden=24),
        "hijs": Categorie(naam="Hijs- en hefmiddelen", omschrijving="Hoogwerkers, kettingen, bandslings",
                          keuring_verplicht=True, keuring_interval_maanden=12),
        "pbm": Categorie(naam="PBM / valbeveiliging", omschrijving="Harnassen, lijnen, kettingzaagbroeken",
                         keuring_verplicht=True, keuring_interval_maanden=12),
        "verkeer": Categorie(naam="Verkeersmaatregelen", omschrijving="Borden, pionnen, hekken, flitsers"),
    }
    db.session.add_all(cats.values())

    relaties = {
        "dealer": Relatie(naam="Groentechniek Dealer B.V.", type="leverancier", contactpersoon="J. Bakker",
                          telefoon="020-7654321", email="service@voorbeeld-dealer.nl"),
        "verhuur": Relatie(naam="Materieelverhuur West", type="verhuurder", telefoon="030-1112233"),
        "keuring": Relatie(naam="Keuringsdienst Techniek", type="werkplaats",
                           opmerkingen="NEN 3140 en hijskeuringen"),
        "onder": Relatie(naam="Hoveniersbedrijf Jansen", type="onderaannemer", contactpersoon="K. Jansen",
                         telefoon="06-12345678"),
        "gemeente": Relatie(naam="Gemeente Voorbeeldstad", type="gemeente",
                            contactpersoon="Afdeling Openbare Ruimte"),
    }
    db.session.add_all(relaties.values())
    db.session.flush()

    projecten = [
        Project(nummer="2026-014", naam="Onderhoud openbaar groen wijk Noord",
                opdrachtgever=relaties["gemeente"], werklocatie="Wijk Noord", startdatum=date(vandaag.year, 1, 1)),
        Project(nummer="2026-022", naam="Herinrichting Stadspark", opdrachtgever=relaties["gemeente"],
                werklocatie="Stadspark", startdatum=vandaag - timedelta(days=60)),
        Project(nummer="2026-031", naam="Boomonderhoud lanen", opdrachtgever=relaties["gemeente"],
                werklocatie="Diverse lanen"),
    ]
    db.session.add_all(projecten)

    gebruikers = []
    for naam, email, rol, functie in [
        ("Anna Beheerder", "beheer@voorbeeld.nl", "beheerder", "Materieelbeheerder"),
        ("Mark Magazijn", "magazijn@voorbeeld.nl", "magazijn", "Magazijnmedewerker"),
        ("Sander Medewerker", "medewerker@voorbeeld.nl", "medewerker", "Hovenier"),
        ("Fatima El Amrani", "f.elamrani@voorbeeld.nl", "medewerker", "Boomverzorger"),
        ("Tom Visser", "t.visser@voorbeeld.nl", "medewerker", "Uitvoerder"),
        ("Lisa de Groot", "l.degroot@voorbeeld.nl", "lezer", "Werkvoorbereider"),
    ]:
        g = Gebruiker(naam=naam, email=email, rol=rol, functie=functie, actief=True,
                      standaard_locatie=locaties["werf"])
        g.set_wachtwoord("welkom123")
        gebruikers.append(g)
    db.session.add_all(gebruikers)
    db.session.flush()

    lijst = [
        # naam, cat, merk, model, aantal, waarde, uren, loc
        ("Bosmaaier", "motor", "Stihl", "FS 461 C-EM", 4, 1150, True, "werf"),
        ("Kettingzaag", "motor", "Stihl", "MS 261 C-M", 3, 890, False, "werf"),
        ("Kettingzaag tophandle", "motor", "Husqvarna", "T540i XP", 2, 760, False, "werf"),
        ("Bladblazer rug", "motor", "Stihl", "BR 800 C-E", 3, 720, False, "depot"),
        ("Heggenschaar", "motor", "Stihl", "HS 82 R", 2, 640, False, "werf"),
        ("Accu-heggenschaar", "accu", "Stihl", "HSA 140 R", 3, 520, False, "werf"),
        ("Accu-bladblazer", "accu", "Husqvarna", "550iBTX", 2, 610, False, "depot"),
        ("Snellader", "accu", "Stihl", "AL 500", 3, 180, False, "werf"),
        ("Zitmaaier", "machine", "John Deere", "X950R", 1, 18500, True, "werf"),
        ("Cirkelmaaier", "machine", "Iseki", "SF 371", 1, 32000, True, "depot"),
        ("Minigraver", "machine", "Kubota", "U17-3", 1, 29500, True, "werf"),
        ("Takkenversnipperaar", "machine", "Timberwolf", "TW 230DHB", 1, 24800, True, "depot"),
        ("Stobbenfrees", "machine", "Laski", "F 360", 1, 12600, True, "werf"),
        ("Aanhanger 2-asser", "aanhanger", "Hapert", "Cobalt HM-2", 2, 4900, False, "werf"),
        ("Plateauwagen", "aanhanger", "Humbaur", "HT 307121", 1, 6200, False, "depot"),
        ("Rupshoogwerker", "hijs", "Teupen", "Leo 23GT", 1, 98000, True, "werf"),
        ("Valharnas", "pbm", "Petzl", "Sequoia", 4, 310, False, "magazijn"),
        ("Klimlijn 45m", "pbm", "Teufelberger", "Drenaline", 3, 240, False, "magazijn"),
        ("Bandslings set", "hijs", "SpanSet", "1t-4t", 2, 150, False, "magazijn"),
        ("Afzethekken (set 10)", "verkeer", "Heras", "Mobiel", 3, 1250, False, "depot"),
        ("Verkeersbord set 'werk in uitvoering'", "verkeer", "Nijdam", "A1/J16", 4, 380, False, "depot"),
        ("Pylonen (set 20)", "verkeer", "", "75 cm", 3, 210, False, "depot"),
        ("Bladzuiger op aanhanger", "machine", "Billy Goat", "DL1802V", 1, 7800, True, "depot"),
        ("Grondboor", "motor", "Stihl", "BT 131", 1, 980, False, "werf"),
        ("Kruiwagen", "hand", "Altrad", "Fort 100L", 6, 95, False, "werf"),
        ("Snoeigereedschap set", "hand", "Felco / Silky", "diverse", 8, 160, False, "magazijn"),
    ]
    items = []
    nummer = 1
    for naam, cat, merk, model, aantal, waarde, uren, loc in lijst:
        for i in range(aantal):
            c = cats[cat]
            aankoop = vandaag - timedelta(days=rnd.randint(120, 2200))
            m = Materieel(
                code=f"MB-{nummer:05d}", naam=naam, categorie=c, merk=merk or None, model=model,
                serienummer=f"{(merk or 'X')[:2].upper()}{rnd.randint(100000, 999999)}",
                bouwjaar=aankoop.year, thuislocatie=locaties[loc], huidige_locatie=locaties[loc],
                eigendom="huur" if naam == "Rupshoogwerker" else "eigen",
                leverancier=relaties["verhuur"] if naam == "Rupshoogwerker" else relaties["dealer"],
                aankoopdatum=aankoop, aankoopwaarde=Decimal(waarde),
                huurprijs_per_dag=Decimal(round(waarde / 250 + 5)),
                keuring_verplicht=c.keuring_verplicht, keuring_interval_maanden=c.keuring_interval_maanden,
                onderhoud_interval_maanden=c.onderhoud_interval_maanden,
                gebruikt_uren=uren, urenstand=Decimal(rnd.randint(40, 2400)) if uren else None,
                kenteken=f"WT-{rnd.randint(10, 99)}-{rnd.choice('BDFGHJ')}{rnd.choice('KLNPRS')}"
                if cat == "aanhanger" else None,
            )
            if m.keuring_verplicht:
                # Spreid de keuringsdata zodat er verlopen en binnenkort te keuren stukken zijn.
                m.laatste_keuring = vandaag - timedelta(days=rnd.randint(200, 420))
                m.herbereken_keuring()
            if m.onderhoud_interval_maanden:
                m.volgend_onderhoud = vandaag + timedelta(days=rnd.randint(-20, 200))
            items.append(m)
            nummer += 1
    db.session.add_all(items)
    db.session.flush()

    medewerkers = [g for g in gebruikers if g.rol == "medewerker"]
    beheerder = gebruikers[1]

    # Historische en openstaande uitgiftes
    for m in rnd.sample(items, 30):
        if m.keuring_status == "verlopen":
            continue
        for _ in range(rnd.randint(1, 4)):
            start = datetime.combine(vandaag - timedelta(days=rnd.randint(20, 300)), datetime.min.time()) \
                + timedelta(hours=7, minutes=rnd.randint(0, 90))
            eind = start + timedelta(days=rnd.randint(1, 14), hours=8)
            u = Uitgifte(materieel=m, medewerker=rnd.choice(medewerkers), project=rnd.choice(projecten),
                         uitgifte_op=start, uitgegeven_door=beheerder, verwacht_retour=eind.date(),
                         retour_op=eind, ingenomen_door=beheerder, retour_locatie=m.thuislocatie,
                         conditie=rnd.choice(["goed", "goed", "goed", "vuil"]))
            db.session.add(u)
    open_items = [m for m in items if m.keuring_status != "verlopen"]
    for i, m in enumerate(rnd.sample(open_items, 12)):
        start = datetime.combine(vandaag - timedelta(days=rnd.randint(0, 12)), datetime.min.time()) \
            + timedelta(hours=7, minutes=15)
        if i < 9:
            u = Uitgifte(materieel=m, medewerker=rnd.choice(medewerkers), project=rnd.choice(projecten),
                         bestemming=locaties["park"] if i % 3 == 0 else locaties["bus1"],
                         uitgifte_op=start, uitgegeven_door=beheerder,
                         verwacht_retour=vandaag + timedelta(days=rnd.randint(-4, 10)))
        else:
            u = Uitgifte(materieel=m, relatie=relaties["onder"], project=projecten[1],
                         uitgifte_op=start, uitgegeven_door=beheerder,
                         verwacht_retour=vandaag + timedelta(days=rnd.randint(-2, 20)),
                         opmerking_uit="Uitgeleend aan onderaannemer, retour na oplevering fase 1")
        m.status = "uitgegeven"
        if u.bestemming:
            m.huidige_locatie = u.bestemming
        db.session.add(u)
        db.session.add(Logboek(gebruiker=beheerder, materieel=m, actie="uitgegeven",
                               tijdstip=start, details=f"Aan {u.ontvanger}"))

    # Onderhoud en keuringen
    for m in items:
        if m.keuring_verplicht and m.laatste_keuring:
            db.session.add(Onderhoud(materieel=m, soort="keuring", datum=m.laatste_keuring,
                                     werkplaats=relaties["keuring"], resultaat="goedgekeurd",
                                     certificaatnummer=f"K{rnd.randint(10000, 99999)}",
                                     kosten=Decimal(rnd.choice([25, 35, 45, 120])),
                                     geregistreerd_door=beheerder))
        if m.categorie in (cats["motor"], cats["machine"]) and rnd.random() < 0.6:
            d = vandaag - timedelta(days=rnd.randint(10, 300))
            db.session.add(Onderhoud(materieel=m, soort=rnd.choice(["onderhoud", "reparatie"]), datum=d,
                                     werkplaats=relaties["dealer"],
                                     omschrijving=rnd.choice(["Jaarlijkse beurt, bougie en luchtfilter vervangen",
                                                              "Messen geslepen", "Koppeling vervangen",
                                                              "Startkoord vervangen", "Olie en filters vervangen"]),
                                     kosten=Decimal(rnd.randint(40, 650)), geregistreerd_door=beheerder))

    # Meldingen
    beschikbaar = [m for m in items if m.status == "beschikbaar"]
    m1, m2, m3 = rnd.sample(beschikbaar, 3)
    m1.status = "defect"
    db.session.add(Melding(materieel=m1, soort="defect", ernst="hoog", gemeld_door=medewerkers[0],
                           omschrijving="Start niet meer, lijkt brandstoftoevoer.",
                           gemeld_op=datetime.now() - timedelta(days=2)))
    db.session.add(Melding(materieel=m2, soort="schade", ernst="laag", gemeld_door=medewerkers[1],
                           omschrijving="Beschermkap gescheurd, werkt verder normaal."))
    m3.status = "onderhoud"
    db.session.add(Melding(materieel=m3, soort="defect", ernst="middel", status="behandeling",
                           gemeld_door=medewerkers[2], omschrijving="Lekt hydraulische olie.",
                           afhandeling="Bij dealer ter reparatie"))

    # Reserveringen
    for m in rnd.sample([m for m in items if m.status == "beschikbaar"], 4):
        van = vandaag + timedelta(days=rnd.randint(1, 8))
        db.session.add(Reservering(materieel=m, gebruiker=rnd.choice(medewerkers), project=rnd.choice(projecten),
                                   van=van, tot=van + timedelta(days=rnd.randint(0, 4))))

    db.session.commit()
