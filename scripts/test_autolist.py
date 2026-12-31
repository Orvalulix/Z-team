"""Liste automatique, testée avec les VRAIES données publiées dans site/data (pas de fixture figée sur un patch)."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json, threading
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def run():
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=str(SITE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}/'
    catalog = json.loads((SITE / 'data/crafting_data.json').read_text('utf-8'))
    everything = [b for v in catalog.values() if isinstance(v, list) for b in v if isinstance(b, dict) and b.get('recipe')]
    def ingredient(b): return {r['material'] or r['item_name']: r for r in b['recipe']}
    # Une recette à minerais de vaisseau seulement, une avec un minerai ramassé à la main.
    ship = next(b for b in everything if len(b['recipe']) >= 2 and set(ingredient(b)) <= {'Titanium', 'Gold', 'Copper', 'Iron', 'Tungsten', 'Agricium', 'Lindinium'} and len(ingredient(b)) == len(b['recipe']) and all(r['min_quality'] <= 1 for r in b['recipe']))
    hand = next(b for b in everything if 'Hadanite' in ingredient(b))
    chrome = '/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=chrome, args=['--no-sandbox'])
        for width in (1440, 390):
            page = browser.new_context(viewport={'width': width, 'height': 900}, accept_downloads=True).new_page()
            errors = []; page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith((base, 'data:', 'blob:')) else r.abort())
            page.goto(base + '?division=crafting&view=autolist', wait_until='domcontentloaded')
            page.wait_for_selector('#divisionHome, .shell', state='attached')
            page.wait_for_function("document.querySelector('[data-view=autolist]') && window.ZTEAM_SOURCE_RUNTIME && document.querySelector('script[src$=\"app.js\"]')")
            page.wait_for_timeout(400)
            page.evaluate("document.querySelector('[data-enter-division=crafting]').click()")
            page.wait_for_function('window.ZTEAM_CRAFT_READY===true')
            page.evaluate("document.querySelector('[data-view=autolist]').click()")
            def add(name):
                page.fill('#alQuery', name)
                page.locator('#alMatches [data-al-add]', has=page.get_by_text(name, exact=True)).first.click()
            add(ship['name'])
            result = page.locator('#alResult')
            assert 'Carte de minage indisponible' not in result.inner_text(), 'Données de minage du patch courant refusées'
            assert page.locator('.al-row').count() == len(ship['recipe']), result.inner_text()
            assert page.locator('.al-stop h3').first.inner_text().startswith('1. '), 'Aucun lieu proposé'
            # Quantité et qualité visée suivent immédiatement.
            page.fill('[data-al-qty]', '3'); page.press('[data-al-qty]', 'Tab')
            page.fill('[data-al-q]', '650'); page.press('[data-al-q]', 'Tab')
            total = sum(r['amount_cscu'] for r in ship['recipe']) * 3
            shown = page.evaluate("[...document.querySelectorAll('[data-al-got]')].reduce((n,e)=>n+Number(e.dataset.alMax),0)")
            assert abs(shown - total) < 1e-6, (shown, total)
            assert result.inner_text().count('Q650 minimum') == len(ship['recipe'])
            # Une qualité par ingrédient sépare les besoins.
            page.locator('.al-bp summary').first.click()
            page.fill('[data-al-slot="0"]', '800'); page.press('[data-al-slot="0"]', 'Tab')
            assert result.inner_text().count('Q800 minimum') == 1, result.inner_text()
            assert page.locator('.al-bp details').first.get_attribute('open') is not None
            # Minerai brut estimé : raffiné ÷ rendement, bonus compris, et sensible à la méthode choisie.
            raws = page.locator('.al-row .al-raw')
            assert raws.count() == len(page.locator('.al-row').all()), result.inner_text()
            first = lambda: float(raws.first.inner_text().split('≈')[1].split('cSCU')[0].replace('\u202f', '').replace('\xa0', '').replace(' ', '').replace(',', '.'))
            need = float(page.locator('[data-al-got]').first.get_attribute('data-al-max')); best = first()
            assert need / .45 / 1.3 <= best <= need / .45 / .7 + .1, (need, best)
            page.select_option('#alMethod', 'kazen'); slow = first()
            assert abs(slow / best - .45 / .315) < .02, (best, slow)
            # Suivi de récolte.
            page.locator('[data-al-all]').first.click()
            assert page.locator('.al-row.al-done').count() == 1
            # Minerai ramassé à la main : lieu connu.
            add(hand['name'])
            text = result.inner_text()
            assert 'Hadanite' in text and 'Minage à la main' in text, text
            with page.expect_download() as dl: page.click('#alExport')
            data = json.loads(Path(dl.value.path()).read_text('utf-8'))
            assert data['format'] == 'ZTeamCraftList' and any(m['min_quality'] == 800 and m['location'] for m in data['materials'])
            assert sum(m['collected'] for m in data['materials']) > 0
            assert any(m['raw_estimate'] for m in data['materials'])
            assert all(m['raw_estimate'] is None for m in data['materials'] if m['name'] == 'Hadanite')
            assert data['refining']['method'] == 'kazen' and data['refining']['estimated'] is True
            # Filtre système : jamais un lieu d'un autre système.
            page.select_option('#alSystem', 'S')
            assert not any(x in ('Pyro', 'Nyx') for x in page.locator('.al-stop header .muted').all_inner_texts())
            page.select_option('#alSystem', 'all')
            # Tout est conservé après rechargement.
            page.reload(wait_until='domcontentloaded'); page.wait_for_function('document.querySelector("#alPlan")')
            page.wait_for_timeout(400)
            page.evaluate("document.querySelector('[data-enter-division=crafting]').click()")
            page.wait_for_function('window.ZTEAM_CRAFT_READY===true')
            page.evaluate("document.querySelector('[data-view=autolist]').click()")
            assert page.locator('[data-al-q]').first.input_value() == '650'
            assert page.locator('.al-row.al-done').count() == 1
            assert page.input_value('#alMethod') == 'kazen'
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'Débordement horizontal'
            page.wait_for_timeout(200)
            shots = Path('/tmp/shots')
            if shots.is_dir(): page.evaluate('scrollTo(0,0)'); page.screenshot(path=str(shots / f'auto{width}.png'), full_page=True)
            # Calculateur de raffinage débloqué et soutes de salvage publiées.
            page.evaluate("document.querySelector('[data-enter-division=salvage]').click()")
            ships = json.loads((SITE / 'data/salvage_ships.json').read_text('utf-8'))['ships']
            for ship_id, live in ships.items():
                page.evaluate("id=>{const e=document.getElementById('salvageShip');e.value=id;e.dispatchEvent(new Event('change'));}", ship_id)
                assert page.text_content('#salvageCargo') == f"{live['cargo']} SCU"
                assert (live['patch'] or 'non indiqué') in page.text_content('#salvageSource')
            assert 'tampons 4.10.3' in page.text_content('#ztDataGrid')
            assert 'désactivé' not in page.text_content('#calcMethod >> xpath=ancestor::section[1]').lower()
            assert not errors, errors
        # Stock sans qualité accepté quand la recette n'exige que Q1.
        page = browser.new_page()
        page.goto(base, wait_until='domcontentloaded'); page.wait_for_timeout(600)
        page.evaluate("document.querySelector('[data-enter-division=crafting]').click()")
        page.wait_for_function('window.ZTEAM_CRAFT_READY===true')
        page.evaluate("document.querySelector('[data-view=autolist]').click()")
        page.fill('#alQuery', ship['name']); page.locator('#alMatches [data-al-add]', has=page.get_by_text(ship['name'], exact=True)).first.click()
        page.evaluate("()=>{const e=document.querySelector('#craftNeeds [data-craft-stock]');e.value=1e6;e.dispatchEvent(new Event('change',{bubbles:true}));}")
        assert page.locator('.al-row').count() == len(ship['recipe']) - 1, 'Le stock sans qualité devrait couvrir un minimum Q1'
        browser.close()
    server.shutdown()
    print('OK liste automatique, données réelles, 1440 et 390 px :', ship['name'], '+', hand['name'])

if __name__ == '__main__':
    run()
