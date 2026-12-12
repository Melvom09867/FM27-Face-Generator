"""v1.8.8.3: FM27-Exporter-Dateien mit rückwärts stehenden Überschriften ("First Team", Dez. 2026)."""
from pathlib import Path

import pytest

from fm27facegen.playerlist import load_players, parse_players

DATA = Path(__file__).parent / "data"


@pytest.mark.parametrize("ext", ["csv", "html", "rtf"])
def test_reversed_headers(ext):
    players, warnings = load_players(DATA / f"first_team_reversed.{ext}")
    assert not warnings and len(players) == 7
    p = players[0]
    assert (p.name, p.country, p.age, p.uid) == ("Christian Šimunović", "Kroatien", 16, "2000584588")
    assert p.personality and p.personality.startswith("Ausgewogen")
    assert {x.country for x in players} == {"Kroatien", "Niederlande"}


def test_normal_order_unchanged():
    text = "Name,Nation,Alter,Persönlichkeit\nMax Muster,GER,17,Ausgewogen\nTim Test,NED,16,\n"
    players, warnings = parse_players(text, ".csv")
    assert [(p.name, p.country, p.age) for p in players] == [("Max Muster", "Deutschland", 17),
                                                             ("Tim Test", "Niederlande", 16)]
