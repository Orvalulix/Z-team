#!/usr/bin/env python3
"""Soutes des vaisseaux de salvage via l'API Star Citizen Wiki (gratuite, sans clé).

Seule la soute est reprise : l'API ne fournit pas le tampon de traitement.
Une panne ou une valeur invalide laisse la dernière donnée valide intacte.
"""
import argparse
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = 'https://api.star-citizen.wiki/api/vehicles/'
SHIPS = ('salvation', 'vulture', 'fortune', 'moth', 'reclaimer')


def fetch(ship):
    req = urllib.request.Request(BASE + ship, headers={'Accept': 'application/json', 'User-Agent': 'CraftCenter/1.0'})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def parse(ship, doc):
    data = doc.get('data', doc) if isinstance(doc, dict) else None
    if not isinstance(data, dict) or ship not in str(data.get('name', '')).lower():
        raise ValueError('vaisseau inattendu')
    cargo = data.get('cargo_capacity')
    if isinstance(cargo, bool) or not isinstance(cargo, (int, float)) or not 0 < cargo <= 5000:
        raise ValueError('soute invalide')
    found = re.match(r'\d+\.\d+(?:\.\d+)?', str(data.get('version') or data.get('game_version') or ''))
    return {'cargo': int(cargo) if cargo == int(cargo) else cargo, 'patch': found.group(0) if found else None}


def refresh(path, get=fetch):
    try:
        ships = dict(json.loads(path.read_text('utf-8'))['ships'])
    except (OSError, ValueError, KeyError, TypeError):
        ships = {}
    before, failed = dict(ships), []
    for ship in SHIPS:
        try:
            ships[ship] = parse(ship, get(ship))
        except Exception as error:  # une source externe ne doit jamais bloquer la mise à jour
            failed.append(ship)
            print(f'{ship} : dernière valeur conservée ({error})')
    if ships and ships != before:
        path.write_text(json.dumps({'source': 'https://api.star-citizen.wiki', 'updated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d'), 'ships': ships}, ensure_ascii=False, indent=1) + '\n', 'utf-8')
    print(f'Salvage : {len(SHIPS) - len(failed)}/{len(SHIPS)} soutes vérifiées')
    return ships


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', default='site')
    refresh(Path(parser.parse_args().site) / 'data' / 'salvage_ships.json')
