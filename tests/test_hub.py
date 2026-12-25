"""Hub: início do exame, descrição digitada na aba Fotos e zoom da foto.

    python3 tests/test_hub.py

Drive e login simulados (tests/mockdrive.py). Sai com erro na primeira falha.
"""
import io, json, sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from PIL import Image
from playwright.sync_api import sync_playwright
from mockdrive import Drive, serve, wire, SESSION, FOLDER


def jpeg(w, h, color):
    b = io.BytesIO(); Image.new('RGB', (w, h), color).save(b, 'JPEG', quality=80); return b.getvalue()


def make_case(d, year_id, name, inicio):
    c = d.folder(name, year_id)
    ori = d.folder('Originais', c); d.folder('Editadas', c)
    ph = [('p1', 'ext', '2026-12-18T10:00:00-03:00', (180, 60, 60)),
          ('p2', 'les', '2026-12-18T10:05:00-03:00', (60, 180, 60)),
          ('p3', 'les', '2026-12-18T10:10:00-03:00', (60, 60, 180))]
    regs = []
    for pid, sec, ts, col in ph:
        data = jpeg(2400, 1600, col)
        fid = d.add('IMG_%s.jpg' % pid, ori, 'image/jpeg', data)
        import hashlib
        regs.append({'id': pid, 'tipo': 'foto', 'secao': sec, 'arquivo': 'Originais/IMG_%s.jpg' % pid, 'driveId': fid,
                     'capturadaEm': ts, 'sha256': hashlib.sha256(data).hexdigest(), 'largura': 2400, 'altura': 1600})
    regs += [{'id': 't1', 'tipo': 'texto', 'secao': 'ext', 'texto': 'cadáver do sexo masculino', 'textoOriginal': 'cadáver do sexo masculino', 'fotoId': 'p1', 'capturadaEm': '2026-12-18T10:01:00-03:00'},
             {'id': 't3', 'tipo': 'texto', 'secao': 'les', 'texto': 'orifício de entrada no tórax', 'textoOriginal': 'orifício de entrada no tórax', 'fotoId': 'p3', 'capturadaEm': '2026-12-18T10:11:00-03:00'}]
    man = {'formato': 'forensis-caso', 'versao': 1, 'caso': name, 'registros': regs}
    if inicio:
        man['inicioExame'] = inicio
    d.add('caso.json', c, 'application/json', json.dumps(man).encode(), {'forensis': 'app'})
    return c


def check(cond, msg):
    if not cond:
        print('FALHOU:', msg); sys.exit(1)
    print('ok  ', msg)


def main():
    d = Drive()
    root = d.folder('DPT_BETA'); morto = d.folder('Morto', root); y = d.folder('2026', morto)
    c1 = make_case(d, y, '2026 9002', '2026-12-18T09:55:00-03:00')
    c2 = make_case(d, y, '2026 9001', None)
    httpd, base = serve()
    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        ctx = br.new_context(viewport={'width': 1500, 'height': 950}, locale='pt-BR', timezone_id='America/Sao_Paulo')
        wire(ctx, d)
        ctx.add_init_script(SESSION + "window.__csp=[];document.addEventListener('securitypolicyviolation',e=>window.__csp.push(e.effectiveDirective+' '+e.blockedURI));")
        pg = ctx.new_page()
        pg.on('pageerror', lambda e: errors.append(str(e.stack or e)))
        pg.goto(base + 'hub.html')
        pg.wait_for_selector('#layout:not([hidden])', timeout=15000)
        check(pg.evaluate('HUB_VERSION') == '0.14.0', 'versão do hub 0.14.0')
        v = pg.evaluate("""mergeView({registros:[{id:'p',tipo:'foto',secao:'les',arquivo:'Originais/a.jpg',capturadaEm:'2026-12-18T10:00:00-03:00'},
          {id:'d',tipo:'texto',secao:'les',texto:'x',fotoId:'p',origem:'digitado',capturadaEm:'2026-12-18T11:30:00-03:00'},
          {id:'s',tipo:'texto',secao:'les',texto:'y',fotoId:null,origem:'digitado',capturadaEm:'2026-12-18T11:40:00-03:00'}]}, emptyHub('c'))""")
        a, b = v['texts']
        check(a['capturadaEm'][11:16] == '10:00' and a['digitadoEm'][11:16] == '11:30', 'digitada no celular entra na hora da foto')
        check(b['capturadaEm'][11:16] == '11:40' and not a.get('digitado'), 'sem foto, vale a hora em que foi escrita')
        check(pg.evaluate('S.name') == '2026 9002', 'abre o caso mais recente')

        # ── início do exame ──
        check(pg.input_value('#startInp') == '2026-12-18T09:55', 'início do exame vem do caso.json')
        check('do celular' in pg.text_content('#startOrig'), 'origem: do celular')
        pg.fill('#startInp', '2026-12-18T09:40'); pg.dispatch_event('#startInp', 'change')
        pg.wait_for_function("() => document.getElementById('saveState').textContent.includes('salvo')", timeout=8000)
        hub = d.json_of('hub.json')
        check(hub and hub.get('inicioExame', '').startswith('2026-12-18T09:40'), 'correção do início gravada no hub.json')
        check('corrigido no hub' in pg.text_content('#startOrig'), 'origem: corrigido no hub')
        man_c1 = [f for f in d.by_name('caso.json') if c1 in f['parents']][0]
        check(json.loads(man_c1['data'])['inicioExame'] == '2026-12-18T09:55:00-03:00', 'caso.json do celular não muda')

        # ── zoom (aba Fotos) ──
        pg.evaluate("select('p1')")
        pg.wait_for_function("() => document.getElementById('stageImg').naturalWidth > 0")
        pg.wait_for_timeout(200)
        box = pg.locator('#stage').bounding_box()
        cx, cy = box['x'] + box['width'] * 0.3, box['y'] + box['height'] * 0.4
        check(pg.evaluate("getComputedStyle(document.getElementById('stageImg')).transform") == 'none', 'foto começa ajustada')
        pct0 = pg.text_content('#stage .zp')
        pg.mouse.move(cx, cy)
        for _ in range(4): pg.mouse.wheel(0, -100); pg.wait_for_timeout(30)
        z = pg.evaluate('stageZoom.z')
        check(z > 1.5, 'roda do mouse aproxima (z=%.2f)' % z)
        check(pg.text_content('#stage .zp') != pct0, 'porcentagem atualiza (%s → %s)' % (pct0, pg.text_content('#stage .zp')))
        # o ponto sob o cursor continua sob o cursor
        img_bb = pg.locator('#stageImg').bounding_box()
        check(img_bb['width'] > box['width'], 'foto maior que a caixa depois do zoom')
        t0 = pg.evaluate("document.getElementById('stageImg').style.transform")
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + 120, cy + 60, steps=5); pg.mouse.up()
        check(pg.evaluate("document.getElementById('stageImg').style.transform") != t0, 'arrastar move a foto')
        pg.mouse.dblclick(cx, cy); pg.wait_for_timeout(50)
        check(pg.evaluate('stageZoom.z') == 1, 'duplo clique volta ao ajuste')
        pg.mouse.dblclick(cx, cy); pg.wait_for_timeout(50)
        pct = pg.text_content('#stage .zp')
        check(pct == '100%', 'duplo clique na foto ajustada vai a 100%% (%s)' % pct)
        pg.keyboard.press('0'); check(pg.evaluate('stageZoom.z') == 1, 'tecla 0 ajusta')
        pg.keyboard.press('+'); pg.keyboard.press('+')
        check(pg.evaluate('stageZoom.z') > 1.5, 'tecla + aproxima')
        pg.keyboard.press('-'); zz = pg.evaluate('stageZoom.z'); check(1 < zz < 1.6, 'tecla − afasta')
        pg.click('#stage .ztools button[aria-label^="Ajustar"]'); check(pg.evaluate('stageZoom.z') == 1, 'botão Ajustar')
        pg.click('#stage .ztools button[aria-label^="Mais"]'); check(pg.evaluate('stageZoom.z') > 1, 'botão +')
        pg.keyboard.press('ArrowRight')
        pg.wait_for_function("() => document.getElementById('stageImg').dataset.id && document.getElementById('stageImg').naturalWidth > 0")
        pg.wait_for_timeout(200)
        check(pg.evaluate('S.sel') != 'p1' and pg.evaluate('stageZoom.z') == 1, 'seta troca de foto e o zoom volta ao ajuste')

        # ── descrição digitada ──
        pg.evaluate("select('p2')"); pg.wait_for_timeout(100)
        check('Sem descrição' in pg.text_content('#descs'), 'foto 2 sem descrição')
        pg.click('#btnTyped')
        ta = pg.locator('#descs .desc textarea')
        check(ta.count() == 1 and pg.evaluate("document.activeElement.tagName") == 'TEXTAREA', 'cria caixa e põe o cursor nela')
        ta.type('ferida linear de 3 cm no hipocôndrio direito')
        pg.click('#phCaption')  # sai da caixa
        pg.wait_for_function("() => document.getElementById('saveState').textContent.includes('salvo')", timeout=8000)
        hub = d.json_of('hub.json')
        dg = list((hub.get('digitados') or {}).values())
        check(len(dg) == 1 and dg[0]['texto'].startswith('ferida linear') and dg[0]['fotoId'] == 'p2' and dg[0]['secao'] == 'les', 'digitada gravada no hub.json, na foto e na seção')
        check('digitada no computador' in pg.text_content('#descs'), 'etiqueta "digitada no computador"')
        check(pg.evaluate("S.view.texts.find(t=>t.digitado).capturadaEm") == '2026-12-18T10:05:00-03:00', 'ordem pela hora da foto')
        # abandonada vazia some
        pg.click('#btnTyped'); pg.click('#phCaption'); pg.wait_for_timeout(200)
        check(len(pg.evaluate("S.view.texts.filter(t=>t.digitado)")) == 1, 'digitada vazia abandonada some')

        # aba Laudo: o rascunho põe a digitada no lugar (seção Lesões, antes do ditado da foto 3)
        pg.click('.tab[data-tab="pLaudo"]'); pg.wait_for_timeout(300)
        txt = pg.text_content('#ledit').lower()
        check(txt.index('ferida linear') < txt.index('orifício de entrada') and txt.index('lesões') < txt.index('ferida linear'), 'texto do laudo: digitada na seção e na ordem da foto')
        # nova digitada depois do rascunho → barra de textos novos
        pg.click('.tab[data-tab="pFoto"]'); pg.evaluate("select('p1')"); pg.wait_for_timeout(100)
        pg.click('#btnTyped')
        check(pg.evaluate("document.activeElement === [...document.querySelectorAll('#descs .desc')].pop().querySelector('textarea')"), 'digitada nova fica depois do ditado da foto')
        pg.keyboard.type('livor de hipóstase dorsal'); pg.click('#phCaption')
        pg.wait_for_timeout(800)
        pg.click('.tab[data-tab="pLaudo"]'); pg.wait_for_timeout(300)
        nov = pg.text_content('#lNovos')
        check('Texto novo' in nov and 'livor de hipóstase' in nov, 'digitada depois do rascunho aparece em "Texto novo"')
        # excluir com desfazer
        pg.click('.tab[data-tab="pFoto"]'); pg.evaluate("select('p1')"); pg.wait_for_timeout(100)
        n0 = len(pg.evaluate("S.view.texts.filter(t=>t.digitado)"))
        pg.locator('#descs .desc', has_text='digitada').locator('button.tag', has_text='excluir').click()
        check(len(pg.evaluate("S.view.texts.filter(t=>t.digitado)")) == n0 - 1, 'excluir digitada')
        pg.locator('#banners button', has_text='Desfazer').first.click()
        check(len(pg.evaluate("S.view.texts.filter(t=>t.digitado)")) == n0, 'desfazer a exclusão')
        # mover a digitada para outra foto pelo vínculo
        tid = pg.evaluate("S.view.texts.find(t=>t.digitado && t.fotoId==='p1').id")
        pg.evaluate("linkText('%s','p3','p1')" % tid)
        check(pg.evaluate("S.view.texts.find(t=>t.id==='%s').capturadaEm" % tid) == '2026-12-18T10:10:00-03:00', 'movida para outra foto, segue a hora da nova foto')
        check(pg.evaluate("S.view.texts.find(t=>t.id==='t1').editado") is False, 'ditado do celular não foi editado')
        # o ditado original não muda: o hub nunca grava o caso.json
        check(not any(n == 'caso.json' for _, n in d.writes), 'hub não grava caso.json')

        # ── zoom no painel da aba Laudo ──
        pg.click('.tab[data-tab="pLaudo"]'); pg.wait_for_timeout(200)
        pg.evaluate("lShowIdx=0"); pg.locator('#ledit .mk').first.click(); pg.wait_for_timeout(100)
        pg.evaluate("renderLaudoSide && renderLaudoSide()")
        pg.wait_for_function("() => document.getElementById('lsImg').naturalWidth > 0", timeout=8000)
        bb = pg.locator('#lsImgBox').bounding_box()
        pg.mouse.move(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2); pg.mouse.wheel(0, -100); pg.mouse.wheel(0, -100); pg.wait_for_timeout(100)
        check(pg.evaluate('lsZoom.z') > 1.3, 'zoom no painel de foto da aba Laudo')
        check('hub-' not in pg.evaluate("exportDoc(S.hub.rascunho.doc, laudoNums(), true).text") and '09:40' not in pg.evaluate("exportDoc(S.hub.rascunho.doc, laudoNums(), true).text"), '"Copiar texto" sem data/hora do exame')

        # ── caso sem início no caso.json: sugere a 1ª foto ──
        pg.click('.tab[data-tab="pFoto"]')
        pg.select_option('#caseSel', c2); pg.wait_for_function("() => S.name === '2026 9001' && !document.getElementById('layout').hidden", timeout=10000)
        check(pg.input_value('#startInp') == '2026-12-18T10:00' and 'sugerido' in pg.text_content('#startOrig'), 'sem início: sugere a hora da 1ª foto')

        # ── retirar foto pelo anexo (caso em que a aba Laudo nunca foi aberta: p1 e p3 citadas, p2 não) ──
        T = "exportDoc(laudoDoc(), laudoNums(), %s).text"
        nums = lambda: pg.evaluate("Object.fromEntries(laudoNums())")
        tile = lambda i: pg.locator('#axGrid [data-photo="%s"]' % i)
        man = json.dumps(pg.evaluate('S.manifest'), sort_keys=True)
        check(not pg.evaluate('!!S.hub.rascunho') and nums() == {'p1': 1, 'p3': 2}, 'antes: p1 e p3 no anexo')
        plain = pg.evaluate(T % 'false')
        pg.click('#btnAnexo'); tile('p2').click()
        check(nums() == {'p1': 1, 'p3': 2, 'p2': 3}, 'não citada vai depois das citadas')
        tile('p1').click()
        check(nums() == {'p3': 1, 'p2': 2}, 'retirar a citada: sai do anexo e as outras renumeram')
        check(pg.evaluate(T % 'false') == plain, 'as frases ficam iguais')
        check('(foto 1)' in pg.evaluate(T % 'true') and '(foto 2)' not in pg.evaluate(T % 'true'), 'só a citada restante tem "(foto N)"')
        pg.locator('#banners [data-key="anexo"] button', has_text='Desfazer').click()
        check(nums() == {'p1': 1, 'p3': 2, 'p2': 3} and not pg.evaluate('!!S.hub.rascunho'), 'desfazer pelo aviso devolve tudo')
        tile('p1').click(); tile('p1').click()
        check(nums() == {'p3': 1, 'p1': 2, 'p2': 3}, 'incluída de novo, volta como não citada')
        pg.click('#axNone')
        check(nums() == {'p3': 1}, '"Só as citadas" não mexe no texto')
        pg.click('#axGen'); pg.wait_for_function("() => ax.pages.length === 1", timeout=8000)
        pg.wait_for_function("() => document.getElementById('saveState').textContent.includes('salvo')", timeout=8000)
        pg.click('#axClose'); pg.click('.tab[data-tab="pLaudo"]'); pg.wait_for_timeout(200)
        check(pg.locator('#ledit .mk').count() == 1, 'editor sem o marcador retirado')
        pg.click('#lUndo'); check(nums() == {'p1': 1, 'p3': 2}, 'Desfazer da aba Laudo devolve o marcador')
        # digitação ainda não gravada não se perde ao retirar
        pg.locator('#ledit p').last.click(); pg.keyboard.press('End'); pg.keyboard.type(' Nota final.')
        pg.evaluate("openAnexo()"); tile('p3').click()
        check('Nota final.' in pg.evaluate(T % 'false') and nums() == {'p1': 1}, 'retirar preserva o que acabou de ser digitado')
        check(json.dumps(pg.evaluate('S.manifest'), sort_keys=True) == man and pg.evaluate("S.view.texts.every(t => t.fotoId)"), 'ditados e vínculos intactos')
        dm = lambda par: pg.evaluate("p => dropMarker([p],'x')[0]", par)
        check(dm([{'t': 'ferida '}, {'f': 'x'}, {'t': '. Fim'}]) == [{'t': 'ferida. Fim'}], 'marcador antes de ponto: sem espaço sobrando')
        check(dm([{'t': 'a '}, {'f': 'x'}, {'t': ' '}, {'f': 'y'}]) == [{'t': 'a '}, {'f': 'y'}], 'duas fotos na frase: fica só a outra')
        check(dm([{'f': 'x'}, {'t': ' Ferida'}]) == [{'t': 'Ferida'}], 'marcador no início do parágrafo')
        check(dm([{'t': 'a '}, {'f': 'x'}, {'t': ' b '}, {'f': 'x'}]) == [{'t': 'a b'}], 'foto citada duas vezes: saem as duas')
        # ── mudar a seção de várias fotos e mover os parágrafos ──
        ph = [{'id': i, 'secao': sc, 'capturadaEm': w} for i, sc, w in [('a', 'ext', '1'), ('b', 'int', '3'), ('c', 'int', '2'), ('d', 'obs', '9')]]
        V = {'photos': ph, 'texts': []}
        H = lambda t: [{'t': t}]; Q = lambda t, *f: [{'t': t}] + [{'f': x} for x in f]
        mv = lambda doc, ids: pg.evaluate("([d,v,i]) => { const m = misplaced(d,v,i); return { doc: moveParagraphs(d,v,m.move).map(p => parText(p)), mixed: m.mixed.map(o => o.i), n: m.move.length }; }", [doc, V, ids])
        E, O = H('EXAME EXTERNO'), H('OBSERVAÇÕES')
        x = mv([E, Q('um', 'a'), Q('tres', 'b'), Q('dois editado', 'c'), [], O, Q('fim', 'd')], ['b', 'c'])
        check(x['doc'] == ['EXAME EXTERNO', 'um', '', 'EXAME INTERNO', 'dois editado', 'tres', '', 'OBSERVAÇÕES', 'fim'], 'cria o título no lugar certo e põe na ordem da hora')
        x = mv([E, Q('um', 'a'), Q('tres', 'b')], ['b'])
        check(x['doc'] == ['EXAME EXTERNO', 'um', '', 'EXAME INTERNO', 'tres'], 'título novo no fim do texto')
        x = mv([E, Q('tres', 'b'), [], H('EXAME INTERNO – TÓRAX'), Q('dois', 'c'), H('sem foto'), [], O], ['b'])
        check(x['doc'] == ['EXAME EXTERNO', '', 'EXAME INTERNO – TÓRAX', 'dois', 'sem foto', 'tres', '', 'OBSERVAÇÕES'], 'entra no fim da seção que já existe')
        x = mv([E, Q('junto', 'a', 'b')], ['b']); check(x['n'] == 0 and x['mixed'] == [1], 'fotos de seções diferentes: só avisa')
        check(mv([E, Q('tres', 'b')], [])['n'] == 0, 'foto que não mudou de seção não gera aviso')
        check(mv([Q('tres', 'b')], ['b'])['n'] == 0, 'sem título, sem aviso')

        S14 = "exportDoc(curDoc(),laudoNums(),false).text"
        pg.evaluate("() => { document.getElementById('axClose').click(); S.hub = emptyHub(S.name); S.hub.textos = {}; lHistReset(); changed(); select('p1'); }")
        pg.click('.tab[data-tab="pLaudo"]'); pg.wait_for_timeout(200)
        check(pg.locator('#lMuda').is_hidden(), 'sem mudança, sem faixa')
        pg.locator('#ledit p', has_text='orifício').click(); pg.keyboard.press('Home'); pg.keyboard.type('Editado: '); pg.wait_for_timeout(500)
        before = pg.evaluate(S14)
        pg.click('.tab[data-tab="pFoto"]'); pg.click('#mToggle')
        check(pg.locator('#mGo').is_disabled(), 'nada marcado: botão desligado')
        pg.locator('.tile[data-photo="p2"]').click(); pg.locator('.tile[data-photo="p3"]').click()
        check('2 fotos marcadas' in pg.text_content('#mCount') and pg.evaluate('S.sel') == 'p1', 'marcar não troca a foto aberta')
        check(pg.evaluate("(() => { const b = document.getElementById('mGo').getBoundingClientRect(); return document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2).id; })()") == 'mGo', 'aviso não cobre o botão \"Mudar seção\"')
        pg.click('#mGo'); pg.wait_for_timeout(200)
        sec = "Object.fromEntries(S.view.photos.map(p => [p.id, p.secao]))"
        check(pg.evaluate(sec) == {'p1': 'ext', 'p2': 'int', 'p3': 'int'} and pg.evaluate("S.view.texts.find(t=>t.id==='t3').secao") == 'int', 'fotos e descrição mudam de seção')
        check(pg.evaluate('S.multi') is None and pg.evaluate(S14) == before, 'o texto do laudo não muda sozinho')
        pg.locator('#banners [data-key="sec"] button', has_text='Desfazer').click()
        check(pg.evaluate(sec) == {'p1': 'ext', 'p2': 'les', 'p3': 'les'}, 'desfazer a mudança de seção')
        pg.click('#mToggle'); pg.locator('.sec', has_text='Lesões externas').locator('.mall').click()
        check(pg.evaluate("[...S.multi].sort()") == ['p2', 'p3'], 'marcar a seção inteira')
        pg.click('#mGo'); pg.locator('#banners [data-key="sec"] button', has_text='Ver no laudo').click(); pg.wait_for_timeout(200)
        check('1 descrição mudou para Exame interno, mas no texto continua em Lesões externas' in pg.text_content('#lMuda') and pg.locator('#ledit p.muda').count() == 1, 'faixa e destaque na aba Laudo')
        pg.click('#lKeep'); check(pg.locator('#lMuda').is_hidden() and pg.evaluate(S14) == before, '"Deixar como está" dispensa sem mudar o texto')
        pg.click('#lUndo'); check(pg.locator('#lMuda').is_visible(), 'desfazer traz o aviso de volta')
        pg.click('#lMove'); pg.wait_for_timeout(100); after = pg.evaluate(S14)
        check(after.index('EXAME INTERNO') < after.index('Editado: orifício') and pg.locator('#lMuda').is_hidden() and pg.locator('#ledit .mk').count() == 2, 'parágrafo movido como estava editado, com a foto')
        pg.click('#lUndo'); check(pg.evaluate(S14) == before and pg.locator('#lMuda').is_visible(), 'desfazer o movimento')
        pg.click('#lRedoH'); check(pg.evaluate(S14) == after and pg.locator('#lMuda').is_hidden(), 'refazer o movimento')
        pg.locator('#ledit p').last.click(); pg.keyboard.press('End'); pg.keyboard.type(' Fim.'); pg.wait_for_timeout(500)
        pg.evaluate("flushSave()"); pg.wait_for_function("() => document.getElementById('saveState').textContent.includes('salvo no')", timeout=8000)
        pg.evaluate("reloadCase()"); pg.wait_for_timeout(500)
        check(pg.evaluate(S14).endswith('Fim.') and pg.locator('#lMuda').is_hidden(), 'recarregado do Drive: texto e aviso conferem')
        # caso anterior à v0.14, com a seção já mudada no hub
        pg.evaluate("() => { lStep('undo'); lStep('undo'); delete S.hub.mudou; lForce = true; changed(); }")
        check(pg.locator('#lMuda').is_visible() and pg.locator('#ledit p.muda').count() == 1, 'caso anterior à v0.14: a mudança já feita também gera aviso')
        check(json.dumps(pg.evaluate('S.manifest'), sort_keys=True) == man, 'caso.json intacto')
        check(pg.evaluate('window.__csp').__len__() == 0, 'nenhum bloqueio da CSP')
        check(not errors, 'sem erros de JavaScript %s' % errors)
        br.close()
    httpd.shutdown()
    print('\nhub: tudo certo')


if __name__ == '__main__':
    main()
