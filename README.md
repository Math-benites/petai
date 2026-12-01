# cclaude

Barra de consumo do **Claude Code** para Windows, sempre no topo, com um mascote pixel que reage ao que o Claude está fazendo.

- Uso da **sessão de 5h** e dos **limites semanais** (7d), com tempo até o reset.
- Mascote animado: lendo, escrevendo, rodando comandos, testes, commit, pensando, erro, pronto, dormindo, piadas aleatórias.
- O mascote também avisa quando a conversa está sendo **compactada** (`/compact` ou automática) e quando o
  **contexto está quase cheio** (≥ 90%), lendo só os transcripts.
- Mini-cenário com sol, lua e estrelas que acompanha a hora real.
- **Clima real** na cena (limpo, nublado, neblina, chuva, neve, tempestade) e **efeitos visuais**: vagalumes e
  estrelas cadentes à noite, estrelas piscando, nuvens à deriva, faíscas enquanto o Claude trabalha, brilho ao
  terminar, borda pulsando quando precisa de você e animação de abertura. Tudo pode ser desligado no menu
  ("Efeitos visuais", "Clima real na cena"); "Prévia do clima" mostra cada condição.
- **Codex** (opcional): se você estiver logado no Codex, aparece uma segunda linha embaixo da do Claude com as barras **azuis** de 5h e 7d, e na cena surge um
  parceiro: o mesmo mascote, preto com olhos azuis, que reflete o estado do Codex (escrevendo, parado, dormindo), comemora
  quando ele termina, cumprimenta quando o Claude termina e de vez em quando o Claude vai até ele para se cumprimentarem (lidas do `rate_limits` dos rollouts em
  `~\.codex\sessions`, sem rede). Só mostra o que estiver logado; sem nenhum login avisa para rodar `claude` ou
  `codex` na CLI. Menu: "Mostrar uso do Codex".
- Modo **barra** (horizontal, no topo da tela) ou **cartão**.
- Só biblioteca padrão do Python (tkinter). Sem `pip`, sem Electron.

> Projeto não oficial, sem afiliação com a Anthropic.

## Instalação (assistente)

Dê dois cliques em **`Instalar.cmd`** (ou em `setup.pyw`). O assistente, em português, pergunta a pasta, os atalhos
(Menu Iniciar / Área de Trabalho), se deve **iniciar com o Windows** (recomendado) e a aparência (barra ou cartão),
copia os arquivos e abre o programa. Instala só para o seu usuário, sem administrador:

- arquivos em `%LOCALAPPDATA%\Programs\ClaudePet`;
- atalhos no Menu Iniciar; inicialização em `HKCU\...\Run`;
- entrada em **Configurações > Aplicativos instalados** para desinstalar (ou `setup.pyw --uninstall`).

Instalação silenciosa, para a TI ou scripts:

```powershell
pythonw setup.pyw --silent --no-launch                  # padrão: inicia com o Windows
pythonw setup.pyw --silent --no-autostart --desktop --mode card
pythonw setup.pyw --uninstall --silent --purge          # remove também as configurações
```

Requer Windows 10/11 e Python 3 com tkinter. Se não houver Python, o `Instalar.cmd` avisa e, com o seu OK
(`S/N`), instala o Python 3.12 pelo `winget`, só para o seu usuário e sem administrador; sem `winget`, abre a página
de download do python.org. Como o instalador é um script Python (sem `.exe`
próprio), ele não aciona o bloqueio de antivírus a executáveis desconhecidos.

## Atualizações automáticas

O app verifica o repositório 20 s depois de abrir e a cada 6 h (um `GET` ao arquivo `VERSION`). Se houver versão
maior, baixa o pacote, valida, troca os arquivos e **reinicia sozinho no mesmo lugar da tela**, avisando
"Atualizado para vX". Menu do botão direito: "Atualizações automáticas" (liga/desliga), "Verificar atualizações agora" e
"Reverter última atualização" (a versão anterior fica em `.backup`).

Como é feito com segurança (veja [`updater.py`](updater.py)):

- só o repositório `Math-benites/cclaude` e hosts do GitHub são aceitos, inclusive nos redirecionamentos;
- o pacote precisa bater, arquivo por arquivo, com o `MANIFEST.sha256` (SHA-256); caminhos suspeitos, `..` e entradas
  fora da pasta são rejeitados; só se instalam `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` e `VERSION`
  (nunca `.exe`, `.dll`, `.cmd`);
- a sintaxe dos `.py`/`.pyw` é checada antes de instalar, e qualquer falha deixa a instalação como estava;
- uma pasta com `.git` (cópia de desenvolvimento) nunca é atualizada.

**Limite honesto:** a autenticidade vem do HTTPS do GitHub e da conta dona do repositório. O manifesto protege contra
download corrompido, não contra quem controla o repositório. Se isso não serve para você, desligue as atualizações
automáticas no menu.

**Publicar uma versão nova (mantenedor):** edite `VERSION`, rode `python tools/make_manifest.py`, faça commit e push.

## Como rodar (sem instalar)

Dê dois cliques em **`Abrir.cmd`** (abre o mascote; sem Python, avisa para rodar o `Instalar.cmd`). Ou pela linha de comando:

Requer Windows e Python 3 com tkinter (instalador padrão do python.org já inclui).

```powershell
pythonw claudepet.pyw     # mascote + barra de uso (recomendado)
pythonw claudebar.py      # só a barra de uso, sem mascote
```

**Bandeja do sistema:** o app fica na área de notificação (ao lado do volume). Clique no botão `–` da barra ou
use "Minimizar para a bandeja" para ocultar, e clique no ícone da bandeja para mostrar de novo. O botão direito no
ícone abre o menu (Ocultar/Mostrar, barra/cartão, sempre no topo, "Iniciar com o Windows", Sair). Abrir o app de
novo com ele já rodando só traz a janela de volta (instância única). "Iniciar com o Windows" é opcional, desligado
por padrão, e grava só em `HKCU\...\Run` do seu usuário.

Uso: arraste para mover, clique no mascote, clique na área de uso para abrir o painel, botão direito para o menu
(alternar barra/cartão, prévia do dia, calibrar, sempre no topo, sair). Configuração em `%APPDATA%\ClaudeBar\`.

## De onde vêm os números

1. **API de uso (valor real).** `GET https://api.anthropic.com/api/oauth/usage` com o login do Claude Code,
   lido de `~\.claude\.credentials.json`. É um endpoint **não documentado** e pode mudar sem aviso.
   Se o token expirar, abra o `claude` e rode `/login`. O app não renova o token sozinho.
   A API é consultada a cada 5 min (ela responde 429 se for consultada com mais frequência); se falhar, o app
   mantém o **último valor real** salvo em vez de uma estimativa, e os limites da estimativa local são
   recalibrados automaticamente a cada leitura real.
2. **Estimativa local (marcada com `~`).** Soma os tokens dos transcripts em `~\.claude\projects\**\*.jsonl`.
   Só enxerga o uso do Claude Code neste PC. Use "Calibrar com % reais" no menu para ajustar.

O mascote infere o estado lendo os mesmos transcripts. **Nenhum hook é instalado** e nenhuma configuração do
Claude Code é alterada.

## Segurança e privacidade

- O token OAuth é lido do arquivo local e enviado **somente** para `api.anthropic.com` (HTTPS). Não é gravado,
  logado nem enviado a outro lugar.
- **Clima (opcional, ligado por padrão):** consulta `ipwho.is` (recebe seu IP público, para descobrir a cidade
  aproximada) e `api.open-meteo.com` (recebe latitude/longitude **arredondadas a 0,1°, ~11 km**) a cada 20 min.
  Nenhum dado do Claude, token ou arquivo sai nessas chamadas. Para evitar a consulta por IP, use "Definir local do
  clima..." e informe `lat,lon`; para desligar tudo, desmarque "Clima real na cena".
- Fora o clima, nenhuma telemetria e nenhum download em tempo de execução.
- O app só lê arquivos em `~\.claude` e grava sua própria configuração em `%APPDATA%\ClaudeBar`.
- Sem dependências externas: o que roda é o código deste repositório mais a biblioteca padrão do Python.
- Revise o código antes de rodar: [`claudebar.py`](claudebar.py) (rede e token) e [`claudepet.pyw`](claudepet.pyw).

Ambientes corporativos com antivírus/EDR podem bloquear executáveis não assinados. Por isso o projeto é
distribuído como código Python, sem `.exe`. Se precisar de um binário, o caminho legítimo é assinar o build
(certificado de assinatura de código) e pedir à TI para liberar pelo hash ou pelo certificado.

## Licenças

- **Código** (`claudebar.py`, `claudepet.pyw`, `tray.py`, `updater.py`): MIT, ver [`LICENSE`](LICENSE).
- A lógica do cenário e das animações foi adaptada de
  [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Arte do mascote** (`pet-assets/*.svg`): **não** está sob a licença MIT. O personagem pertence à Anthropic e
  nenhuma licença de redistribuição foi encontrada. Detalhes em [`pet-assets/NOTICE.md`](pet-assets/NOTICE.md).
  Se você forkar ou reutilizar, remova ou substitua a arte e obtenha permissão antes de qualquer uso além do pessoal.
