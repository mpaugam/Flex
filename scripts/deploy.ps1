<#
.SYNOPSIS
  Deploy Flex to a Docker host where it is part of an existing compose file.

.DESCRIPTION
  Flex runs as two services, flex-backend and flex, of the host's docker-compose.yml
  (example: deploy/compose.shared-example.yml), using the :latest images with
  pull_policy: never. A deployment:
    1. builds flex-backend and flex-frontend here, tagged with the app version and :latest;
    2. copies them to the host as /tmp/flex-backend.tar and /tmp/flex-frontend.tar;
    3. runs docker load on the host (the SSH user is in the docker group);
    4. runs `sudo docker compose up -d flex-backend flex` in the compose folder, in an
       interactive ssh session: the sudo password is typed in your terminal, the script
       never sees it, so run it yourself;
    5. checks that /api/health reports the new version, and keeps the last 3 versions.

  The host comes from deploy/deploy.local.json (git ignored, see
  deploy/deploy.local.example.json), so no host name lands in the public repo.

.EXAMPLE
  .\scripts\deploy.ps1                   # build and deploy the current version
  .\scripts\deploy.ps1 -Stage            # build, copy and load only; start later
  .\scripts\deploy.ps1 -List             # versions available on the host
  .\scripts\deploy.ps1 -Rollback 0.2.2   # put a previous version back in service
#>
param(
    [string]$Rollback,
    [switch]$List,
    [switch]$Stage
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Keep = 3
$Images = @('flex-backend', 'flex-frontend')
$Services = 'flex-backend flex'

$configPath = Join-Path $Root 'deploy/deploy.local.json'
if (-not (Test-Path $configPath)) {
    throw "Missing $configPath. Copy deploy/deploy.local.example.json and fill in the host."
}
$cfg = Get-Content $configPath -Raw | ConvertFrom-Json
$Server = $cfg.server
$ComposeDir = if ($cfg.composeDir) { $cfg.composeDir } else { '/opt/docker' }
$Url = $cfg.url.TrimEnd('/')

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Magenta }

# Windows OpenSSH (it uses the Windows ssh-agent), else the first ssh.exe in the PATH.
# Never a bare "ssh": a shell script of that name earlier in the PATH (a Git Bash shim)
# cannot run from PowerShell, does nothing and sets no exit code, so an earlier 0 once
# made a copy that never happened look fine.
function Find-Tool([string]$name) {
    $windows = Join-Path $env:WINDIR "System32\OpenSSH\$name"
    if (Test-Path $windows) { return $windows }
    return (Get-Command $name -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
}
$Ssh = Find-Tool 'ssh.exe'
$Scp = Find-Tool 'scp.exe'

# Fails on a missing exit code too (a command that did not run at all).
function Assert-Exit([string]$what) {
    if ($null -eq $LASTEXITCODE -or $LASTEXITCODE -ne 0) { throw "$what failed ($LASTEXITCODE)" }
}

# Runs a bash script on the host, without sudo. Sent base64-encoded: text piped to ssh
# from PowerShell gets CRLF line ends, and bash reads the CR as part of the command
# (that is how a "data\r" folder appeared once).
function Invoke-Remote([string]$script) {
    $bytes = [Text.Encoding]::UTF8.GetBytes(($script -replace "`r", ''))
    $global:LASTEXITCODE = $null
    & $Ssh -o BatchMode=yes $Server "echo $([Convert]::ToBase64String($bytes)) | base64 -d | bash"
    Assert-Exit 'Remote command'
}

function Start-Services([string]$version) {
    Step "Starting $Services (sudo password asked by the host)"
    $global:LASTEXITCODE = $null
    & $Ssh -t $Server "cd $ComposeDir && sudo docker compose up -d $Services"
    Assert-Exit 'docker compose up'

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

$versionsCmd = "docker images flex-backend --format '{{.Tag}}' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' | sort -V"

if ($List) {
    Step 'Versions on the host'
    Invoke-Remote $versionsCmd
    try { Write-Host "Running: $((Invoke-RestMethod "$Url/api/health" -TimeoutSec 5).version)" } catch {}
    exit 0
}

if ($Rollback) {
    Step "Tagging $Rollback as latest"
    Invoke-Remote "docker tag flex-backend:$Rollback flex-backend:latest && docker tag flex-frontend:$Rollback flex-frontend:latest"
    Start-Services $Rollback
    exit 0
}

$init = Get-Content (Join-Path $Root 'backend/app/__init__.py') -Raw
$version = [regex]::Match($init, '__version__ = "([0-9.]+)"').Groups[1].Value
if (-not $version) { throw 'Version not found in backend/app/__init__.py' }

$dirty = git -C $Root status --porcelain --untracked-files=no
if ($dirty) { Write-Warning "Uncommitted changes will be included in the images:`n$dirty" }

Step "Building flex-backend and flex-frontend $version"
docker build -t "flex-backend:$version" -t flex-backend:latest (Join-Path $Root 'backend')
if ($LASTEXITCODE -ne 0) { throw 'Backend build failed' }
docker build -t "flex-frontend:$version" -t flex-frontend:latest (Join-Path $Root 'frontend')
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }

Step "Copying the images to $Server"
foreach ($image in $Images) {
    $tar = Join-Path $env:TEMP "$image.tar"
    docker save "${image}:$version" "${image}:latest" -o $tar
    if ($LASTEXITCODE -ne 0) { throw "docker save $image failed" }
    $global:LASTEXITCODE = $null
    & $Scp -q $tar "${Server}:/tmp/$image.tar"
    Assert-Exit "scp $image"
    Remove-Item $tar
}

Step 'Loading the images on the host'
Invoke-Remote 'docker load < /tmp/flex-backend.tar && docker load < /tmp/flex-frontend.tar && rm /tmp/flex-*.tar'

# The tags must really be on the host before anything says "staged".
Invoke-Remote "docker image inspect flex-backend:$version flex-frontend:$version > /dev/null"

# Rollback targets: the images carry the label flex.rollback, which the host's weekly image
# clean-up spares, so the script keeps the newest $Keep versions itself. Removing a tag
# never removes an image a container uses (docker refuses), hence the "|| true".
$Keep = 3
Step "Keeping the last $Keep versions on the host"
Invoke-Remote @"
for image in flex-backend flex-frontend; do
  docker images `$image --format '{{.Tag}}' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | head -n -$Keep |
    while read -r tag; do docker rmi "`$image:`$tag" > /dev/null 2>&1 && echo "removed `$image:`$tag" || true; done
done
"@

if ($Stage) {
    Write-Host "Staged $version (tagged latest), not started. Start it: ssh -t $Server 'cd $ComposeDir && sudo docker compose up -d $Services'" -ForegroundColor Green
    exit 0
}

Start-Services $version

Step "Cleanup: keeping the last $Keep versions"
Invoke-Remote @"
for t in `$($versionsCmd | head -n -$Keep); do
  docker rmi flex-backend:`$t flex-frontend:`$t >/dev/null 2>&1 || true
done
docker image prune -f >/dev/null
echo "Versions kept: `$($versionsCmd | tr '\n' ' ')"
"@
