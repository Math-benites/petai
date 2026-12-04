param([string]$Dotnet = '', [string]$Python = 'python', [switch]$Uninstall, [switch]$NoWait)
$ErrorActionPreference = 'Stop'

$settings = Join-Path $env:APPDATA 'ClaudeBar'
$enabled = Join-Path $settings 'windows-widget.enabled'
if ($Uninstall) {
    Get-AppxPackage -Name 'PETAI.WindowsWidget' | Remove-AppxPackage
    foreach ($name in 'windows-widget.enabled', 'windows-widget.json') {
        $file = Join-Path $settings $name
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
    }
    $dir = Join-Path $env:LOCALAPPDATA 'Programs\PETAIWidget'
    if (Test-Path -LiteralPath $dir) { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue }
    return
}

if ([Environment]::OSVersion.Version.Build -lt 22000) { throw 'Windows 11 is required.' }
$runtime = switch ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()) {
    'X64' { 'win-x64' }
    'Arm64' { 'win-arm64' }
    default { throw 'PETAI Widget supports Windows x64 and Arm64.' }
}

# ---- pre-requisitos: baixa/instala o que faltar (tudo por usuario, sem administrador) ----
function Find-Dotnet {
    $cands = @()
    if ($Dotnet) { $cands += $Dotnet }
    $cmd = Get-Command dotnet -ErrorAction SilentlyContinue
    if ($cmd) { $cands += $cmd.Source }
    $cands += (Join-Path $env:LOCALAPPDATA 'Microsoft\dotnet\dotnet.exe')
    foreach ($c in $cands) {
        if (-not $c -or -not (Test-Path -LiteralPath $c -ErrorAction SilentlyContinue)) { continue }
        $sdks = & $c --list-sdks 2>$null
        if ($sdks | Where-Object { $_ -match '^(8|9|1\d)\.' }) { return $c }
    }
    return $null
}

function Ensure-Dotnet {
    $found = Find-Dotnet
    if ($found) { return $found }
    Write-Host 'Baixando o SDK do .NET 8 (script oficial da Microsoft, so para o seu usuario)...'
    $dir = Join-Path $env:LOCALAPPDATA 'Microsoft\dotnet'
    $script = Join-Path $env:TEMP ('dotnet-install-' + [guid]::NewGuid().ToString('N') + '.ps1')
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri 'https://dot.net/v1/dotnet-install.ps1' -OutFile $script
        & $script -Channel 8.0 -InstallDir $dir -NoPath
        if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw 'dotnet-install failed' }
    }
    finally { Remove-Item -LiteralPath $script -Force -ErrorAction SilentlyContinue }
    $exe = Join-Path $dir 'dotnet.exe'
    if (-not (Test-Path -LiteralPath $exe)) { throw 'Nao consegui instalar o SDK do .NET 8.' }
    return $exe
}

function Ensure-Pillow {
    & $Python -c 'import PIL' 2>$null
    if ($LASTEXITCODE -eq 0) { return }
    Write-Host 'Instalando o Pillow (gera os sprites do widget)...'
    & $Python -m pip install --user --disable-pip-version-check Pillow
    if ($LASTEXITCODE -ne 0) { throw 'Nao consegui instalar o Pillow. Verifique se o Python 3 esta instalado.' }
}

function Test-DevMode {
    try {
        $v = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' -ErrorAction Stop).AllowDevelopmentWithoutDevLicense
        return ($v -eq 1)
    } catch { return $false }
}

function Ensure-DevMode {
    if (Test-DevMode) { return }
    # o Windows so permite ligar isso pela tela de Configuracoes (exige a sua confirmacao)
    Write-Host 'Ative "Modo de Desenvolvedor" na tela que abriu (Configuracoes > Para desenvolvedores).'
    Start-Process 'ms-settings:developers'
    if ($NoWait) { throw 'Modo de Desenvolvedor desligado. Ative e rode o Install.ps1 de novo.' }
    $until = (Get-Date).AddMinutes(4)
    while ((Get-Date) -lt $until) {
        Start-Sleep -Seconds 3
        if (Test-DevMode) { Write-Host 'Modo de Desenvolvedor ativado.'; return }
    }
    throw 'Modo de Desenvolvedor continua desligado. Ative em Configuracoes e rode o Install.ps1 de novo.'
}

$Dotnet = Ensure-Dotnet
Ensure-Pillow
Ensure-DevMode

# Loose MSIX registration needs a stable local path and Windows Developer Mode.
$install = Join-Path $env:LOCALAPPDATA 'Programs\PETAIWidget'
$stage = Join-Path $env:TEMP ('petai-widget-' + [guid]::NewGuid().ToString('N'))
try {
    & $Dotnet publish (Join-Path $PSScriptRoot 'PetaiWidget.csproj') -c Release -r $runtime --self-contained true -o $stage
    if ($LASTEXITCODE -ne 0) { throw 'PETAI Widget build failed.' }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Assets') -Destination $stage -Recurse -Force
    & $Python (Join-Path $PSScriptRoot 'build_art.py') (Join-Path $stage 'Assets')
    if ($LASTEXITCODE -ne 0) { throw 'PETAI widget art build failed. Use a Python environment with Pillow installed.' }

    Get-Process -Name 'PetaiWidget' -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq (Join-Path $install 'PetaiWidget.exe') } |
        Stop-Process
    New-Item -ItemType Directory -Path $install, $settings -Force | Out-Null
    Copy-Item -Path (Join-Path $stage '*') -Destination $install -Recurse -Force
    $manifest = Join-Path $install 'AppxManifest.xml'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'AppxManifest.xml') -Destination $manifest -Force
    Add-AppxPackage -Register $manifest
    New-Item -ItemType File -Path $enabled -Force | Out-Null
    Write-Host 'PETAI Widget registered. Open Settings > Personalization > Lock screen > Add widget.'
}
finally {
    if (Test-Path -LiteralPath $stage) {
        $resolved = (Resolve-Path -LiteralPath $stage).Path
        $tempRoot = (Resolve-Path -LiteralPath $env:TEMP).Path.TrimEnd('\') + '\'
        if ($resolved.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase)) {
            Remove-Item -LiteralPath $resolved -Recurse -Force
        }
    }
}
