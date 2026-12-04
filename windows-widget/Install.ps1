param([string]$Dotnet = 'dotnet', [string]$Python = 'python', [switch]$Uninstall)
$ErrorActionPreference = 'Stop'

$settings = Join-Path $env:APPDATA 'ClaudeBar'
$enabled = Join-Path $settings 'windows-widget.enabled'
if ($Uninstall) {
    Get-AppxPackage -Name 'PETAI.WindowsWidget' | Remove-AppxPackage
    foreach ($name in 'windows-widget.enabled', 'windows-widget.json') {
        $file = Join-Path $settings $name
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
    }
    return
}

if ([Environment]::OSVersion.Version.Build -lt 22000) { throw 'Windows 11 is required.' }
$runtime = switch ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()) {
    'X64' { 'win-x64' }
    'Arm64' { 'win-arm64' }
    default { throw 'PETAI Widget supports Windows x64 and Arm64.' }
}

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
