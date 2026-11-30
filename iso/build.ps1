#Requires -Version 5.1
<#
.SYNOPSIS
  Construit l'ISO appliance Rackloom sous Windows avec Docker Desktop.

.DESCRIPTION
  Prerequis : Docker Desktop (conteneurs Linux), acces a releases.ubuntu.com
  et archive.ubuntu.com. Construit l'image iso/Dockerfile.builder puis y lance
  iso/build.sh, qui construit les images Rackloom avec le demon Docker Desktop.
  Resultat dans dist\ : rackloom-<version>-amd64.iso, .sha256, .manifest.txt.

.PARAMETER TestUnattended
  ISO de banc de test (aucune question, reponses de test embarquees).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File iso\build.ps1
  powershell -ExecutionPolicy Bypass -File iso\build.ps1 -TestUnattended
#>
param([switch]$TestUnattended)
$ErrorActionPreference = 'Stop'

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw "Docker Desktop est requis." }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$sha = (& git -C $root rev-parse --short=12 HEAD 2>$null)
if (-not $sha) { $sha = 'unknown' }

Write-Host "== image de construction rackloom/iso-builder"
& docker build -q -f (Join-Path $root 'iso\Dockerfile.builder') -t rackloom/iso-builder:local (Join-Path $root 'iso')
if ($LASTEXITCODE -ne 0) { throw "construction de l'image rackloom/iso-builder en echec" }

$buildArgs = @()
if ($TestUnattended) { $buildArgs += '--test-unattended' }
Write-Host "== construction de l'ISO (plusieurs minutes)"
& docker run --rm -v //var/run/docker.sock:/var/run/docker.sock -v "${root}:/src" `
  -e RACKLOOM_ISO_GIT_SHA=$sha rackloom/iso-builder:local --out /src/dist @buildArgs
if ($LASTEXITCODE -ne 0) { throw "construction de l'ISO en echec (code $LASTEXITCODE)" }
Get-ChildItem (Join-Path $root 'dist') -Filter 'rackloom-*.iso*' | Format-Table Name, Length
