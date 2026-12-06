"""Exercise the published files under a GitHub Pages-style subpath."""
import argparse
import base64
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def exercise(browser, url, served):
    iphone = {'viewport':{'width':390,'height':844},'device_scale_factor':3,
              'is_mobile': True,'has_touch': True}
    context = browser.new_context(**iphone, accept_downloads=True)
    page = context.new_page()
    errors = []
    third_party = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: third_party.append(request.url)
            if not request.url.startswith(url) else None)
    page.goto(url)
    expect(page.get_by_role('heading', name='世界地図')).to_be_visible()
    expect(page.locator('#offline')).to_have_attribute('data-ready','true',timeout=45000)
    assert page.evaluate('innerWidth === 390 && document.documentElement.scrollWidth === 390')
    page.set_default_timeout(10000)
    context.set_offline(True)
    world = page.locator('.map-shell > svg').first
    assert world.get_attribute('viewBox') == '0 0 1000 500'
    page.get_by_role('button',name='拡大',exact=True).click()
    assert world.get_attribute('viewBox') != '0 0 1000 500'
    before = world.get_attribute('viewBox')
    bb = world.bounding_box()
    page.mouse.move(bb['x']+60,bb['y']+65)
    page.mouse.down()
    page.mouse.move(bb['x']+115,bb['y']+95,steps=6)
    page.mouse.up()
    assert world.get_attribute('viewBox') != before
    page.get_by_role('button',name='世界全体',exact=True).click()
    expect(world).to_have_attribute('viewBox','0 0 1000 500')
    # Synthetic pointers reproduce releasing an extra finger during an active pinch.
    world.evaluate("""svg => {
      const capture = svg.setPointerCapture;
      svg.setPointerCapture = () => {};
      const send = (type,id,x) => svg.dispatchEvent(new PointerEvent(type,{
        bubbles:true,pointerId:id,pointerType:'touch',button:0,clientX:x,clientY:160
      }));
      try {
        send('pointerdown',1,100);
        send('pointerdown',2,200);
        send('pointerdown',3,260);
        send('pointerup',3,260);
        send('pointermove',2,240);
        send('pointerup',2,240);
        send('pointerup',1,100);
      } finally {
        svg.setPointerCapture = capture;
      }
    }""")
    assert float(world.get_attribute('viewBox').split()[2]) < 1000
    page.get_by_role('button',name='世界全体',exact=True).click()
    page.get_by_label('表示地域').select_option('Europe')
    assert float(world.get_attribute('viewBox').split()[2]) < 1000
    page.get_by_label('表示地域').select_option('')
    expect(world).to_have_attribute('viewBox','0 0 1000 500')
    page.get_by_role('searchbox',name='国・首都を検索').fill('米国')
    expect(page.locator('.results').get_by_role('button',name='アメリカ合衆国',exact=False).first).to_be_visible()
    page.get_by_role('searchbox',name='国・首都を検索').fill('モナコ')
    page.locator('.results').get_by_role('button',name='モナコ',exact=False).first.click()
    expect(page.locator('#country-card h2')).to_contain_text('モナコ')
    assert float(world.get_attribute('viewBox').split()[2]) < 55
    expect(page.locator('.map-shell .inset')).to_be_visible()
    page.get_by_role('searchbox',name='国・首都を検索').fill('東京')
    page.locator('.results').get_by_role('button',name='日本',exact=False).first.click()
    expect(page.locator('#country-card h2')).to_have_text('日本')
    expect(page.get_by_role('heading',name='収録表で上位の統計')).to_be_visible()
    page.locator('#country-card a[href^="#stats/"]').first.click()
    expect(page.get_by_role('heading',name='統計ランキング')).to_be_visible()
    page.locator('#tabs').get_by_text('統計').click()
    page.get_by_role('searchbox',name='品目・指標検索').fill('豚')
    expect(page.get_by_label('品目',exact=True).locator('option').first).to_be_attached()
    assert page.get_by_label('品目',exact=True).locator('option').count() >= 2, (page.locator('#screen').inner_text(), errors)
    page.get_by_label('表示順位').select_option('3')
    expect(page.locator('tbody tr')).to_have_count(3)
    for limit in (5,10):
        page.get_by_label('表示順位').select_option(str(limit))
        expect(page.locator('tbody tr')).to_have_count(limit)
    page.get_by_text('値を隠す',exact=True).click()
    expect(page.locator('tbody tr').first.locator('td').nth(2)).to_have_text('——')
    page.get_by_text('値を隠す',exact=True).click()
    page.get_by_text('国名を隠す').click()
    expect(page.locator('tbody a')).to_have_count(0)
    page.get_by_text('国名を隠す').click()
    page.locator('tbody a').first.click()
    expect(page.locator('#country-card')).to_be_visible()
    page.locator('#tabs').get_by_text('暗記').click()
    page.get_by_label('地域',exact=True).select_option('Europe')
    page.get_by_label('分野',exact=True).select_option('places')
    page.get_by_label('優先度').select_option('unseen')
    for setting,expected in (('20',20),('50',50)):
        page.get_by_label('問題数').select_option(setting)
        page.get_by_role('button',name='学習を始める').click()
        expect(page.get_by_text(f'回答 1 · 基本 {expected}問')).to_be_visible()
        page.get_by_role('button',name='学習を終了').click()
    page.get_by_label('地域',exact=True).select_option('')
    page.get_by_label('問題数').select_option('all')
    available = int(page.get_by_text('出題可能').inner_text().split()[1].removesuffix('問'))
    assert available > 50
    page.get_by_role('button',name='学習を始める').click()
    expect(page.locator('.controls').filter(has_text='回答 1 · 基本')).to_contain_text(f'基本 {available}問')
    page.get_by_role('button',name='学習を終了').click()
    page.get_by_label('問題数').select_option('10')
    page.get_by_label('優先度').select_option('priority')
    page.get_by_label('分野',exact=True).select_option('')
    page.get_by_label('出題形式').select_option('card')
    page.get_by_role('button',name='学習を始める').click()
    expect(page.locator('.map-shell svg').first).to_be_visible()
    expect(page.locator('.map-shell .chosen').first).to_be_visible()
    assert 'title' not in page.locator('.map-shell svg').first.inner_html()
    page.get_by_role('button',name='カードをめくる').click()
    expect(page.get_by_text('正解',exact=False).first).to_be_visible()
    page.get_by_role('button',name='覚えていない').click()
    page.get_by_role('button',name='次へ').click()
    for _ in range(3):
        page.get_by_role('button',name='カードをめくる').click()
        page.get_by_role('button',name='覚えた',exact=True).click()
        page.get_by_role('button',name='次へ').click()
    expect(page.get_by_text('再出題')).to_be_visible()
    page.get_by_role('button',name='学習を終了').click()
    page.get_by_label('出題形式').select_option('capital-map')
    page.get_by_role('button',name='学習を始める').click()
    expect(page.locator('.map-shell .chosen')).to_have_count(0)
    expect(page.locator('.map-shell').get_by_role('button',name='地図上の候補 1',exact=True)).to_have_count(1)
    page.get_by_role('button',name='わからない').click()
    expect(page.locator('.map-shell .chosen').first).to_be_visible()
    page.get_by_role('button',name='学習を終了').click()
    for mode in ('four','map-name','name-map','feature','gap','order'):
        page.get_by_label('出題形式').select_option(mode)
        page.get_by_role('button',name='学習を始める').click()
        if mode in ('four','map-name','name-map','feature'):
            expect(page.locator('.map-shell svg').first).to_be_visible()
        if mode=='order':
            rows=page.locator('.order li')
            expect(rows).to_have_count(4)
            first=rows.first.inner_text()
            rows.first.get_by_role('button',name='下へ',exact=False).click()
            assert rows.first.inner_text()!=first
            page.get_by_role('button',name='採点').click()
        elif mode=='name-map':
            page.locator('.map-shell').get_by_role('button',name='地図上の候補 20',exact=True).press('Enter')
        else:
            page.locator('.answers button').first.click()
        expect(page.get_by_role('button',name='次へ')).to_be_visible()
        page.get_by_role('button',name='学習を終了').click()
    with page.expect_navigation(wait_until='load'):
        page.evaluate('setTimeout(() => location.reload(), 0)')
    expect(page.get_by_role('heading',name='暗記')).to_be_visible()
    page.locator('#tabs').get_by_text('復習').click()
    history = page.evaluate("JSON.parse(localStorage.getItem('geography-study.history'))")
    assert any(r['needsReview'] for r in history['records'].values())
    page.get_by_role('button',name='間違いのみを選ぶ').click()
    page.get_by_label('出題形式').select_option('four')
    expect(page.get_by_role('button',name='学習を始める')).to_be_enabled()
    page.get_by_role('button',name='学習を始める').click()
    expect(page.locator('.map-shell svg').first).to_be_visible()
    page.get_by_role('button',name='学習を終了').click()
    page.get_by_role('button',name='設定').click()
    with page.expect_download() as download:
        page.get_by_role('button',name='学習履歴を書き出す').click()
    downloaded = Path(download.value.path())
    assert json.loads(downloaded.read_bytes()) == history
    page.once('dialog',lambda prompt: prompt.accept())
    page.get_by_role('button',name='学習履歴を初期化').click()
    expect(page.locator('#settings-status')).to_contain_text('初期化しました')
    page.once('dialog',lambda prompt: prompt.accept())
    page.locator('#restore').set_input_files(downloaded)
    expect(page.locator('#settings-status')).to_contain_text('復元しました')
    page.get_by_role('button',name='閉じる').click()

    for width in (375,430):
        sized = browser.new_context(viewport={'width':width,'height':850},is_mobile=True,has_touch=True)
        narrow = sized.new_page()
        narrow.goto(url)
        expect(narrow.get_by_role('heading',name='世界地図')).to_be_visible()
        for tab in ('地図','統計','暗記','復習'):
            narrow.locator('#tabs').get_by_role('link',name=tab,exact=True).tap()
            assert narrow.evaluate('width => innerWidth === width && document.documentElement.scrollWidth === width',width), (width,tab)
        sized.close()

    context.set_offline(False)
    # An incomplete, hash-invalid update leaves the old package in service.
    config=served/'sw-assets.js'
    original=config.read_text()
    config.write_text(original.replace('"version":"','"version":"broken-').replace('"sha256":"','"sha256":"0000',1))
    page.evaluate('''async () => {
      const r=await navigator.serviceWorker.getRegistration();
      await r.update();
      const worker=r.installing;
      if (worker) await new Promise(resolve=>worker.addEventListener('statechange',()=>{
        if(worker.state==='redundant') resolve();
      }));
    }''')
    expect(page.locator('#offline')).to_have_attribute('data-ready','true')
    assert page.evaluate('''async () => (await caches.keys()).every(key=>!key.includes('broken-'))''')
    config.write_text(original)
    css=served/'style.css'
    css.write_text(css.read_text()+'\n:root{--browser-test-update:1}\n')
    subprocess.run(['python3','scripts/package_offline.py'],cwd=served.parent,check=True)
    page.evaluate('''async () => {
      const r=await navigator.serviceWorker.getRegistration();
      await r.update();
    }''')
    updated=json.loads(config.read_text().split('=',1)[1].strip().rstrip(';'))['version']
    page.wait_for_function('''version => caches.keys().then(keys=>keys.filter(k=>k.includes('geography-study:')).length===1 &&
                         keys.some(k=>k.endsWith(version)))''',arg=updated,timeout=45000)
    page.reload()
    expect(page.locator('#offline')).to_have_attribute('data-ready','true')
    assert page.evaluate("JSON.parse(localStorage.getItem('geography-study.history'))") == history

    context.set_offline(True)
    page.close()
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: third_party.append(request.url)
            if not request.url.startswith(url) else None)
    page.goto(url,wait_until='domcontentloaded',timeout=30000)
    expect(page.locator('#offline')).to_have_attribute('data-ready','true',timeout=45000)
    assert page.evaluate("""async () => {
      const name=(await caches.keys()).find(key=>key.includes('geography-study:'));
      const assets=await (await caches.open(name)).keys();
      const responses=await Promise.all(assets.map(asset=>fetch(asset.url)));
      const countries=await (await fetch('./data/countries.json')).json();
      const catalog=await (await fetch('./data/rankings/catalog.json')).json();
      return assets.length===20 && responses.every(response=>response.ok) &&
        countries.countries.length===197 && catalog.rankings.length>=354;
    }""")
    page.get_by_role('searchbox',name='国・首都を検索').fill('東京')
    page.locator('.results').get_by_role('button',name='日本',exact=False).first.click()
    expect(page.locator('#country-card h2')).to_have_text('日本')
    page.locator('#tabs').get_by_role('link',name='統計',exact=True).tap()
    page.get_by_role('searchbox',name='品目・指標検索').fill('商用車')
    page.get_by_label('指標',exact=True).select_option('oica-production-types-2025-commercial-vehicle-production')
    expect(page.get_by_text('車種別の全報告国を確認できていません。',exact=False).first).to_be_visible()
    expect(page.locator('tbody tr')).to_have_count(5)
    page.get_by_role('searchbox',name='品目・指標検索').fill('小麦')
    expect(page.locator('tbody tr').first).to_be_visible()
    page.locator('#tabs').get_by_role('link',name='暗記',exact=True).tap()
    page.get_by_label('出題形式').select_option('card')
    page.get_by_role('button',name='学習を始める').click()
    page.get_by_role('button',name='カードをめくる').click()
    page.get_by_role('button',name='覚えた',exact=True).click()
    with page.expect_navigation(wait_until='load'):
        page.evaluate('setTimeout(() => location.reload(), 0)')
    expect(page.locator('#offline')).to_have_attribute('data-ready','true')
    assert page.evaluate("JSON.parse(localStorage.getItem('geography-study.history'))") != history
    # Simulate a partially evicted package while retaining the user's history.
    assert page.evaluate('''async () => {
      const name=(await caches.keys()).find(key=>key.includes('geography-study:'));
      const cache=await caches.open(name);
      return cache.delete(new URL('./maps/world.svg',location.href));
    }''')
    page.get_by_role('button',name='設定').click()
    page.get_by_role('button',name='オフライン保存を再確認').click()
    expect(page.locator('#offline')).to_have_attribute('data-ready','false')
    context.set_offline(False)
    page.get_by_role('button',name='オフライン保存を再確認').click()
    expect(page.locator('#offline')).to_have_attribute('data-ready','true',timeout=45000)
    assert page.evaluate("JSON.parse(localStorage.getItem('geography-study.history'))") != history
    assert not errors, errors
    assert not third_party, third_party
    context.close()


def certificate_for_local_test(root):
    cert=root/'localhost.crt'
    key=root/'localhost.key'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=127.0.0.1',
                    '-addext','subjectAltName=IP:127.0.0.1','-keyout',key,'-out',cert],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    public=subprocess.check_output(['openssl','x509','-in',cert,'-pubkey','-noout'])
    der=subprocess.check_output(['openssl','pkey','-pubin','-outform','DER'],input=public)
    fingerprint=base64.b64encode(hashlib.sha256(der).digest()).decode()
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert,key)
    return tls,f'--ignore-certificate-errors-spki-list={fingerprint}'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--webkit',action='store_true',help='Use Playwright WebKit and the trusted localhost origin')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary, sync_playwright() as playwright:
        root=Path(temporary)
        shutil.copytree(ROOT/'docs',root/'docs')
        (root/'geography-study').symlink_to(root/'docs',target_is_directory=True)
        shutil.copytree(ROOT/'scripts',root/'scripts')
        handler=lambda *args,**kwargs: QuietHandler(*args,directory=root,**kwargs)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler)
        scheme='http' if args.webkit else 'https'
        if not args.webkit:
            tls,trust_local_certificate=certificate_for_local_test(root)
            server.socket=tls.wrap_socket(server.socket,server_side=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            if args.webkit:
                browser=playwright.webkit.launch()
            else:
                browser=playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),
                                                   args=[trust_local_certificate])
            exercise(browser,f'{scheme}://127.0.0.1:{server.server_port}/geography-study/',root/'docs')
            browser.close()
        finally:
            server.shutdown()
    engine='WebKit' if args.webkit else 'Chromium HTTPS'
    print(f'PASS: {engine} mobile subpath, offline readiness and reload, map and quiz, backup/restore, failed/successful cache updates')


if __name__=='__main__':
    main()
