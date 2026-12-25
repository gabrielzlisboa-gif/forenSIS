# forenSIS (piloto)

App para o exame pericial: fotos e ditado no mesmo registro, enviados direto do celular de serviço para o Google Drive com conferência de integridade (SHA-256), e um hub no computador para revisar, escrever o laudo e fechar o caso.

**Estado:** app do celular v0.7.0 · hub v0.14.0. Fases 0 a 4 feitas; fase 5 em andamento (piloto com casos reais, em paralelo ao fluxo atual).

## Casos reais e casos de teste

- O caso é **ano + número curto** (`2026 4151`). De `9000` a `9999` são casos de teste, que ficam em `DPT_BETA/Morto/<ano>/`.
- Casos reais vão para a **pasta oficial do ano** (`DPT/Morto/<ano>`), escolhida no hub em **Pasta oficial** pelo seletor do Google (Google Picker), uma vez por ano. A escolha fica em `DPT_BETA/forensis_config.json`, que o celular lê.
- Permissão restrita do Drive (`drive.file`): o app só alcança o que ele mesmo criou e a pasta do ano escolhida. Os casos antigos, os arquivos do script e o resto do `DPT/` continuam invisíveis e intocados.
- Caso real sem pasta oficial escolhida: as fotos ficam guardadas no celular, com aviso, e sobem quando a pasta for escolhida.
- Endereço próprio; o app de ditado atual (`transcricao-forense`) não é alterado e segue como reserva durante o piloto.

### Configurar a pasta oficial (uma vez)
1. No Google Cloud, no mesmo projeto do ID do cliente OAuth: ativar a **Google Picker API**.
2. Em Credenciais, criar uma **chave de API**; restringir a sites `https://gabrielzlisboa-gif.github.io/*` e à API Google Picker.
3. No hub: **Pasta oficial** → colar a chave → **Escolher a pasta do ano…** → DPT › Morto › 2026. A chave fica só neste navegador.

## Segurança

- **Drive:** escopo `drive.file` — o app só alcança o que ele mesmo criou e a pasta do ano escolhida no seletor do Google.
- **Conta Google:** verificação em duas etapas.
- **Caso fechado:** `.7z` com AES-256 e nomes cifrados; senha de no mínimo 8 caracteres, nunca gravada.
- **Política de segurança de conteúdo (CSP)** nas duas páginas: só roda o script do próprio app (conferido pelo hash), o login do Google e arquivos do site (o hub também carrega o seletor de pastas do Google, `apis.google.com`, só quando aberto); a página só conversa com o Drive, o login do Google e o Groq (o hub, sem o Groq). Bloqueia script injetado e envio de dados para qualquer outro endereço. **Depois de editar o `<script>` de `index.html` ou `hub.html`, rode `python3 tools/csp.py`**: sem isso a página não abre (os testes acusam).
- **Não abre dentro de outra página** (proteção contra clickjacking; o GitHub Pages não manda `X-Frame-Options`).
- **Pasta oficial:** o arquivo `forensis_config.json` só é aceito com ano de 4 dígitos e id de pasta só com letras, números, `-` e `_`; a pasta escolhida tem de se chamar como um ano. A chave do seletor (Picker) fica só no navegador e é restrita ao endereço do app.
- **Sem dependências de terceiros em tempo de execução** além do login do Google: fontes (Inter e JetBrains Mono, licença OFL) e 7-Zip servidos pelo próprio site.
- **Ditado:** o áudio vai ao Groq; não contém dados pessoais.
- Decisões do beta (uso pessoal): endereço `github.io` compartilhado com o `transcricao-forense` e repositório público mantidos; sem PIN próprio no celular (vale o bloqueio do Android).

## Configuração do Google Cloud (uma vez)

1. Em [console.cloud.google.com](https://console.cloud.google.com), crie um projeto chamado `forenSIS`.
2. Em **APIs e serviços → Biblioteca**, ative a **Google Drive API**.
3. Em **Google Auth Platform** (tela de consentimento OAuth):
   - **Branding:** nome do app `forenSIS` e seu e-mail de suporte.
   - **Público:** tipo **Externo**, status **Em teste**; em **Usuários de teste**, adicione o seu e-mail.
   - **Acesso a dados:** adicione o escopo `.../auth/drive.file`.
4. Em **Clientes**, crie um cliente do tipo **Aplicativo da Web**, com a origem `https://gabrielzlisboa-gif.github.io` (sem URI de redirecionamento).
5. Cole o **ID do cliente** (termina em `.apps.googleusercontent.com`) nas configurações do app. O ID não é secreto; não use "chave secreta do cliente".

## Celular (`index.html`)

- **Início do exame:** ao abrir um caso novo, o campo de data e hora já vem com a hora atual (de luvas, não precisa mexer; corrija só se precisar). Fica no `caso.json` (`inicioExame`) e na transcrição; reabrir um caso existente não troca o valor.
- Câmera no próprio app (resolução máxima do sensor), foto congelada para conferir antes de enviar, tela cheia com zoom.
- Segurar para ditar; o ditado (Groq Whisper) fica ligado à foto ou solto na seção. Texto solto se arrasta até uma foto.
- **Digitar**, como alternativa ao ditado: na foto, na tela do caso e na da seção (os dois últimos sem foto). Não usa o Groq e funciona sem sinal; o texto vai no `caso.json` com `origem: "digitado"`, sem passar pelo dicionário de correções. O voltar do Android salva; "Cancelar" descarta.
- Fila sem sinal: tudo fica no aparelho até subir e ter o hash conferido no Drive. Hash divergente avisa e oferece "Reenviar".
- Exclusão de foto já enviada: vai para a lixeira do Drive e fica registrada no `caso.json`.
- Instalável (service worker): abre sem internet; versão nova entra na próxima abertura. Login renovado num toque em Câmera ou ao abrir caso, nunca durante a captura.
- Caso fechado no computador: o celular para de enviar e avisa; caso reaberto: volta a enviar. Pasta do caso apagada no Drive: o que falta enviar vai para uma pasta nova (nada já enviado é reenviado).
- Cópia local em .zip desligada por padrão.

## Hub no computador (`hub.html`)

- Mesmo endereço, mesma conta e mesmo ID de cliente; lê os casos de `DPT_BETA`.
- **Sem conflito com o celular:** o celular grava `caso.json`; o hub grava só `hub.json` por cima (correções, vínculos, seções, legendas, anotações, laudo). O texto ditado continua no `caso.json` e pode ser restaurado.
- **Início do exame** no cabeçalho: o do celular, corrigível aqui (a correção fica no `hub.json`; o `caso.json` não muda). Caso sem esse dado (aberto antes do app v0.6.0): sugere a hora da primeira foto. Não entra no "Copiar texto".
- **Fotos:** por seção, numeradas na ordem do anexo; filtros; hash conferido; corrigir descrições, arrastar texto até a foto, legenda, troca de seção.
  - **Zoom na foto** (aba Fotos e painel "Fotos desta frase" da aba Laudo): roda do mouse aproxima no ponto do cursor, arrastar move, duplo clique alterna entre ajustada e 100%; botões − + Ajustar 100% e, na aba Fotos, teclas + − 0. Volta ao ajuste ao trocar de foto.
  - **Descrição digitada:** "+ Descrição digitada" escreve a descrição da foto aberta no computador, para lesões que não deu para ditar no exame. Fica no `hub.json` com a etiqueta "digitada no computador", segue a seção da foto e entra no texto do laudo na posição da **hora da foto**. Move-se como um ditado; "excluir" tem desfazer; vazia some sozinha. Os ditados do celular não mudam.
  - Texto **digitado no celular** aparece com a etiqueta "digitada no celular" e, se ligado a uma foto, entra no texto do laudo na hora da foto.
  - **Mudar a seção de várias fotos:** "Selecionar várias" marca as miniaturas uma a uma ou a seção inteira; "Mudar seção" leva as fotos e as descrições delas, com "Desfazer". Se o texto do laudo já existe, ele não muda sozinho: a aba Laudo avisa.
- **Anotações:** seta, círculo, texto e recorte, móveis e editáveis; a cópia vai para `Editadas/` com hash conferido e o original não muda.
- **Laudo (uma tela só):** o texto nasce uma vez dos ditados (título da seção e um parágrafo por ditado) e depois é independente: o ditado do celular nunca muda. Corrigir, acrescentar e associar fotos: é só texto e **marcadores de foto**, e a frase onde está o marcador é a frase daquela foto. Clique numa foto de "Fotos do exame" para pôr o marcador no cursor, ou arraste-a para o texto; apagar o marcador desvincula; recortar e colar o leva junto. "Fotos desta frase" mostra a foto da frase do cursor; os dois blocos podem ser minimizados. Ditados que chegam depois e descrições digitadas na aba Fotos depois de o texto existir aparecem numa faixa ("Texto novo") para inserir. Ctrl+Z/Ctrl+Y próprios; "Remontar dos ditados".
  - **Foto que mudou de seção depois de o texto existir:** uma faixa avisa e destaca os parágrafos que ficaram na seção antiga. "Mover" leva cada um como está no laudo, com as fotos, para a seção certa (na ordem da hora da foto; cria o título se faltar); "Deixar como está" dispensa o aviso. Parágrafo que junta fotos de seções diferentes não é movido, só avisado. As seções são reconhecidas pelos títulos do texto: sem o título, não há aviso.
  - **O trabalho do forenSIS termina no "Copiar texto"** (texto e negrito), **sem** "(foto N)" por padrão, com opção para incluir; "Baixar .txt" faz o mesmo em arquivo. A IA e o Word ficam por conta do perito, fora do forenSIS.
  - Na aba Fotos, cada foto mostra as frases do texto em que é citada. No fechamento entra `laudo_texto.txt` (com "(foto N)"). Casos com dados das etapas de IA da v0.7 guardam esses dados no `hub.json`, que também vai no pacote.
- **Numeração própria do laudo:** entram no anexo as fotos citadas no texto (com marcador), numeradas Foto 1, 2, 3… na ordem em que aparecem pela primeira vez no texto, mais as incluídas à mão sem citação, que vão para o fim. As demais ficam fora. Mudar o texto renumera; o "(foto N)", os marcadores e as legendas seguem a mesma numeração.
- **Anexo para o Word:** páginas-imagem JPEG a 300 dpi (padrão 16 × 24,7 cm), 6, 4, 2 ou 1 foto com legenda; copiar, baixar .jpg/.zip ou imprimir. Clique numa foto para incluir ou retirar; retirar uma **citada** apaga também os marcadores dela no texto (a frase fica; ditados e vínculos não mudam), com "Desfazer".
- **Sanitizador de .docx:** mesma regra do script (de "QUESITOS" em diante, sem preâmbulo e descrição do fato, nome do periciando por [VÍTIMA]), mais cabeçalho, rodapé, notas, comentários, metadados, imagens e "Outros termos" por [OCULTO]. Só `.docx`.

## Fechar, reabrir

- **Fechar e trancar:** confere o hash de cada arquivo; monta `laudo_pericial.7z` (7-Zip, AES-256, nomes cifrados, sem compressão — JPEG não encolhe) com `Originais/`, `Editadas/`, `caso.json`, `hub.json`, `transcricao.txt`, o laudo final, o texto do laudo (`laudo_texto.txt`) e `SHA256SUMS.txt`; testa, extrai e confere; envia e confere o hash no Drive; marca a pasta como fechada e só então manda para a lixeira o que está no pacote. Ficam o `.7z` e o `_sanitizado.docx`. Se algo falhar antes do fim, nada é apagado.
- A senha é digitada duas vezes e não é gravada em lugar nenhum.
- Foto com hash divergente ou sem hash bloqueia o fechamento. Arquivo posto à mão na pasta é invisível ao app (`drive.file`): fica, com aviso; "Concluir limpeza" termina depois, com a senha.
- **Reabrir** (com a senha): confere cada arquivo com o `SHA256SUMS.txt` e devolve fotos, anotadas, `caso.json`, `hub.json` e transcrição; o pacote vira `laudo_pericial_anterior_*.7z` e entra em `anteriores/` no próximo fechamento.
- **Caso grande** (teste de carga, Chrome): 150 fotos + 20 anotadas (~480 MB) fecham em ~1 min e reabrem em ~40 s, sem contar a rede, com ~1,4 GB de memória na aba; 300 fotos (~950 MB) fecham com ~2,5 GB. Acima de ~600 MB o hub avisa para fechar outras abas. Antes de fechar ou reabrir, o acesso ao Google é renovado se faltar menos de 40 min.
- 7-Zip no navegador: `vendor/7z-wasm-1.2.0` (7-Zip 24.09, GNU LGPL + restrição unRAR, ver `License.txt`), servido pelo próprio site.

## Testes

Com Drive, login do Google, Groq e câmera simulados (nada sai do computador). Precisam do Python com Playwright e do Google Chrome.

    python3 tests/test_app.py   # app: início do exame, descrição digitada
    python3 tests/test_hub.py   # hub: início do exame, descrição digitada, zoom, retirar foto pelo anexo, mudar a seção em lote e mover parágrafos

## Fases

| Fase | Conteúdo | Situação |
|---|---|---|
| 0 | Login, pastas de teste, envio com SHA-256 | feita |
| 1 | Câmera no app, fila sem sinal | feita |
| 2 | Ditado ligado à foto, seções, tela cheia, exclusão | feita |
| 2.1 | Uso em campo: instalação, renovação do login, arrastar texto | feita |
| 3 | Hub: fotos, anotações, laudo, anexo | feita (ajustes contínuos) |
| 4 | Fechamento, reabertura, sanitizador, teste com caso grande | feita |
| 5 | Lançamento | em andamento: piloto com casos reais |

### 5 — Lançamento
- Dividir o `hub.html` (mais de 2.200 linhas) em arquivos por função — laudo, anotações, anexo, sanitizador, fechamento — para facilitar manutenção e auditoria de segurança. Sem mudança para o usuário. Com o código em arquivos, a CSP passa a valer sem o hash (e sem o `tools/csp.py`).
- Validar com o DPT o uso de conta Google pessoal para as fotos e o envio do áudio do ditado ao Groq.
- ~~Pasta real sem acesso ao Drive inteiro (Picker + `drive.file`)~~ e ~~fim do limite de casos fictícios~~: feitos (app v0.5.0, hub v0.8.0).
- Piloto em paralelo: casos reais no forenSIS, laudo oficial pelo fluxo de sempre; comparar tempo, fotos perdidas, problemas de envio e qualidade do texto.

### Adiados
- Domínio próprio (o `github.io` é compartilhado com o `transcricao-forense`; reavaliar se outros projetos forem publicados ali).
- Selagem do pacote fechado (hash ao e-mail institucional e/ou carimbo de tempo RFC 3161): só se o forenSIS entrar na cadeia de custódia do DPT ou se fotos fora do laudo passarem a ser pedidas no processo; avaliar na validação com o DPT.
- Escala métrica nas fotos e calibração no hub.
- Sanitização de outros nomes, CPF e endereços.
- Ditado pelo microfone do computador; anexo em formato de documento.
- Se o login falhar no app instalado, avaliar login por redirecionamento.
