import os
from datetime import date

from flask import Flask, render_template
from flask_login import current_user

from config import Config

from . import helpers, models
from .extensions import db, login_manager


def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    @login_manager.user_loader
    def laad_gebruiker(gebruiker_id):
        return db.session.get(models.Gebruiker, int(gebruiker_id))

    from .views.auth import bp as auth_bp
    from .views.beheer import bp as beheer_bp
    from .views.dashboard import bp as dashboard_bp
    from .views.materieel import bp as materieel_bp
    from .views.meldingen import bp as meldingen_bp
    from .views.onderhoud import bp as onderhoud_bp
    from .views.rapportage import bp as rapportage_bp
    from .views.reserveringen import bp as reserveringen_bp
    from .views.scan import bp as scan_bp
    from .views.uitgifte import bp as uitgifte_bp

    for bp in (auth_bp, dashboard_bp, materieel_bp, uitgifte_bp, onderhoud_bp,
               meldingen_bp, reserveringen_bp, scan_bp, beheer_bp, rapportage_bp):
        app.register_blueprint(bp)

    app.before_request(helpers.csrf_controle)

    app.jinja_env.filters.update(
        datum=helpers.fmt_datum,
        datumtijd=helpers.fmt_datumtijd,
        euro=helpers.fmt_euro,
        getal=helpers.fmt_getal,
        iso=helpers.iso,
    )

    # Globale waarden (ook beschikbaar binnen geïmporteerde macro's)
    app.jinja_env.globals.update(
        csrf_token=helpers.csrf_token,
        STATUSSEN=models.STATUSSEN, ROLLEN=models.ROLLEN, LOCATIE_TYPES=models.LOCATIE_TYPES,
        RELATIE_TYPES=models.RELATIE_TYPES, EIGENDOM=models.EIGENDOM,
        ONDERHOUD_SOORTEN=models.ONDERHOUD_SOORTEN, KEURING_RESULTATEN=models.KEURING_RESULTATEN,
        MELDING_ERNST=models.MELDING_ERNST, MELDING_STATUS=models.MELDING_STATUS,
        CONDITIES=models.CONDITIES,
    )

    @app.context_processor
    def globale_waarden():
        return {
            "organisatie_naam": app.config["ORGANISATIE_NAAM"],
            "vandaag": date.today(),
            "open_meldingen_aantal": _open_meldingen_aantal(),
        }

    def _open_meldingen_aantal():
        if not current_user.is_authenticated or not current_user.kan_beheren:
            return 0
        return models.Melding.query.filter(models.Melding.status != "afgehandeld").count()

    @app.errorhandler(403)
    def geen_toegang(e):
        return render_template("fout.html", code=403, titel="Geen toegang",
                               tekst="U heeft onvoldoende rechten voor deze pagina."), 403

    @app.errorhandler(404)
    def niet_gevonden(e):
        return render_template("fout.html", code=404, titel="Niet gevonden",
                               tekst="De opgevraagde pagina of het materieelstuk bestaat niet."), 404

    @app.errorhandler(400)
    def ongeldig(e):
        return render_template("fout.html", code=400, titel="Ongeldig verzoek",
                               tekst=getattr(e, "description", "")), 400

    from .cli import registreer_commandos
    registreer_commandos(app)

    with app.app_context():
        db.create_all()

    return app
