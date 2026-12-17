import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "wijzig-deze-sleutel-in-productie")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "instance", "materieel.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Publieke basis-URL die in de QR-codes wordt gezet, bijv. https://materieel.gemeente.nl
    # Leeg laten = de URL waarop de applicatie wordt bezocht.
    PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")

    ORGANISATIE_NAAM = os.environ.get("ORGANISATIE_NAAM", "Materieelbeheer")
    CODE_PREFIX = os.environ.get("CODE_PREFIX", "MB")

    # Aantal dagen vooruit waarin keuringen als 'binnenkort' worden getoond
    KEURING_SIGNALERING_DAGEN = int(os.environ.get("KEURING_SIGNALERING_DAGEN", "30"))

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = 60 * 60 * 24 * 30


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test"
