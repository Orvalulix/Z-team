"""Enrichissement *conservateur* des sources de blueprint via la Star Citizen Wiki API.

Ce script ne fabrique ni PNJ, ni zone, ni seuil de réputation. Seuls les champs
explicitement fournis par l'API sont repris. Les fiches vérifiées manuellement
restent prioritaires. Échec réseau/API => conservation du dernier fichier.
"""
import argparse
import copy
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = 'https://api.star-citizen.wiki/api/missions'
MAX_PAGES = 15


def norm(text):
    import unicodedata
    text = unicodedata.normalize('NFKD', str(text or ''))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()


def value(item):
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict):
        return str(item.get('name') or item.get('title') or '').strip()
    return ''


def system_names(item):
    data = item.get('star_systems') or item.get('star_system') or []
    if isinstance(data, (str, dict)):
        data = [data]
    if not isinstance(data, list):
        return []
    return sorted(set(n for n in (value(x) for x in data) if n))


def normalize_api_mission(item, patch):
    if not isinstance(item, dict):
        return None
    title = value(item.get('title')) or value(item.get('name'))
    if not title or len(title) > 180:
        return None
    giver = value(item.get('mission_giver'))
    faction = value(item.get('faction'))
    systems = system_names(item)
    # The index API provides these independently; never deduce an NPC from faction.
    category = value(item.get('mission_type')) or value(item.get('type'))
    record = {
        'title': title, 'aliases': [title], 'evidence': 'index API',
        'verified_patch': patch,
        'link': 'https://api.star-citizen.wiki/missions',
    }
    if giver:
        record['giver'] = giver
        record['giver_type'] = 'donneur indiqué par l’API (PNJ ou organisation non déterminé)'
    elif faction:
        record['giver'] = faction
        record['giver_type'] = 'organisation/faction associée (donneur exact non confirmé)'
    if faction:
        record['reputation_faction'] = faction
    if systems:
        record['system'] = ' / '.join(systems)
    if category:
        record['category'] = category
    if isinstance(item.get('debug_name'), str) and item['debug_name'].strip():
        record['aliases'].append(item['debug_name'].strip())
    # No region, exact prerequisites, contact or standing unless sourced explicitly.
    # A generic index can be too sparse; avoid claiming to have enriched such rows.
    if len(record) < 5 or not (record.get('giver') or record.get('system')):
        return None
    return record


def patch_of(data):
    if not isinstance(data, dict):
        return ''
    meta = data.get('meta') or {}
    return str(meta.get('current_patch') or meta.get('patch') or '')


def api_version_ok(row, patch):
    if not patch:
        return True
    version = row.get('version') or row.get('game_version')
    if isinstance(version, dict):
        version = version.get('name') or version.get('code') or ''
    # If the API provides an explicit patch, never mix versions.
    return not version or str(version).startswith(patch)


def merge_catalog(catalog, api_rows, patch):
    output = copy.deepcopy(catalog)
    missions = output.setdefault('missions', {})
    alias_owners = {}
    for key, entry in missions.items():
        for alias in [entry.get('title'), *(entry.get('aliases') or [])]:
            if norm(alias):
                alias_owners[norm(alias)] = key
    added = 0
    for row in api_rows:
        if not api_version_ok(row, patch):
            continue
        entry = normalize_api_mission(row, patch)
        if not entry:
            continue
        names = [norm(name) for name in entry['aliases'] if norm(name)]
        if any(n in alias_owners for n in names):
            continue  # Curated/first record always wins; no ambiguous overwrites.
        key = norm(entry['title']).replace(' ', '-')
        if key in missions:
            continue
        missions[key] = entry
        for n in names:
            alias_owners[n] = key
        added += 1
    return output, added


def fetch_pages(max_pages=MAX_PAGES, opener=urllib.request.urlopen):
    rows = []
    for page in range(1, max_pages + 1):
        query = urllib.parse.urlencode({
            'page[number]': page, 'page[size]': 200, 'filter[has_blueprints]': 'true',
            'filter[grouped]': 'true',
        })
        request = urllib.request.Request(BASE + '?' + query, headers={
            'User-Agent': 'ZTeam-Craft-Center/16.2 (mission-source-audit)',
            'Accept': 'application/json',
        })
        with opener(request, timeout=14) as response:
            payload = json.load(response)
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise ValueError('Format de missions API inconnu')
        chunk = payload['data']
        if not chunk and page == 1:
            raise ValueError('Première page sans missions')
        rows.extend(chunk)
        meta = payload.get('meta') or {}
        try:
            last = int(meta.get('last_page'))
        except (ValueError, TypeError):
            last = None
        if last:
            if page >= last:
                break
        elif not chunk or (not (payload.get('links') or {}).get('next') and len(chunk) < 200):
            break
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', default='site')
    args = parser.parse_args(argv)
    site = Path(args.site)
    path = site / 'mission_sources.json'
    try:
        catalog = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(catalog.get('missions'), dict) or not catalog['missions']:
            raise ValueError('Catalogue de missions vérifiées manquant')
        forge = site / 'data' / 'crafting_data.json'
        patch = patch_of(json.loads(forge.read_text(encoding='utf-8'))) if forge.exists() else str(catalog.get('meta', {}).get('patch') or '')
        rows = fetch_pages()
        output, added = merge_catalog(catalog, rows, patch)
        if not added:
            print(f'Missions : API accessible ({len(rows)} entrées), pas de nouvelle correspondance qualifiée ; fichier conservé.')
            return 0
        output['meta']['enriched_at'] = datetime.now(timezone.utc).isoformat()
        output['meta']['api_missions_seen'] = len(rows)
        output['meta']['api_missions_added'] = added
        # Only publish if a valid set of entries has been produced.
        temp = path.with_suffix('.json.tmp')
        temp.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temp.replace(path)
        print(f'Missions : {added} fiches à données explicites ajoutées, {len(rows)} examinées, patch Forge {patch or "inconnu"}.')
    except Exception as exc:
        print('Missions : synchronisation indisponible, catalogue vérifié conservé :', exc, file=sys.stderr)
    return 0  # A third-party outage cannot block Strata, Forge or UEX.


if __name__ == '__main__':
    raise SystemExit(main())
