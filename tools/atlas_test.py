"""Проверка карты и экспериментов. Запустить из корня с установленным Playwright."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from threading import Thread

from playwright.sync_api import sync_playwright


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(page, url):
    page.set_default_timeout(9000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('https://**', lambda r: r.abort())
    page.goto(url)
    assert page.locator('.node').count() == 24
    for width in (320, 390, 768, 820, 1366):
        page.set_viewport_size(dict(width=width, height=844))
        page.wait_for_function("""() => {
          const field = document.querySelector('#field');
          return field.querySelector('canvas').width === field.clientWidth;
        }""")
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.wait_for_function("""() => Array.from(document.querySelectorAll('.node')).every(b=>{
          const r=b.getBoundingClientRect();
          return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('button')===b;
        })""")

        if width == 390:
            box = page.locator('.node').first.bounding_box()
            page.mouse.move(box['x']+16, box['y']+16)
            page.mouse.down()
            page.wait_for_selector('.scope')
            page.mouse.up()
            page.wait_for_selector('.scope', state='detached')

    page.wait_for_function("() => innerWidth === 1366 && document.querySelector('#field canvas').width>700")
    field = page.locator('#field').bounding_box()
    x, y = field['x'] + 30, field['y'] + 150
    first = page.locator('.node').first
    initial = first.bounding_box()
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+295, y+135, steps=5)
    page.mouse.up()
    page.wait_for_function("x=>Math.abs(document.querySelector('.node').getBoundingClientRect().x-x)>5", arg=initial['x'])
    page.click('#reset')
    page.wait_for_function("x=>Math.abs(document.querySelector('.node').getBoundingClientRect().x-x)<1", arg=initial['x'])
    page.click('.node[data-id="17"]')
    page.wait_for_selector('[data-open="17"]')
    page.click('#listing')
    page.click('#catalog [data-id="24"]')
    page.click('#tryLab')
    page.wait_for_url('**/#demo-24')
    assert not page.locator('[data-v="tasks"]').count()
    page.click('#bk')
    page.click('#toMap')
    page.click('#theme')
    page.reload()
    assert page.evaluate("document.documentElement.dataset.theme") == 'light'
    page.click('[data-open="1"]')
    page.click('[data-v="lab"]')
    page.click('.labnext')
    page.click('.labnext')
    page.click('.labnext')
    page.wait_for_selector('.task')
    assert page.evaluate("Object.keys(S.solved).length") == 0

    page.set_viewport_size(dict(width=360, height=780))
    for lesson in range(1, 25):
        page.evaluate("id=>go('#demo-'+id)", lesson)
        page.wait_for_function("id=>LV.id===id && !!document.querySelector('.lab canvas')", arg=lesson)
        canvas = page.locator('.lab canvas')
        rect = canvas.bounding_box()
        renders = set()
        for x, y in ((15, 15), (180, 95), (320, 160)):
            page.mouse.click(rect['x']+rect['width']*x/360, rect['y']+rect['height']*y/190)
            renders.add(canvas.evaluate("""c=>{
                const ctx=c.getContext('2d');
                const pixels=ctx.getImageData(0,0,c.width,c.height).data;
                let sum=0;
                for(let i=0;i<pixels.length;i+=13)sum+=pixels[i];
                return sum;
            }"""))
        assert len(renders)>1, lesson
        for step in (1, 2):
            page.locator('.labnext').evaluate('b=>b.click()')
            assert page.locator('.labdesc h3').inner_text().startswith(f'{step+1}.')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), lesson
        # Находим точку управления для цели и проверяем настоящим кликом.
        x, y = page.evaluate('''() => {
            const goal=MISSIONS[LV.id-1][0], lab=LABS[LV.id];
            for(let x=6;x<360;x+=6)for(let y=6;y<190;y+=6)
              if([-3,0,3].every(d=>lab.interact(x+d,y+d,0,2)===goal))return [x,y];
        }''')
        page.mouse.click(rect['x']+rect['width']*x/360, rect['y']+rect['height']*y/190)
        page.locator('.challenge button').evaluate('b=>b.click()')
        assert page.evaluate('medalCount()') == lesson, lesson
        page.locator('.rewind').evaluate('b=>b.click()')
        assert page.locator('.labback').is_disabled()
    page.reload()
    assert page.evaluate('medalCount()') == 24
    assert page.evaluate('S.xp') == 0
    assert not errors, errors
    assert page.evaluate("Object.keys(S.solved).length") == 0
    print('Карта, переходы, 72 шага экспериментов и 24 медали проверены.')


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    handler = partial(Handler, directory=root)
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=which('chromium') or which('google-chrome'))
        try:
            check(browser.new_page(reduced_motion='reduce'), f'http://127.0.0.1:{server.server_port}/')
        finally:
            browser.close()
            server.shutdown()
