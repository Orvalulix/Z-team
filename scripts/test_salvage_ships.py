"""Soutes de salvage : valeurs valides reprises, pannes et valeurs absurdes ignorées."""
import json, tempfile
from pathlib import Path
from refresh_salvage_ships import refresh, SHIPS

def ok(ship): return {'data': {'name': ship.title(), 'cargo_capacity': 12, 'version': None if ship == 'fortune' else '5.0.0-LIVE.1'}}
def down(ship): raise OSError('hors ligne')
def absurd(ship): return {'data': {'name': ship, 'cargo_capacity': -4}}

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 's.json'
    assert refresh(path, down) == {} and not path.exists()
    ships = refresh(path, ok)
    assert set(ships) == set(SHIPS) and ships['vulture'] == {'cargo': 12, 'patch': '5.0.0'} and ships['fortune']['patch'] is None
    saved = path.read_text('utf-8')
    for broken in (down, absurd, lambda ship: {'data': {'name': 'Autre', 'cargo_capacity': 9}}, lambda ship: []):
        assert refresh(path, broken) == ships and path.read_text('utf-8') == saved
    json.loads(saved)
print('OK soutes de salvage')
