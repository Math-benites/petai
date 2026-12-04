# PETAI na tela de bloqueio do Windows 11

O cartão nativo mostra os mascotes, a atividade e as barras de uso de Claude Code e Codex. As poses acompanham a atividade do PETAI em execução nesta conta do Windows. A reprodução das animações depende do visualizador de widgets e da opção de efeitos de animação do Windows. O cartão pode ser exibido antes do login e contém apenas estados e percentuais. O Windows continua pedindo o PIN, a senha ou o Windows Hello para desbloquear.

## Instalação local

1. Use um Windows 11 com **Configurações → Personalização → Tela de bloqueio → Widgets**. A instalação local de desenvolvimento requer o **Modo de Desenvolvedor**, o SDK do .NET 8 e Python 3.11 ou superior com Pillow (`python -m pip install Pillow`) para gerar os sprites a partir de `pet-assets`.
2. Da pasta do repositório, execute `pwsh -File windows-widget/Install.ps1`. Use `-Dotnet` e `-Python` para informar caminhos específicos aos executáveis.
3. Abra a versão do PETAI deste repositório. Deixe o PETAI em execução quando bloquear o computador.
4. Em **Configurações → Personalização → Tela de bloqueio → Adicionar widget**, adicione **PETAI - CLAUDE** e **PETAI - CODEX**. Cada cartão tem espaço para um mascote maior. Pressione **Win + L** para ver os widgets.

Se o cartão indicar **Abra o PETAI**, verifique se o aplicativo está rodando e espere alguns segundos. A tela precisa estar ligada para exibir o cartão.

Para remover, execute `pwsh -File windows-widget/Install.ps1 -Uninstall`.
