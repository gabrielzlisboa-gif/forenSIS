"""App: início do exame e descrição digitada.

    python3 tests/test_app.py

Drive, Groq e câmera simulados (tests/mockdrive.py e câmera falsa do Chrome). Sai com erro na primeira falha.
"""
import sys, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from playwright.sync_api import sync_playwright
from mockdrive import Drive, serve, wire


def check(cond, msg):
    if not cond:
        print('FALHOU:', msg); sys.exit(1)
    print('ok  ', msg)


def main():
    d = Drive()
    httpd, base = serve()
    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'])
        ctx = br.new_context(viewport={'width': 412, 'height': 915}, locale='pt-BR', timezone_id='America/Sao_Paulo', permissions=['camera', 'microphone'])
        wire(ctx, d)
        ctx.add_init_script("localStorage.setItem('forensis_client_id','teste.apps.googleusercontent.com');localStorage.setItem('forensis_groq','gsk_teste');sessionStorage.setItem('forensis_session', JSON.stringify({token:'tok', tokenExp: Date.now()+3600000, acctEmail:'teste@exemplo.com'}));window.__csp=[];document.addEventListener('securitypolicyviolation',e=>window.__csp.push(e.effectiveDirective+' '+e.blockedURI));")
        pg = ctx.new_page()
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(base + 'index.html')
        pg.wait_for_selector('#noCase:not([hidden])', timeout=15000)
        check(pg.evaluate('VERSION') == '0.7.0', 'versão do app 0.7.0')

        # campo já vem com a hora atual
        v = pg.input_value('#newStart')
        now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
        got = datetime.datetime.strptime(v, '%Y-%m-%dT%H:%M').replace(tzinfo=now.tzinfo)
        check(abs((got - now).total_seconds()) < 120, 'início vem preenchido com a hora atual (%s)' % v)

        # caso novo sem mexer no campo: grava a hora atual
        pg.fill('#newCase', '2026 9003'); pg.click('#btnOpenCase')
        pg.wait_for_selector('#caseBox:not([hidden])')
        rec = pg.evaluate("dbGet('cases', '2026 9003')")
        check(rec.get('inicioExame', '')[:16] == v, 'caso novo grava o início sem precisar mexer (%s)' % rec.get('inicioExame'))
        check(pg.text_content('#caseStart').startswith('Início do exame: '), 'início aparece no caso aberto')

        # caso novo com hora corrigida
        pg.click('#btnSwitch'); pg.wait_for_selector('#noCase:not([hidden])')
        pg.fill('#newStart', '2026-12-18T08:30')
        pg.fill('#newCase', '2026 9001'); pg.press('#newCase', 'Enter')
        pg.wait_for_selector('#caseBox:not([hidden])')
        rec = pg.evaluate("dbGet('cases', '2026 9001')")
        check(rec['inicioExame'].startswith('2026-12-18T08:30:00-03:00'), 'hora corrigida é gravada com fuso (%s)' % rec['inicioExame'])
        check(pg.text_content('#caseStart') == 'Início do exame: 18/12/2026 08:30', 'mostra 18/12/2026 08:30')

        # reabrir caso existente não troca o início
        pg.click('#btnSwitch'); pg.wait_for_selector('#noCase:not([hidden])')
        check(pg.input_value('#newStart') != '2026-12-18T08:30', 'campo volta para a hora atual depois de abrir')
        pg.fill('#newStart', '2026-12-18T11:11'); pg.fill('#newCase', '2026 9001'); pg.click('#btnOpenCase')
        pg.wait_for_selector('#caseBox:not([hidden])')
        check(pg.evaluate("dbGet('cases', '2026 9001')")['inicioExame'].startswith('2026-12-18T08:30'), 'reabrir caso existente não troca o início')

        # caso.json e transcrição
        man = pg.evaluate("buildManifest('2026 9001', [], null, [], [], [], '2026-12-18T08:30:00-03:00')")
        check(man['inicioExame'] == '2026-12-18T08:30:00-03:00', 'caso.json leva inicioExame')
        man2 = pg.evaluate("buildManifest('2026 9001', [], {registros: [], inicioExame: '2026-12-18T07:00:00-03:00'}, [], [], [], null)")
        check(man2['inicioExame'] == '2026-12-18T07:00:00-03:00', 'sem início no aparelho, preserva o do caso.json remoto')
        man3 = pg.evaluate("buildManifest('2026 9001', [], null, [], [], [], null)")
        check(man3['inicioExame'] is None, 'caso antigo sem início: inicioExame nulo')
        tr = pg.evaluate("buildTranscript('2026 9001', [], [], '2026-12-18T08:30:00-03:00')")
        check(tr.splitlines()[1] == 'Início do exame: 18/12/2026 08:30', 'transcrição traz o início')

        # câmera simulada abre
        cam = pg.evaluate("navigator.mediaDevices.getUserMedia({video:true}).then(s=>{const n=s.getVideoTracks().length; s.getTracks().forEach(t=>t.stop()); return n}).catch(e=>String(e))")
        check(cam == 1, 'câmera simulada disponível')
        # descrição digitada: tela do caso, seção e foto
        texts = lambda: pg.evaluate("dbAll('textos').then(a=>a.sort((x,y)=>x.ts-y.ts).map(t=>({texto:t.text,sec:t.sec,foto:t.photoId,origem:t.origem,status:t.status})))")
        def digita(botao, texto, fim='#typerSave'):
            pg.click(botao); pg.wait_for_selector('#typer:not([hidden])')
            check(pg.evaluate("document.activeElement.id") == 'typerText', botao + ': campo abre com o teclado')
            pg.fill('#typerText', texto); pg.click(fim); pg.wait_for_selector('#typer', state='hidden'); pg.wait_for_timeout(300)
        digita('#btnType', 'sem foto, na tela do caso')
        t = texts()
        check(len(t) == 1 and t[0]['origem'] == 'digitado' and t[0]['status'] == 'ok' and not t[0]['foto'], 'texto sem foto gravado como digitado')
        digita('#btnType', 'não deve ficar', '#typerCancel')
        digita('#btnType', '   ')
        check(len(texts()) == 1, 'cancelar ou salvar vazio não grava nada')
        pg.evaluate("openSection('les')"); digita('#btnSecType', 'sem foto, na seção')
        check(texts()[-1]['sec'] == 'les', 'texto da seção vai para a seção')
        pg.click('#btnSecCam'); pg.wait_for_function("() => cam.stream && document.querySelector('#video').videoWidth > 0")
        pg.click('#shutter'); pg.wait_for_selector('#vwType', state='visible'); pg.wait_for_timeout(1000)
        pg.screenshot(path='/tmp/fs/foto.png')
        digita('#vwType', 'ferida contusa frontal')
        t = texts()[-1]
        check(t['foto'] and t['texto'] == 'ferida contusa frontal', 'digitada na foto nova fica ligada à foto')
        check(pg.input_value('#vwDesc textarea') == 'ferida contusa frontal', 'aparece sob a foto')
        check('digitada' in pg.text_content('#vwDesc'), 'com a etiqueta digitada')
        pg.click('#vwType'); pg.fill('#typerText', 'salva pelo voltar'); pg.go_back(); pg.wait_for_selector('#typer', state='hidden'); pg.wait_for_timeout(300)
        check(texts()[-1]['texto'] == 'salva pelo voltar' and pg.is_visible('#viewer'), 'voltar do Android salva e mantém a foto aberta')
        pg.click('#vwClose'); pg.wait_for_timeout(500); pg.screenshot(path='/tmp/fs/secao.png')
        pg.evaluate("show('vCaso')"); pg.wait_for_timeout(500); pg.screenshot(path='/tmp/fs/caso.png')
        man = pg.evaluate("dbAll('textos').then(a=>buildManifest('2026 9001', [], null, a, [], [], null))")
        check(all(r['origem'] == 'digitado' for r in man['registros']), 'caso.json leva origem digitado')

        check(not pg.evaluate('window.__csp'), 'nenhum bloqueio da CSP')
        check(not errors, 'sem erros de JavaScript %s' % errors)
        br.close()
    httpd.shutdown()
    print('\napp: tudo certo')


if __name__ == '__main__':
    main()
