# Instalador do MeshMind (skills/rules + verificação de dependências) para Windows (PowerShell).
#
# Uso direto de um clone:
#   .\install.ps1
#   .\install.ps1 C:\caminho\do\projeto --para claude,agy
#
# Uso remoto (quando houver release publicada em GitHub Releases):
#   irm https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.ps1 | iex
#
# Para atualizar, rode o mesmo comando.
$ErrorActionPreference = "Stop"

$Repo = "mateus-fraga/MeshMind"
$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$LocalInstaller = Join-Path $ScriptDir "scripts\install_skills.py"
$Version = $env:MESHMIND_VERSAO

$TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("meshmind-install-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TmpDir | Out-Null

try {
    if ($Version -eq "local") {
        if (-not (Test-Path $LocalInstaller)) {
            throw "Erro: MESHMIND_VERSAO=local precisa de scripts\install_skills.py ao lado deste arquivo."
        }
        $Root = $ScriptDir
        Write-Host "Usando arquivos locais de $Root (não a versão publicada)"
    } else {
        $AssetUrl = if ($Version) {
            "https://github.com/$Repo/releases/download/$Version/meshmind-skills.zip"
        } else {
            "https://github.com/$Repo/releases/latest/download/meshmind-skills.zip"
        }
        $ZipPath = Join-Path $TmpDir "meshmind.zip"
        $ExtractDir = Join-Path $TmpDir "meshmind"
        Write-Host "Baixando MeshMind ($AssetUrl)..."
        Invoke-WebRequest -Uri $AssetUrl -OutFile $ZipPath -UseBasicParsing
        Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force
        $Root = (Get-ChildItem -Path $ExtractDir -Directory | Select-Object -First 1).FullName
    }

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host "Instalando o uv (https://astral.sh/uv/install.ps1)..."
        irm https://astral.sh/uv/install.ps1 | iex
        $env:PATH = "$env:USERPROFILE\.local\bin;$env:PATH"
    }

    & uv python find ">=3.11" *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Instalando Python 3.13 pelo uv..."
        & uv python install 3.13
    }

    & uv run --no-project --python ">=3.11" (Join-Path $Root "scripts\install_skills.py") @args
}
finally {
    if (Test-Path $TmpDir) {
        Remove-Item -Path $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
