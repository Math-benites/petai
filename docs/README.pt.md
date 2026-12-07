<p align="center"><img src="petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">Um mascote em pixel art que mostra os limites de uso do seu <b>Claude Code</b> e do <b>Codex</b> no Windows, sempre no topo, e reage ao que eles estão fazendo.</p>

<p align="center"><a href="../README.md">English</a> · <b>Português</b> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.de.md">Deutsch</a> · <a href="README.zh.md">简体中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ru.md">Русский</a></p>

> Projeto não oficial, sem vínculo com a Anthropic ou a OpenAI.

## Prévia

![PETAI](img/pt/preview.gif)

![Modo barra do PETAI com Claude e Codex trabalhando](img/pt/bar.png)

![Os dois mascotes contando uma piada um ao outro](img/pt/joke.png)

## O que ele mostra

| | Claude Code | Codex |
|---|---|---|
| Aparece quando | você está logado no `claude` | você está logado no `codex` |
| Uso | limites da sessão de 5 horas e semanal (7d), com o tempo até o reset | limites da sessão de 5 horas e semanal (7d), com o tempo até o reset |
| Barras | laranja | azul |
| Mascote | laranja, reage ao que o Claude está fazendo | o mesmo mascote, preto com olhos azuis, reage ao Codex |

- **Só um logado:** mostra apenas esse. **Nenhum logado:** não mostra uso e pede para você rodar `claude` ou `codex` na CLI ("Faça login na CLI: rode `claude` ou `codex`").
- **Os dois logados:** Claude na linha de cima, Codex embaixo. Os mascotes dividem a cena, se cumprimentam, comemoram quando o outro termina e contam piadas um ao outro. Sozinho, o mascote conta a piada para você ("Tocar uma piada" no menu).
- Cena com sol, lua e estrelas em tempo real, **clima real** (a chuva vem com guarda-chuva na mão) e efeitos visuais. Tudo pode ser desligado pelo menu.
- **Cenário de acordo com onde você está:** zona rural (celeiro, moinho), cidade pequena (casinhas, igreja) ou capital (prédios com janelas acesas à noite), cada uma com ou sem mar (praia, coqueiros, barquinho). Detectado pela localização, ou escolha no menu > *Cenário*.
- **Chegou a 100% do limite?** O mascote tira férias rápidas: sai de cena e fica só uma placa pendurada "volto logo", com a mensagem "volto em breve" fixa na linha dele, até o limite renovar.
- Modo **barra** (no topo da tela, com largura e altura ajustáveis) ou modo **cartão**.
- Só biblioteca padrão do Python (tkinter). Sem `pip`, sem Electron.

## Idiomas

O PETAI escolhe automaticamente o idioma do seu Windows e usa inglês como alternativa. Você pode mudar pelo menu do botão direito > **Idioma**: English, Português, Español, Français, Deutsch, 简体中文, 日本語, Русский. Cada idioma tem suas próprias piadas do mascote.

## Instalação

Dê dois cliques em **`Instalar.cmd`** (ou `setup.pyw`). O assistente pergunta a pasta, os atalhos, se deve iniciar com o Windows e o visual, e instala só para o seu usuário, sem precisar de administrador (`%LOCALAPPDATA%\Programs\ClaudePet`). Para desinstalar: Configurações > Aplicativos, ou `setup.pyw --uninstall`.

Instalação silenciosa:

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Requer Windows 10/11 e Python 3 com tkinter. Sem Python, o `Instalar.cmd` se oferece para instalar o 3.12 pelo `winget`.

## Uso

Sem instalar: **`Abrir.cmd`** (ou `pythonw claudepet.pyw`; `pythonw claudebar.py` abre só a barra, sem o mascote).

- Arraste para mover; arraste a **borda direita** para mudar a largura ou a **borda inferior** para mudar a altura (isso escala a cena e os mascotes); clique no uso para abrir o painel.
- Botão direito: menu (barra/cartão, calibrar, piada, mostrar Codex, idioma, atualizações, sempre no topo).
- **Mini pill:** botão direito no mascote > **Mini pill** troca a barra por uma pílula minúscula, sempre no topo, com o mascote animado e `5h: 37% | W: 63%`, para camuflar em cima da barra do sistema. Cada valor tem a sua bolinha: verde até 60%, amarela acima de 60%, vermelha acima de 80%. Arraste para mover, botão direito muda o tamanho (mínimo / pequeno / médio) ou **Voltar para a barra**, e o duplo clique também volta.
- `–` minimiza para a bandeja; só uma instância roda por vez.
- As configurações ficam em `%APPDATA%\ClaudeBar\`.

## De onde vêm os números

- **Claude:** `GET api.anthropic.com/api/oauth/usage` com o login do Claude Code (`~\.claude\.credentials.json`). Endpoint não documentado, pode mudar. Consultado a cada 5 min; em caso de falha, mantém o último valor real. Sem a API, recorre a uma estimativa local (marcada com `~`) a partir de `~\.claude\projects`. Se o token expirar, rode `/login` no `claude`.
- **Codex:** lê o campo `rate_limits` dos arquivos de sessão em `~\.codex\sessions`, apenas localmente, sem rede. O limite aparece quando o Codex registra o primeiro uso da janela.
- O mascote deduz o estado lendo as transcrições. **Nenhum hook é instalado** e nenhuma configuração do Claude Code ou do Codex é alterada.

## Segurança e privacidade

- O token do Claude é lido do arquivo local e enviado **somente** para `api.anthropic.com` (HTTPS). Nunca é guardado nem registrado em log. O login do Codex só é verificado (existe ou não), nunca é enviado a lugar nenhum.
- **Clima (opcional, ativado por padrão):** consulta `ipwho.is` (seu IP público) e `api.open-meteo.com` (lat/lon arredondadas para ~11 km). Para evitar a consulta do IP, use "Definir local do clima..."; para desligar, desmarque "Clima real na cena (usa localização aproximada)".
- **Cenário (mesma chave do clima):** de vez em quando consulta `nominatim.openstreetmap.org` (tipo/população do lugar) e `marine-api.open-meteo.com` (há mar por perto) com a mesma lat/lon arredondada (~11 km). Ou defina à mão no menu e nada é consultado.
- Exceto o clima: sem telemetria e sem downloads em tempo de execução. O app só lê `~\.claude` e `~\.codex` e grava em `%APPDATA%\ClaudeBar`.
- Distribuído como código Python, sem `.exe`, então não dispara bloqueios de antivírus.

## Atualizações automáticas

Verifica o repositório 20 s após iniciar e a cada 6 h. Se houver uma versão mais nova, baixa, valida e reinicia no mesmo lugar. Menu: ligar/desligar, "Verificar atualizações agora" e "Reverter última atualização".

Segurança ([`updater.py`](../updater.py)): só aceita `Math-benites/petai` e hosts do GitHub; todo arquivo deve bater com o `MANIFEST.sha256`; só instala `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` e `VERSION`; a sintaxe é verificada antes; qualquer falha deixa tudo como estava; uma pasta com `.git` nunca é atualizada. A autenticidade vem do HTTPS do GitHub e da conta do dono do repositório; se isso não for suficiente para você, desligue as atualizações automáticas.

**Publicar uma versão (mantenedor):** edite `VERSION`, rode `python tools/make_manifest.py`, faça commit e push. Novo idioma? Adicione `locales/<código>.py` (copie `locales/en.py`), liste-o em `i18n.py` e rode `python tools/check_locale.py <código>`.

## Licença

- **Código** (`claudebar.py`, `claudepet.pyw`, `tray.py`, `updater.py`, `i18n.py`, `locales/`): MIT, veja [`LICENSE`](../LICENSE). Cena e animações adaptadas de [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Arte do mascote** (`pet-assets/*.svg`): **não** é MIT. O personagem pertence à Anthropic e não há licença de redistribuição; apenas uso pessoal. Detalhes em [`pet-assets/NOTICE.md`](../pet-assets/NOTICE.md). Se fizer um fork, troque a arte ou peça permissão.
