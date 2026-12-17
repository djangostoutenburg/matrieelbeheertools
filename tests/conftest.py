import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app  # noqa: E402
from app.cli import vul_demo_data  # noqa: E402
from app.extensions import db  # noqa: E402
from config import TestConfig  # noqa: E402


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        vul_demo_data()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def inloggen(client, email, wachtwoord="welkom123"):
    return client.post("/inloggen", data={"email": email, "wachtwoord": wachtwoord},
                       follow_redirects=True)


@pytest.fixture()
def beheerder(client):
    inloggen(client, "beheer@voorbeeld.nl")
    return client


@pytest.fixture()
def medewerker(client):
    inloggen(client, "medewerker@voorbeeld.nl")
    return client
