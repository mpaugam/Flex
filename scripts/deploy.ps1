<#
.SYNOPSIS
  Deploy Flex to a Docker host over SSH: build, copy, start, verify. No registry, no sudo.

.DESCRIPTION
  Both images are built locally and tagged with the app version (backend/app/__init__.py),
  copied with scp, loaded with `docker load`, and started with deploy/compose.prod.yml in
  a folder of their own on the server (data in ./data next to it). The SSH user only needs
  to be in the `docker` group and own that folder. The last 3 versions are kept for a
  quick rollback.

  Two modes, set in deploy/deploy.local.json:
  - "standalone" (default): the script owns a folder on the server with
    deploy/compose.prod.yml, a .env and ./data. No sudo at all.
  - "shared": Flex is a pair of services (flex-backend, flex) in an existing compose
    file that you maintain (see deploy/compose.shared-example.yml). Images are tagged
    :latest and `sudo docker compose up` runs in an interactive ssh session (-t): the
    password is typed in the terminal, never seen by the script. Run it yourself.

  The target lives in deploy/deploy.local.json (git ignored, see
  deploy/deploy.local.example.json), so no host name ends up in the public repo.

.EXAMPLE
  .\scripts\deploy.ps1                   # build and deploy the current version
  .\scripts\deploy.ps1 -List             # versions available on the server
  .\scripts\deploy.ps1 -Rollback 0.2.0   # put a previous version back in service
  .\scripts\deploy.ps1 -Stage            # copy and load only, start later
#>
param(
    [string]$Rollback,
    [switch]$List,
    # Build, copy and load (and tag :latest in shared mode) without starting anything.
    [switch]$Stage
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Keep = 3

$configPath = Join-Path $Root 'deploy/deploy.local.json'
if (-not (Test-Path $configPath)) {
    throw "Missing $configPath. Copy deploy/deploy.local.example.json and fill in the server."
}
$cfg = Get-Content $configPath -Raw | ConvertFrom-Json
$Server = $cfg.server
$Shared = $cfg.mode -eq 'shared'
$Dir = if ($Shared) { $cfg.composeDir } else { $cfg.remoteDir }
$Url = $cfg.url.TrimEnd('/')

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Magenta }

# Runs a bash script on the server. Placeholders like __DIR__ are replaced first, so the
# script itself can use $ freely.
function Invoke-Remote([string]$script, [hashtable]$vars = @{}) {
    $vars['__DIR__'] = $Dir
    foreach ($k in $vars.Keys) { $script = $script.Replace($k, [string]$vars[$k]) }
    # Sent base64-encoded: piping text to ssh from PowerShell appends a CRLF that bash
    # would read as part of the last command.
    $bytes = [Text.Encoding]::UTF8.GetBytes(($script -replace "`r", ''))
    $b64 = [Convert]::ToBase64String($bytes)
    ssh -o BatchMode=yes $Server "echo $b64 | base64 -d | bash"
    if ($LASTEXITCODE -ne 0) { throw "Remote command failed ($LASTEXITCODE)" }
}

$listScript = @'
docker images flex-backend --format '{{.Tag}}' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' | sort -V
'@

function Start-Version([string]$version) {
    Step "Starting flex $version"
    if ($Shared) {
        Invoke-Remote 'docker tag flex-backend:__V__ flex-backend:latest && docker tag flex-frontend:__V__ flex-frontend:latest' @{ '__V__' = $version }
        Write-Host '(sudo password asked by the server for docker compose)'
        ssh -t $Server "cd $Dir && sudo docker compose up -d flex-backend flex"
        if ($LASTEXITCODE -ne 0) { throw 'docker compose up failed' }
    } else {
    Invoke-Remote @'
set -e
cd __DIR__
touch .env
if grep -q '^FLEX_VERSION=' .env; then
  sed -i 's/^FLEX_VERSION=.*/FLEX_VERSION=__VERSION__/' .env
else
  echo 'FLEX_VERSION=__VERSION__' >> .env
fi
docker compose -f compose.yml up -d --remove-orphans
'@ @{ '__VERSION__' = $version }
    }

    Step "Checking $Url/api/health"
    for ($i = 0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 2
        try { $h = Invoke-RestMethod "$Url/api/health" -TimeoutSec 5 } catch { $h = $null }
        if ($h -and $h.version -eq $version) {
            Write-Host "OK: $Url runs $version" -ForegroundColor Green
            return
        }
    }
    throw "Version $version does not answer on $Url/api/health after 90 s. Logs: ssh $Server 'docker logs flex-backend --tail 50'"
}

if ($List) {
    Step "Versions on the server"
    Invoke-Remote $listScript
    try { Write-Host "Running: $((Invoke-RestMethod "$Url/api/health" -TimeoutSec 5).version)" } catch {}
    exit 0
}

if ($Rollback) {
    Start-Version $Rollback
    exit 0
}

# --- Normal deployment ---
$init = Get-Content (Join-Path $Root 'backend/app/__init__.py') -Raw
$version = [regex]::Match($init, '__version__ = "([0-9.]+)"').Groups[1].Value
if (-not $version) { throw 'Version not found in backend/app/__init__.py' }

$dirty = git -C $Root status --porcelain --untracked-files=no
if ($dirty) { Write-Warning "Uncommitted changes will be included in the images:`n$dirty" }

Step "Building flex-backend:$version and flex-frontend:$version"
docker build -t "flex-backend:$version" (Join-Path $Root 'backend')
if ($LASTEXITCODE -ne 0) { throw 'Backend build failed' }
docker build -t "flex-frontend:$version" (Join-Path $Root 'frontend')
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }

$tar = Join-Path $env:TEMP "flex-$version.tar"
Step "Copying images and compose file to $Server"
docker save "flex-backend:$version" "flex-frontend:$version" -o $tar
if ($LASTEXITCODE -ne 0) { throw 'docker save failed' }
scp -q $tar "${Server}:/tmp/flex-$version.tar"
if ($LASTEXITCODE -ne 0) { throw 'scp of the images failed' }
Remove-Item $tar
if (-not $Shared) {
    Invoke-Remote 'mkdir -p __DIR__/data'
    scp -q (Join-Path $Root 'deploy/compose.prod.yml') "${Server}:$Dir/compose.yml"
    if ($LASTEXITCODE -ne 0) { throw 'scp of the compose file failed' }
}

Step 'Loading images on the server'
Invoke-Remote @'
set -e
docker load -i /tmp/flex-__VERSION__.tar >/dev/null
rm /tmp/flex-__VERSION__.tar
[ "__SHARED__" = "1" ] && exit 0
cd __DIR__
# First deployment: instance settings (secret key and accounts live in ./data).
if [ ! -f .env ]; then
  cat > .env <<EOF
FLEX_PORT=__PORT__
FLEX_UID=__UID__
ALLOW_REGISTRATION=true
COOKIE_SECURE=false
EOF
  chmod 600 .env
fi
'@ @{ '__VERSION__' = $version; '__PORT__' = $cfg.port; '__UID__' = $cfg.uid; '__SHARED__' = [int]$Shared }

if ($Stage) {
    if ($Shared) {
        Invoke-Remote 'docker tag flex-backend:__V__ flex-backend:latest && docker tag flex-frontend:__V__ flex-frontend:latest' @{ '__V__' = $version }
    }
    Write-Host "Staged $version on the server (not started)." -ForegroundColor Green
    exit 0
}

Start-Version $version

Step "Cleanup: keeping the last $Keep versions"
Invoke-Remote @'
for t in $(docker images flex-backend --format '{{.Tag}}' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | head -n -__KEEP__); do
  docker rmi "flex-backend:$t" "flex-frontend:$t" >/dev/null 2>&1 || true
done
docker image prune -f >/dev/null
echo "Versions kept: $(docker images flex-backend --format '{{.Tag}}' | sort -V | tr '\n' ' ')"
'@ @{ '__KEEP__' = $Keep }
