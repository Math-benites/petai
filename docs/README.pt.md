<p align="center"><img src="petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">Duas mini pílulas sempre no topo do Windows: o consumo do <b>Claude Code</b> e do <b>Codex</b> ao lado de um mascote pixel animado que reage ao que cada ferramenta está fazendo.</p>

<p align="center"><a href="../README.md">English</a> · <b>Português</b></p>

> Projeto não oficial, sem vínculo com a Anthropic nem com a OpenAI.

## O que é

Uma pílula pequena por ferramenta, para ficar sobre a barra de título ou do sistema:

```
[mascote] ● 2h 14m · 37% | ● 4d 5h · 63%
```

- **Pílula do Claude:** mascote laranja. **Pílula do Codex:** mascote azul com olhos pretos; só aparece se você estiver logado no `codex` (dá para desligar no menu).
- Cada valor mostra o tempo que falta para o reset (sessão de 5 h e semana) e o consumo. A bolinha é **verde até 60%**, **amarela acima de 60%** e **vermelha acima de 80%**. Estimativas (sem dado real da API) ganham `~`.
- O mascote reage ao que a ferramenta faz (trabalhando, parado, concluiu, dormindo ao bater 100%) lendo os transcripts locais. **Nenhum hook é instalado** e nenhuma configuração do Claude Code ou do Codex é alterada.
- Só biblioteca padrão do Python (tkinter). Sem `pip`, sem Electron.

## Instalar

Dê dois cliques em **`Instalar.cmd`** (ou `setup.pyw`). O assistente pergunta pasta, atalhos e se inicia com o Windows, e instala só para o seu usuário, sem administrador (`%LOCALAPPDATA%\Programs\ClaudePet`). Desinstalar: Configurações > Aplicativos, ou `setup.pyw --uninstall`.

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Requer Windows 10/11 e Python 3 com tkinter. Sem instalar: **`Abrir.cmd`** (ou `pythonw claudepet.pyw`).

## Uso

- Arraste uma pílula para mover (cada uma lembra a posição). Botão direito: tamanho (mínimo / pequeno / médio), horários de reset ligado/desligado (mostra `5h: 37% | W: 63%`), atualizar, mostrar Codex, idioma, atualizações, minimizar para a bandeja, sair.
- O ícone da bandeja oculta/mostra as pílulas; só uma instância roda por vez. Ajustes em `%APPDATA%\ClaudeBar\`.

## De onde vêm os números

- **Claude:** `GET api.anthropic.com/api/oauth/usage` com o login do Claude Code (`~\.claude\.credentials.json`). Endpoint não documentado, pode mudar. Consulta a cada 5 min; em falha mantém o último valor real; sem API usa estimativa local (`~`). Se o token expirar, rode `/login` no `claude`.
- **Codex:** lê o campo `rate_limits` dos arquivos de sessão em `~\.codex\sessions`, só local, sem rede. O limite aparece quando o Codex registra o primeiro uso da janela.

## Segurança e privacidade

- O token do Claude é lido do arquivo local e enviado **somente** a `api.anthropic.com` (HTTPS); nunca é guardado nem logado. O login do Codex só é verificado (existe ou não).
- Sem telemetria e sem downloads em execução além da checagem de atualização.
- Distribuído como código Python, sem `.exe`.

## Atualização automática

Consulta o repositório 20 s após abrir e a cada 6 h; se houver versão nova, baixa, valida (manifesto SHA-256, extensões permitidas, sintaxe) e reinicia. Pasta com `.git` nunca é atualizada. Menu: ligar/desligar, "Verificar agora" e "Reverter última atualização".

## Licença

- **Código:** MIT ([`LICENSE`](../LICENSE)). Animações adaptadas de [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Arte do mascote** (`pet-assets/*.svg`): **não** é MIT; o personagem pertence à Anthropic; uso pessoal apenas. Ver [`pet-assets/NOTICE.md`](../pet-assets/NOTICE.md).
