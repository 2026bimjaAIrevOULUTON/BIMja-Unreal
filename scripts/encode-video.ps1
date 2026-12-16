<#
.SYNOPSIS  Turn a rendered image sequence into an H.264 MP4 with FFmpeg.
.EXAMPLE   scripts\encode-video.ps1 -Frames "unreal\BIMjaViz\Saved\BIMjaRenders\Hall\06 Aisle walk" -Fps 30
#>
param([Parameter(Mandatory)][string]$Frames, [int]$Fps = 30, [string]$Out = "", [int]$Crf = 18)
$ErrorActionPreference = "Stop"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw "FFmpeg not found. Run scripts\setup.ps1 first." }
$first = Get-ChildItem $Frames -File | Where-Object Extension -in ".png", ".jpg", ".jpeg" | Sort-Object Name | Select-Object -First 1
if (-not $first) { throw "No PNG or JPG frames in $Frames" }
if ($first.BaseName -notmatch '^(.*?)(\d+)$') { throw "Frame names must end in a frame number, like Shot.0001.png" }
$pattern = Join-Path $Frames ("{0}%0{1}d{2}" -f $Matches[1], $Matches[2].Length, $first.Extension)
if (-not $Out) { $Out = Join-Path (Split-Path $Frames -Parent) ((Split-Path $Frames -Leaf) + ".mp4") }
ffmpeg -y -framerate $Fps -start_number ([int]$Matches[2]) -i $pattern -c:v libx264 -preset slow -crf $Crf -pix_fmt yuv420p -movflags +faststart $Out
Write-Host "Wrote $Out"
