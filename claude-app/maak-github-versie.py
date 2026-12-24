"""Maakt de losse versie voor GitHub Pages in ../docs uit claude-app/index.html.

Binnen Claude gebruikt de app de gedeelde database van het artifact. Op GitHub Pages
bestaat die niet; docs/js/lokaal.js bewaart de gegevens dan in de browser.
Draai na elke wijziging aan index.html:  python3 claude-app/maak-github-versie.py
"""
import pathlib, shutil
hier = pathlib.Path(__file__).resolve().parent
docs = hier.parent / 'docs'
(docs / 'js').mkdir(parents=True, exist_ok=True)
s = (hier / 'index.html').read_text(encoding='utf-8')
def vervang(oud, nieuw):
    global s
    assert s.count(oud) == 1, oud
    s = s.replace(oud, nieuw)
vervang('<script src="js/qrcode.js"></script>', '<script src="js/lokaal.js"></script>\n<script src="js/qrcode.js"></script>')
vervang("const LINK = 'https://claude.ai/artifact/NhvnBtvGoWyuemQoGrAmpJ';",
        "const LINK = window.MB_LOKAAL ? location.origin + location.pathname : 'https://claude.ai/artifact/NhvnBtvGoWyuemQoGrAmpJ';")
vervang('<meta name="apple-mobile-web-app-capable"', '<link rel="manifest" href="manifest.webmanifest">\n<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">\n<link rel="icon" href="icons/icoon.svg" type="image/svg+xml">\n<link rel="icon" href="icons/favicon-32.png" sizes="32x32" type="image/png">\n<meta name="apple-mobile-web-app-capable"')
(docs / 'index.html').write_text(s, encoding='utf-8')
for f in ('qrcode.js', 'jsQR.js'):
    shutil.copy(hier / 'js' / f, docs / 'js' / f)
(docs / '.nojekyll').write_text('')
print('docs/ bijgewerkt')
