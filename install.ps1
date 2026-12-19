# Install K2 Pro camera bridge for Fluidd / OrcaSlicer.
# Requires root SSH to the printer.
#
#   .\install.ps1
#   .\install.ps1 -Printer 192.168.1.9

param(
    [string]$Printer = "192.168.1.9",
    [string]$User = "root"
)

$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Files = Join-Path $Here "files"
$Remote = "${User}@${Printer}"
$Go2rtcUrl = "https://github.com/AlexxIT/go2rtc/releases/download/v1.9.14/go2rtc_linux_arm"
$Tmp = Join-Path $env:TEMP "k2-pro-camera-install"

function Invoke-Printer([string]$Command) {
    ssh -o BatchMode=yes -o ConnectTimeout=10 $Remote $Command
    if ($LASTEXITCODE -ne 0) { throw "SSH command failed: $Command" }
}

function Copy-ToPrinter([string]$Local, [string]$RemotePath) {
    scp -o BatchMode=yes -o ConnectTimeout=10 $Local "${Remote}:$RemotePath"
    if ($LASTEXITCODE -ne 0) { throw "SCP failed: $Local -> $RemotePath" }
}

function Convert-ToLf([string]$Path) {
    $text = [IO.File]::ReadAllText($Path) -replace "`r`n", "`n"
    [IO.File]::WriteAllText($Path, $text)
}

Write-Host "Printer: $Printer"
Invoke-Printer "uname -n"

$printState = (Invoke-WebRequest -Uri "http://${Printer}:7125/printer/objects/query?print_stats" -UseBasicParsing -TimeoutSec 10).Content
if ($printState -match '"state":\s*"(printing|paused)"') {
    throw "Printer is busy ($($Matches[1])). Run the installer when the printer is idle."
}

New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
$Bin = Join-Path $Tmp "go2rtc"
Write-Host "Downloading go2rtc linux/arm"
Invoke-WebRequest -Uri $Go2rtcUrl -OutFile $Bin

$Yaml = Join-Path $Tmp "go2rtc.yaml"
$yamlText = ([IO.File]::ReadAllText((Join-Path $Files "go2rtc.yaml")) -replace "PRINTER_IP", $Printer) -replace "`r`n", "`n"
[IO.File]::WriteAllText($Yaml, $yamlText)

foreach ($name in @("mjpeg_bridge.py", "webcam.py", "nginx.conf", "camera.html", "go2rtc.init", "reapply.sh")) {
    $src = Join-Path $Files $name
    $dst = Join-Path $Tmp $name
    Copy-Item $src $dst -Force
    Convert-ToLf $dst
}

Invoke-Printer "mkdir -p /mnt/UDISK/go2rtc /tmp/k2cam"
Copy-ToPrinter $Bin "/mnt/UDISK/go2rtc/go2rtc"
Copy-ToPrinter $Yaml "/tmp/k2cam/go2rtc.yaml"
foreach ($name in @("mjpeg_bridge.py", "webcam.py", "nginx.conf", "camera.html", "go2rtc.init", "reapply.sh")) {
    Copy-ToPrinter (Join-Path $Tmp $name) "/tmp/k2cam/$name"
}

$deploy = @'
#!/bin/sh
set -e
mkdir -p /mnt/UDISK/go2rtc/backup
[ -f /mnt/UDISK/go2rtc/backup/webcam.py.orig ] || cp /usr/share/moonraker/components/webcam.py /mnt/UDISK/go2rtc/backup/webcam.py.orig
[ -f /mnt/UDISK/go2rtc/backup/nginx.conf.orig ] || cp /etc/nginx/nginx.conf /mnt/UDISK/go2rtc/backup/nginx.conf.orig
cp /tmp/k2cam/webcam.py /usr/share/moonraker/components/webcam.py
cp /tmp/k2cam/webcam.py /mnt/UDISK/go2rtc/webcam.py
rm -f /usr/share/moonraker/components/webcam.pyc
cp /tmp/k2cam/nginx.conf /etc/nginx/nginx.conf
cp /tmp/k2cam/nginx.conf /mnt/UDISK/go2rtc/nginx.conf
cp /tmp/k2cam/go2rtc.yaml /mnt/UDISK/go2rtc/go2rtc.yaml
cp /tmp/k2cam/mjpeg_bridge.py /mnt/UDISK/go2rtc/mjpeg_bridge.py
cp /tmp/k2cam/go2rtc.init /etc/init.d/go2rtc
cp /tmp/k2cam/go2rtc.init /mnt/UDISK/go2rtc/go2rtc.init
cp /tmp/k2cam/reapply.sh /mnt/UDISK/go2rtc/reapply.sh
cp /tmp/k2cam/camera.html /mnt/UDISK/go2rtc/camera.html
cp /tmp/k2cam/camera.html /usr/share/fluidd/camera.html
chmod +x /mnt/UDISK/go2rtc/go2rtc /mnt/UDISK/go2rtc/mjpeg_bridge.py /mnt/UDISK/go2rtc/reapply.sh /etc/init.d/go2rtc
python3 -m py_compile /usr/share/moonraker/components/webcam.py
python3 -m py_compile /mnt/UDISK/go2rtc/mjpeg_bridge.py
nginx -t
/etc/init.d/go2rtc enable
/etc/init.d/go2rtc restart
/etc/init.d/nginx restart
/etc/init.d/moonraker restart
sleep 8
'@
$deployPath = Join-Path $Tmp "deploy.sh"
[IO.File]::WriteAllText($deployPath, ($deploy -replace "`r`n", "`n"))
Copy-ToPrinter $deployPath "/tmp/k2cam/deploy.sh"
Invoke-Printer "sh /tmp/k2cam/deploy.sh"

$base = "http://${Printer}:7125/server/webcams"
$list = Invoke-RestMethod -Uri "$base/list" -TimeoutSec 10
foreach ($cam in $list.result.webcams) {
    if ($cam.source -eq "database") {
        Invoke-RestMethod -Method Delete -Uri "$base/item?name=$([uri]::EscapeDataString($cam.name))" -TimeoutSec 10 | Out-Null
    }
}

$body = @{
    name = "K2 Pro"
    location = "printer"
    service = "webrtc-go2rtc"
    enabled = $true
    icon = "mdiWebcam"
    target_fps = 15
    target_fps_idle = 15
    stream_url = "/go2rtc/?src=k2pro"
    snapshot_url = "/go2rtc/api/frame.jpeg?src=k2pro"
    flip_horizontal = $false
    flip_vertical = $false
    rotation = 0
    aspect_ratio = "16:9"
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri "$base/item" -ContentType "application/json" -Body $body -TimeoutSec 10 | Out-Null

$streams = Invoke-WebRequest -Uri "http://${Printer}:4408/go2rtc/api/streams" -UseBasicParsing -TimeoutSec 10
if ($streams.StatusCode -ne 200 -or $streams.Content -notmatch "k2pro") {
    throw "go2rtc stream check failed"
}

Write-Host ""
Write-Host "Done."
Write-Host "Fluidd:  http://${Printer}:4408/"
Write-Host "Video:   http://${Printer}:4408/go2rtc/stream.html?src=k2pro&mode=webrtc"
Write-Host "OrcaSlicer Device UI: http://${Printer}:4408"
