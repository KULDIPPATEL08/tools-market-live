from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch()
 for w in [1350,390]:
  t=b.new_page(viewport={'width':w,'height':900})
  t.set_default_timeout(2500)
  errors=[]
  t.on('pageerror',lambda e: errors.append(e))
  t.goto('http://localhost:8099/desk.html')
  t.screenshot(path=f'desk-{w}.png')
  t.click('#sample')
  t.fill('#note','sample note')
  t.fill('#search','pricing')
  t.fill('#search','')
  t.click('#list button:first-child')
  assert t.input_value('#note')=='sample note'
  with t.expect_download() as d:t.click('#detail button')
  assert 'sample note' in d.value.path().read_text()
  t.click('#method')
  t.keyboard.press('Escape')
  for status,data,expected in [(429,{},'already'),(500,{},'unavailable'),(200,dict(records_scanned=0,duplicate_count=0,opportunities=[]),'No recurring'),(200,dict(records_scanned=9,embedding_backend='lsa',duplicate_count=1,opportunities=[dict(title='Test',evidence_score=80,support_count=1,source_host_count=1,score_components={'x':3},evidence=[dict(title='a',url='javascript:alert(1)',record_id=1,problem_excerpt='abc')])]),'9 records')]:
   t.route('**/opportunities/discover',lambda r:r.fulfill(status=status,json=data))
   t.click('#scan')
   t.wait_for_function("s=>document.querySelector('#status').textContent.includes(s)",arg=expected)
  assert not t.locator('#detail a').count() and not errors,errors
  assert t.evaluate('document.body.scrollWidth<=innerWidth')
  print(w,'passed')
