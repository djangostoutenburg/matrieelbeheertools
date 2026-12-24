# Materieelbeheer

Webapplicatie voor het beheren van materieel, machines en gereedschap bij
groenaannemers, gemeentewerven, hoveniers en andere partijen in de openbare
ruimte. Elk stuk materieel krijgt een eigen QR-label; door dat label te scannen
registreren medewerkers in het veld uitgifte, inname, schade en onderhoud.

## Functionaliteit

**Materieel**
- Volledige registratie: code, categorie, merk/type, serienummer, kenteken, bouwjaar,
  thuis- en huidige locatie, eigendom (eigen / huur / lease / bruikleen), leverancier,
  aankoopwaarde, interne dagprijs, garantie, urenstand en sets (aantal stuks onder één code).
- Statussen: beschikbaar, uitgegeven, gereserveerd, in onderhoud, defect, vermist, afgeschreven.
- Zoeken, filteren (categorie, status, locatie, verlopen keuring) en sorteren.
- Import en export via CSV (Excel-compatibel, `;` als scheidingsteken).

**QR-codes**
- Iedere QR-code bevat een unieke, niet te raden link (`/q/<sleutel>`).
- Scannen kan met de gewone camera-app van een telefoon of met de ingebouwde scanner
  (`/scan`), die ook met een bluetooth-/USB-handscanner werkt.
- Na het scannen ziet de medewerker direct de status en de mogelijke acties:
  meenemen, inleveren, schade melden, onderhoud registreren, reserveren.
- Niet-ingelogde vinders zien alleen naam, code en contactgegevens van de eigenaar.
- Labels afdrukken: A4 met 24 labels (70×37 mm), A4 met 12 grote labels of losse labels
  voor een labelprinter (62×29 mm). Label kwijt? Maak een nieuwe QR-code aan; het oude label werkt dan niet meer.

**Uitgifte en inname**
- Uitgifte aan medewerkers of externe partijen (onderaannemers, andere gemeenten),
  gekoppeld aan project en bestemming, met verwachte retourdatum en urenstand.
- Meerdere stukken in één keer uitgeven door codes achter elkaar te scannen.
- Inname met conditie (goed, vuil, beschadigd, incompleet); bij schade wordt automatisch een melding aangemaakt.
- Overzicht van wat te laat retour is.

**Onderhoud en keuringen**
- Keuringsplicht per stuk of per categorie (NEN 3140, hijs- en hefmiddelen, valbeveiliging, aanhangers).
- Volgende keuringsdatum wordt automatisch berekend; materieel met verlopen keuring kan niet worden uitgegeven.
- Registratie van keuringen (met certificaatnummer en resultaat), onderhoud, reparaties en inspecties met kosten.
- Planning: verlopen, binnenkort te keuren en gepland onderhoud.

**Meldingen en reserveringen**
- Schade-, defect-, vermissings- en veiligheidsmeldingen met ernst en afhandeling.
- Reserveringen met controle op overlap en een planningsoverzicht van twee weken.

**Beheer en rapportage**
- Stamgegevens: locaties (werven, depots, bouwplaatsen, voertuigen), categorieën, relaties en projecten.
- Gebruikers met rollen: beheerder, magazijn/werkvoorbereiding, medewerker buitendienst, alleen inzien.
- Volledig logboek (audittrail) van alle mutaties, inclusief of een actie via een QR-scan is gedaan.
- Rapportages: bestand en waarde per categorie en locatie, inzet en interne huurwaarde per project,
  bezettingsgraad, onderhoudskosten en materieel dat langer dan 6 maanden niet is gebruikt.

## Installatie

Vereist Python 3.10 of nieuwer.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Eerste beheerder aanmaken:

```bash
.venv/bin/flask --app run maak-beheerder
```

Of start met voorbeeldgegevens (groenbedrijf met ruim 60 stuks materieel):

```bash
.venv/bin/flask --app run demo-data
```

Voorbeeldaccounts (wachtwoord `welkom123`): `beheer@voorbeeld.nl`, `magazijn@voorbeeld.nl`, `medewerker@voorbeeld.nl`.

Starten (ontwikkeling):

```bash
.venv/bin/flask --app run run --host 0.0.0.0 --port 5000
```

## Configuratie

Via omgevingsvariabelen:

| Variabele | Omschrijving | Standaard |
|---|---|---|
| `SECRET_KEY` | Geheime sleutel voor sessies. **Altijd wijzigen in productie.** | – |
| `DATABASE_URL` | SQLAlchemy-database-URL (bijv. PostgreSQL) | SQLite in `instance/` |
| `PUBLIC_BASE_URL` | Adres dat in de QR-codes komt, bijv. `https://materieel.uwbedrijf.nl` | adres van het verzoek |
| `ORGANISATIE_NAAM` | Naam op schermen en labels | `Materieelbeheer` |
| `CODE_PREFIX` | Voorvoegsel voor automatische codes | `MB` |
| `KEURING_SIGNALERING_DAGEN` | Hoeveel dagen vooruit keuringen worden gesignaleerd | `30` |

Stel `PUBLIC_BASE_URL` in **voordat** u labels afdrukt; dit adres wordt in de QR-code vastgelegd.

## Productie

- Draai achter een webserver met HTTPS (bijv. nginx of Caddy) met een WSGI-server:
  `pip install gunicorn && gunicorn -w 3 -b 127.0.0.1:8000 run:app`.
- De ingebouwde camerascanner werkt alleen via HTTPS. De camera-app van de telefoon werkt altijd.
- Maak regelmatig een back-up van de database (`instance/materieel.db` bij SQLite).
- Gebruik voor buitengebruik weerbestendige polyester labels.

## Tests

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests
```

## Opbouw

```
app/
  models.py        datamodel
  views/           schermen per onderdeel (materieel, uitgifte, onderhoud, meldingen,
                   reserveringen, scan, beheer, rapportage, auth)
  templates/       HTML-sjablonen
  static/          stijlblad, scanner (jsQR, Apache-2.0)
  cli.py           beheercommando's en voorbeeldgegevens
config.py          instellingen
run.py             startpunt
tests/             geautomatiseerde tests
```

## Losse versie via GitHub Pages

De map `docs/` bevat dezelfde app als losse website voor GitHub Pages. Omdat daar geen
gedeelde database is, bewaart deze versie de gegevens **in de browser van het apparaat**
(`localStorage`): elk apparaat heeft zijn eigen gegevens. Wie met meerdere mensen dezelfde
gegevens wil zien, gebruikt de Claude-versie of de Flask-applicatie.

Bijwerken na een wijziging aan `claude-app/index.html`:

```bash
python3 claude-app/maak-github-versie.py
```

Aanzetten: Settings → Pages → *Deploy from a branch* → kies de branch en de map `/docs`.
De site staat daarna op `https://<gebruiker>.github.io/matrieelbeheertools/`.

## Online versie (Claude)

De map `claude-app/` bevat een zelfstandige versie die als Claude-artifact draait,
met een gedeelde database. QR-codes verwijzen naar `<link>#<code>` (bijv. `#mb-00001`).
Rollen volgen de deelrechten van het artifact: Editor = beheer, Contributor = medewerker,
Viewer = alleen inzien.
