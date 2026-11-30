#Requires -Version 5.1
<#
.SYNOPSIS
  Cree une paire Ed25519 de release (ADR-0012) sous Windows. Equivalent de
  new-release-key.sh : a lancer sur le poste de l'editeur, jamais en CI.

.DESCRIPTION
  Produit deploy\release-keys\<Nom>.pem (cle publique, a committer) et
  <Nom>.private.pem dans le dossier courant, a mettre aussitot dans le secret
  RACKLOOM_RELEASE_SIGNING_KEY de l'environnement GitHub "release", puis a
  effacer ou ranger hors ligne. Utilise openssl du PATH ou celui de Git for Windows.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\release\new-release-key.ps1 -Nom rackloom-release-2026
#>
param([Parameter(Mandatory = $true)][string]$Nom)
$ErrorActionPreference = 'Stop'

if ($Nom -notmatch '^[a-z0-9][a-z0-9-]{2,40}$') { throw "nom attendu : [a-z0-9-]" }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$priv = Join-Path (Get-Location).Path "$Nom.private.pem"
$pub = Join-Path $root "deploy\release-keys\$Nom.pem"
if ((Test-Path $priv) -or (Test-Path $pub)) { throw "$Nom existe deja" }

$openssl = (Get-Command openssl -ErrorAction SilentlyContinue).Source
if (-not $openssl) {
  foreach ($c in @("$env:ProgramFiles\Git\usr\bin\openssl.exe", "${env:ProgramFiles(x86)}\Git\usr\bin\openssl.exe")) {
    if (Test-Path $c) { $openssl = $c; break }
  }
}
if (-not $openssl) { throw "openssl introuvable : installer Git for Windows ou ajouter openssl au PATH" }

& $openssl genpkey -algorithm ed25519 -out $priv
if ($LASTEXITCODE -ne 0) { throw "generation de la cle en echec (OpenSSL 1.1.1 ou plus requis)" }
# Cle privee lisible par le seul utilisateur courant.
& icacls $priv /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
& $openssl pkey -in $priv -pubout -out $pub
if ($LASTEXITCODE -ne 0) { throw "extraction de la cle publique en echec" }

Write-Host "cle publique : $pub (a committer)"
Write-Host "cle privee   : $priv (secret GitHub, puis hors ligne)"
