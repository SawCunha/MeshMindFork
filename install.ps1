# Instalador do MeshMind para Windows (PowerShell 5.1 ou mais novo).
# Este arquivo fica sem BOM e sem acentos: "irm | iex" e o PowerShell 5.1 leem de jeitos diferentes.
#
# Na pasta do seu projeto:
#   irm https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.ps1 | iex
#
# Com opcoes, baixe antes:
#   irm https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.ps1 -OutFile install.ps1
#   powershell -ExecutionPolicy Bypass -File install.ps1 --para claude,agy
#
# Para atualizar, rode o mesmo comando. $env:MESHMIND_VERSAO escolhe uma versao (ex.: v0.3.0)
# ou "local", para usar os arquivos ao lado deste script.
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Repo = "mateus-fraga/MeshMind"
$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$Version = $env:MESHMIND_VERSAO
$TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("meshmind-install-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TmpDir | Out-Null

try {
    if ($Version -eq "local") {
        if (-not (Test-Path (Join-Path $ScriptDir "scripts\install_skills.py"))) {
            throw "MESHMIND_VERSAO=local precisa de scripts\install_skills.py ao lado deste arquivo."
        }
        $Root = $ScriptDir
        Write-Host "Usando os arquivos locais de $Root (nao a versao publicada)"
    } else {
        if ($Version -and $Version -notmatch '^v\d+\.\d+\.\d+$') {
            throw "MESHMIND_VERSAO precisa ser uma versao publicada (ex.: v0.3.0) ou 'local'."
        }
        $Base = if ($Version) { "https://github.com/$Repo/releases/download/$Version" } else { "https://github.com/$Repo/releases/latest/download" }
        $ZipPath = Join-Path $TmpDir "meshmind-skills.zip"
        $SumsPath = Join-Path $TmpDir "SHA256SUMS"
        Write-Host "Baixando MeshMind ($Base)..."
        Invoke-WebRequest -Uri "$Base/meshmind-skills.zip" -OutFile $ZipPath -UseBasicParsing
        Invoke-WebRequest -Uri "$Base/SHA256SUMS" -OutFile $SumsPath -UseBasicParsing
        $Line = Get-Content $SumsPath | Where-Object { $_ -match '\smeshmind-skills\.zip$' } | Select-Object -First 1
        $Got = (Get-FileHash -Algorithm SHA256 -Path $ZipPath).Hash
        if (-not $Line -or ($Line -split '\s+')[0] -ne $Got) {
            throw "O pacote baixado nao confere com o SHA256SUMS da release. Nada foi instalado."
        }
        $ExtractDir = Join-Path $TmpDir "meshmind"
        Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force
        $Root = (Get-ChildItem -Path $ExtractDir -Directory | Select-Object -First 1).FullName
    }

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host "Instalando o uv (https://astral.sh/uv/install.ps1)..."
        Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
        $env:PATH = "$env:USERPROFILE\.local\bin;$env:PATH"
    }

    # O uv escreve avisos na saida de erro, e com "Stop" o PowerShell 5.1 pararia neles.
    $ErrorActionPreference = "Continue"
    & uv python find ">=3.11" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Instalando Python 3.13 pelo uv..."
        & uv python install 3.13
    }
    & uv run --no-project --python ">=3.11" (Join-Path $Root "scripts\install_skills.py") @args
    $Code = $LASTEXITCODE
}
finally {
    Remove-Item -Path $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
}
# Sem "exit" quando deu certo: com "irm | iex" ele fecharia a janela do usuario.
if ($Code -ne 0) { throw "A instalacao terminou com erro ($Code)." }
