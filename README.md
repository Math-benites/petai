<p align="center"><img src="docs/petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">Barra de consumo para <b>Claude Code</b> e <b>Codex</b> no Windows, sempre no topo, com um mascote pixel que reage ao que está acontecendo.</p>

> Projeto não oficial, sem afiliação com a Anthropic nem com a OpenAI.

## Como fica

![Barra com Claude e Codex](docs/barra.png)

![Os dois contando piada](docs/piada.png)

![Modo cartão](docs/cartao.png)

## O que mostra

| | Claude Code | Codex |
|---|---|---|
| Aparece quando | você está logado no `claude` | você está logado no `codex` |
| Uso | sessão de 5h e limites semanais (7d), com tempo até o reset | sessão de 5h e semana (7d), com tempo até o reset |
| Barras | laranja | azul |
| Mascote | laranja, reage ao que o Claude faz | o mesmo mascote, preto com olhos azuis, reage ao Codex |

- **Só um logado:** mostra só ele. **Nenhum logado:** não mostra uso e avisa para rodar `claude` ou `codex` na CLI.
- **Os dois logados:** o Claude fica na linha de cima e o Codex embaixo. Os mascotes dividem o cenário, se cumprimentam, comemoram quando o outro termina e contam piadas um para o outro. Sozinho, o mascote conta a piada para você ("Tocar uma piada" no menu).
- Cenário com sol, lua e estrelas na hora real, **clima real** (chuva com guarda-chuva na mão) e efeitos visuais. Tudo desliga no menu.
- Modo **barra** (topo da tela, redimensionável em largura e altura) ou **cartão**.
- Só biblioteca padrão do Python (tkinter). Sem `pip`, sem Electron.

## Instalar

Dê dois cliques em **`Instalar.cmd`** (ou `setup.pyw`). O assistente, em português, pergunta a pasta, atalhos, se inicia com o Windows e a aparência, e instala só para o seu usuário, sem administrador (`%LOCALAPPDATA%\Programs\ClaudePet`). Para desinstalar: Configurações > Aplicativos, ou `setup.pyw --uninstall`.

Instalação silenciosa:

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Requer Windows 10/11 e Python 3 com tkinter. Sem Python, o `Instalar.cmd` oferece instalar o 3.12 pelo `winget`.

## Usar

Sem instalar: **`Abrir.cmd`** (ou `pythonw claudepet.pyw`; `pythonw claudebar.py` abre só a barra, sem mascote).

- Arraste para mover; arraste a **borda direita** (largura) ou a **inferior** (altura: aumenta o cenário e os mascotes); clique no uso para abrir o painel.
- Botão direito: menu (barra/cartão, calibrar, piada, mostrar Codex, atualizações, sempre no topo).
- `–` minimiza para a bandeja; só uma instância roda por vez.
- Configuração em `%APPDATA%\ClaudeBar\`.

## De onde vêm os números

- **Claude:** `GET api.anthropic.com/api/oauth/usage` com o login do Claude Code (`~\.claude\.credentials.json`). Endpoint não documentado, pode mudar. Consulta a cada 5 min; se falhar, mantém o último valor real. Sem a API, usa uma estimativa local (marcada com `~`) lendo `~\.claude\projects`. Se o token expirar, rode `/login` no `claude`.
- **Codex:** lê o campo `rate_limits` dos arquivos de sessão em `~\.codex\sessions`, só localmente, sem rede. O limite aparece depois que o Codex registra o primeiro uso da janela.
- O mascote infere o estado lendo os transcripts. **Nenhum hook é instalado** e nenhuma configuração do Claude Code ou do Codex é alterada.

## Segurança e privacidade

- O token do Claude é lido do arquivo local e enviado **somente** a `api.anthropic.com` (HTTPS). Não é gravado nem logado. O login do Codex só é verificado (existe ou não), nunca enviado.
- **Clima (opcional, ligado por padrão):** consulta `ipwho.is` (seu IP público) e `api.open-meteo.com` (lat/lon arredondadas a ~11 km). Para evitar a consulta por IP use "Definir local do clima..."; para desligar, desmarque "Clima real na cena".
- Fora o clima, sem telemetria e sem downloads em tempo de execução. O app só lê `~\.claude` e `~\.codex` e grava em `%APPDATA%\ClaudeBar`.
- Distribuído como código Python, sem `.exe`, para não acionar bloqueio de antivírus.

## Atualizações automáticas

Verifica o repositório 20 s depois de abrir e a cada 6 h. Se houver versão maior, baixa, valida e reinicia no mesmo lugar. Menu: ligar/desligar, "Verificar agora" e "Reverter última atualização".

Segurança ([`updater.py`](updater.py)): só aceita `Math-benites/petai` e hosts do GitHub; cada arquivo precisa bater com o `MANIFEST.sha256`; só instala `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` e `VERSION`; a sintaxe é checada antes; qualquer falha deixa tudo como estava; pasta com `.git` nunca é atualizada. A autenticidade vem do HTTPS do GitHub e da conta dona do repositório; se isso não serve, desligue as atualizações.

**Publicar versão (mantenedor):** edite `VERSION`, rode `python tools/make_manifest.py`, commit e push.

## Licenças

- **Código** (`claudebar.py`, `claudepet.pyw`, `tray.py`, `updater.py`): MIT, ver [`LICENSE`](LICENSE). Cenário e animações adaptados de [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Arte do mascote** (`pet-assets/*.svg`): **não** é MIT. O personagem pertence à Anthropic e não há licença de redistribuição; uso pessoal apenas. Detalhes em [`pet-assets/NOTICE.md`](pet-assets/NOTICE.md). Se forkar, troque a arte ou peça permissão.
