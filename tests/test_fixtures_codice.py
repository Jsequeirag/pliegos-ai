from pathlib import Path

import pytest
from lxml import etree

CODICE = Path(__file__).parent / "fixtures" / "codice"
FIXTURES = sorted(CODICE.glob("*.xml"))


def test_hay_entre_5_y_10_fixtures() -> None:
    assert 5 <= len(FIXTURES) <= 10
    assert {f.name[:4] for f in FIXTURES} >= {"643_", "1044"}


@pytest.mark.parametrize("ruta", FIXTURES, ids=lambda p: p.name)
def test_fixture_es_feed_valido_con_una_entrada(ruta: Path) -> None:
    raiz = etree.parse(str(ruta)).getroot()
    assert etree.QName(raiz).localname == "feed"
    entradas = [e for e in raiz if etree.QName(e).localname in ("entry", "deleted-entry")]
    assert len(entradas) == 1
