"""UI contract: mission-giver, reputation, zone, navigation, graceful unknowns."""
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_planner import ROOT,MOCK
import json
HTML=(ROOT/'site/index.html').read_text('utf-8').replace('<script src="bootstrap.js"></script>','')
APP=(ROOT/'site/app.js').read_text('utf-8')
GUIDE=json.loads((ROOT/'site/mission_sources.json').read_text('utf-8'))
mock=json.loads(json.dumps(MOCK))
mock['weapons'][0]['name']='Deadbolt V Cannon'
mock['weapons'][0]['sources']=[{'type':'MISSION','mission':'Bombing Run','probability':16.7}]
mock['weapons'][1]['sources']=[{'type':'MISSION','mission':'Undocumented Quest','probability':5}]
(ROOT / 'apercus').mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path='/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None,args=['--no-sandbox'])
 for width in [1440,390,320]:
  ctx=b.new_context(viewport={'width':width,'height':900})
  page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content(HTML,wait_until='domcontentloaded')
  page.evaluate('''({mock,guide})=>{
    window.ZTEAM_MINING_DATA=null;
    window.ZTEAM_SYNC_STATUS={sources:{forge:{patch:'4.10.3'},strata:{patch:'4.10.3'}}};
    window.fetch=async url=>{
      if(String(url).includes('crafting_data.json'))return new Response(JSON.stringify(mock),{status:200});
      if(String(url).includes('mission_sources.json'))return new Response(JSON.stringify(guide),{status:200});
      return Promise.reject(Error('Offline test'));
    };
  }''',{'mock':mock,'guide':GUIDE})
  page.add_script_tag(content=APP)
  page.locator('[data-enter-division="crafting"]').click()
  page.wait_for_function("window.ZTeamTest?.missionCatalogSize() >= 4")
  page.locator('[data-craft-select="weapons|Deadbolt V Cannon"]').click()
  detail=page.locator('#craftDetail').inner_text()
  for item in ['Strategic Bombing','InterSec Defense Solutions','Nyx','Deacon Tobin','Sr. Contractor','16,7','mobiGlas','Bombing Run']:
    assert item in detail,(width,item,detail[-3000:])
  assert '5\u202f800' in detail or '5 800' in detail,detail
  page.screenshot(path=str(ROOT / 'apercus' / f'MISSION_DEADBOLT_V_{width}.png'), full_page=True)
  card=page.locator('.zt-mission-card').first
  assert card.locator('a[href="https://api.star-citizen.wiki/missions/strategic-bombing"]').count()==1
  assert card.locator('.zt-mission-warning').count()==1
  page.locator('#craftQuery').fill('Undocumented Quest')
  page.locator('[data-craft-select="weapons|Test Blueprint 001"]').click()
  detail=page.locator('#craftDetail').inner_text()
  assert 'SOURCE À COMPLÉTER' in detail and 'Non renseigné' in detail and 'Undocumented Quest' in detail,detail
  assert 'InterSec Defense Solutions' not in detail,detail
  assert page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')==0
  assert not errors,(width,errors)
  print('OK blueprint mission guidance',width,'px')
  ctx.close()
 b.close()
