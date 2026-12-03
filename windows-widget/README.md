# PETAI na tela de bloqueio do Windows 11

O cartão nativo mostra a atividade e os percentuais de uso de Claude Code e Codex. Ele usa os dados do PETAI em execução nesta mesma conta do Windows. O cartão pode ser exibido antes do login e contém apenas estados e percentuais. O Windows continua pedindo o PIN, a senha ou o Windows Hello para desbloquear.

## Instalação local

1. Use um Windows 11 com **Configurações → Personalização → Tela de bloqueio → Widgets**. A instalação local de desenvolvimento requer o **Modo de Desenvolvedor** e o SDK do .NET 8.
2. Da pasta do repositório, execute `pwsh -File windows-widget/Install.ps1`, ou informe a localização do executável `dotnet` usando `-Dotnet`.
3. Abra a versão do PETAI deste repositório. Deixe o PETAI em execução quando bloquear o computador.
4. Em **Configurações → Personalização → Tela de bloqueio → Adicionar widget**, selecione **PETAI** e clique em **Adicionar widget**. Pressione **Win + L** para ver o cartão.

Se o cartão indicar **Abra o PETAI**, verifique se o aplicativo está rodando e espere alguns segundos. A tela precisa estar ligada para exibir o cartão.

Para remover, execute `pwsh -File windows-widget/Install.ps1 -Uninstall`.
