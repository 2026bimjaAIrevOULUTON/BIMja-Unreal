<#
.SYNOPSIS
  Full-stack setup check and install for BIMja Unreal on Windows.

.DESCRIPTION
  Checks, and with your consent installs, what the arch viz flow needs:
    1. Unreal Engine 5.9 recommended, 5.8 fine (5.4 to 5.7 work through the bridge) - manual: Epic Games Launcher
    2. Engine plugins: Datasmith Importer, Python, Editor Scripting, Movie Render Queue,
       Sun Position, Remote Control, Model Context Protocol (5.8+)        - checked in the engine folder
    3. GPU and driver (ray tracing capable for Lumen hardware RT and Path Tracer)
    4. FFmpeg for turning image sequences into MP4                         - winget, asks first
    5. Python 3.10+ and the bridge's virtual environment (only for 5.4 to 5.7) - asks first
    6. The BIMjaViz project pointed at your engine version
    7. MCP client config (.mcp.json) for Claude Code, Copilot or another MCP client
    8. Navisworks Datasmith exporter                                       - manual: Epic's download page
  Nothing is installed without a yes unless you pass -Yes. Run with -CheckOnly to change nothing.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -CheckOnly
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#>
[CmdletBinding()]
param(
  [switch]$CheckOnly,
  [switch]$Yes,
  [string]$EngineVersion = ""
)

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Project = Join-Path $Repo "unreal\BIMjaViz\BIMjaViz.uproject"
$Report = [ordered]@{}
$Manual = New-Object System.Collections.Generic.List[string]

function Say($msg, $kind = "info") {
  $c = @{ info = "Gray"; ok = "Green"; warn = "Yellow"; bad = "Red"; head = "Cyan" }[$kind]
  Write-Host $msg -ForegroundColor $c
}
function Ask($question) {
  if ($CheckOnly) { return $false }
  if ($Yes) { return $true }
  $a = Read-Host "$question [y/N]"
  return $a -match '^(y|yes)$'
}
function VersionOf($s) { try { return [version]($s -replace '[^0-9\.]', '') } catch { return $null } }

# ---------------------------------------------------------------- 1. Unreal Engine
Say "`n1. Unreal Engine" head
$engines = @()
$dat = Join-Path $env:ProgramData "Epic\UnrealEngineLauncher\LauncherInstalled.dat"
if (Test-Path $dat) {
  $j = Get-Content $dat -Raw | ConvertFrom-Json
  foreach ($i in $j.InstallationList) {
    if ($i.AppName -match '^UE_(\d+\.\d+)') {
      $engines += [pscustomobject]@{ Version = $Matches[1]; Path = $i.InstallLocation }
    }
  }
}
if (-not $engines) {
  foreach ($root in @("C:\Program Files\Epic Games", "D:\Epic Games", "D:\Program Files\Epic Games")) {
    if (Test-Path $root) {
      Get-ChildItem $root -Directory -Filter "UE_*" | ForEach-Object {
        $engines += [pscustomobject]@{ Version = ($_.Name -replace '^UE_', ''); Path = $_.FullName }
      }
    }
  }
}
# Keep only engines with a built editor (Twinmotion's bundled engine has none)
$skipped = $engines | Where-Object { -not (Test-Path (Join-Path $_.Path "Engine\Binaries\Win64\UnrealEditor.exe")) }
foreach ($s in $skipped) { Say ("   Skipping {0} at {1}: no editor (for example Twinmotion's bundled engine)" -f $s.Version, $s.Path) warn }
$engines = @($engines | Where-Object { Test-Path (Join-Path $_.Path "Engine\Binaries\Win64\UnrealEditor.exe") })
$engines = $engines | Sort-Object { VersionOf $_.Version } -Descending
if ($EngineVersion) { $engine = $engines | Where-Object { $_.Version -eq $EngineVersion } | Select-Object -First 1 }
else { $engine = $engines | Select-Object -First 1 }

if (-not $engine) {
  Say "   No Unreal Engine found." bad
  $Manual.Add("Install Unreal Engine 5.9 from the Epic Games Launcher (Develop > Unreal Engine > Install) and accept its licence yourself. Twinmotion's bundled engine ('Editor not built') cannot be opened as an editor. In Options, keep 'Editor symbols for debugging' off and make sure no platform you need is unticked. Then run this script again.")
  $Report.engine = "missing"
} else {
  $v = VersionOf $engine.Version
  Say ("   Found Unreal Engine {0} at {1}" -f $engine.Version, $engine.Path) ok
  if ($engines.Count -gt 1) { Say ("   Other versions: " + (($engines | Select-Object -Skip 1 | ForEach-Object Version) -join ", ")) }
  $Report.engine = $engine.Version
  $mode = if ($v -ge [version]"5.8") { "official" } elseif ($v -ge [version]"5.4") { "bridge" } else { "unsupported" }
  $Report.mcp_mode = $mode
  if ($mode -eq "unsupported") { Say "   This version is older than 5.4. Use 5.9." bad }
  elseif ($mode -eq "bridge") { Say "   Unreal MCP is built in from 5.8. On this version the repo's bridge (Remote Control + Python) is used instead." warn }
}

# ---------------------------------------------------------------- 2. Engine plugins
if ($engine) {
  Say "`n2. Engine plugins" head
  $need = [ordered]@{
    "DatasmithImporter"     = "Datasmith Importer"
    "PythonScriptPlugin"    = "Python Editor Script Plugin"
    "EditorScriptingUtilities" = "Editor Scripting Utilities"
    "MovieRenderPipeline"   = "Movie Render Queue"
    "SunPosition"           = "Sun Position Calculator"
    "RemoteControl"         = "Remote Control API"
  }
  if ($Report.mcp_mode -eq "official") { $need["ModelContextProtocol"] = "Unreal MCP (Model Context Protocol)" }
  $plugins = Get-ChildItem (Join-Path $engine.Path "Engine\Plugins") -Recurse -Filter *.uplugin -ErrorAction SilentlyContinue |
    ForEach-Object { $_.BaseName }
  $missing = @()
  foreach ($k in $need.Keys) {
    if ($plugins -contains $k) { Say "   ok   $($need[$k])" ok } else { Say "   miss $($need[$k])" bad; $missing += $need[$k] }
  }
  $Report.plugins_missing = $missing
  if ($missing) {
    $Manual.Add("These engine plugins were not found in the engine folder: $($missing -join ', '). In the Epic Games Launcher open the engine's Options and make sure nothing is unticked, then verify the install.")
  }
}

# ---------------------------------------------------------------- 3. GPU
Say "`n3. GPU" head
$gpu = Get-CimInstance Win32_VideoController | Select-Object -First 1 Name, DriverVersion, AdapterRAM
if ($gpu) {
  Say ("   {0} (driver {1})" -f $gpu.Name, $gpu.DriverVersion)
  $Report.gpu = $gpu.Name
  if ($gpu.Name -notmatch 'RTX|Radeon RX (6|7|9)\d{3}|Arc') {
    Say "   This GPU may not support hardware ray tracing. Lumen will fall back to software tracing and the Path Tracer may not run." warn
  }
  if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    $mem = (& nvidia-smi --query-gpu=memory.total --format=csv,noheader) -join " "
    Say "   Video memory: $mem"
  }
}

# ---------------------------------------------------------------- 4. FFmpeg
Say "`n4. FFmpeg (turns rendered frames into MP4)" head
if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Say "   ok" ok; $Report.ffmpeg = "ok" }
else {
  Say "   not found" warn
  if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask "   Install FFmpeg with winget (Gyan.FFmpeg)?")) {
    winget install --id Gyan.FFmpeg -e --accept-source-agreements
    $Report.ffmpeg = "installed (open a new terminal to use it)"
  } else {
    $Report.ffmpeg = "missing"
    $Manual.Add("Optional: install FFmpeg (winget install Gyan.FFmpeg) to turn image sequences into MP4 with scripts\encode-video.ps1.")
  }
}

# ---------------------------------------------------------------- 5. Python + bridge (older engines only)
if ($Report.mcp_mode -eq "bridge") {
  Say "`n5. Python and the bridge" head
  $py = Get-Command py -ErrorAction SilentlyContinue
  if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
  if (-not $py) {
    Say "   Python not found" bad
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask "   Install Python 3.12 with winget?")) {
      winget install --id Python.Python.3.12 -e --accept-source-agreements
      $Manual.Add("Open a new terminal and run this script again so the bridge can be set up with the new Python.")
    } else { $Manual.Add("Install Python 3.10 or later for the bridge.") }
  } else {
    $venv = Join-Path $Repo "bridge\.venv"
    if (Test-Path (Join-Path $venv "Scripts\python.exe")) { Say "   bridge environment ok" ok }
    elseif (Ask "   Create bridge\.venv and install the bridge's one package (mcp)?") {
      & $py.Source -m venv $venv
      & (Join-Path $venv "Scripts\python.exe") -m pip install -r (Join-Path $Repo "bridge\requirements.txt")
      Say "   bridge environment ready" ok
    }
    $Manual.Add("In the editor's Output Log Cmd bar, run WebControl.EnableServerOnStartup once so the Remote Control server that the bridge uses starts with the project.")
  }
} else { Say "`n5. Python bridge: not needed on this engine version" head }

# ---------------------------------------------------------------- 6. Project
Say "`n6. BIMjaViz project" head
if ($engine -and (Test-Path $Project)) {
  $p = Get-Content $Project -Raw | ConvertFrom-Json
  $changes = @()
  if ($p.EngineAssociation -ne $engine.Version) { $changes += "engine $($p.EngineAssociation) -> $($engine.Version)" }
  $hasMcp = $p.Plugins | Where-Object { $_.Name -eq "ModelContextProtocol" }
  if ($Report.mcp_mode -ne "official" -and $hasMcp) { $changes += "remove the Model Context Protocol plugin (not in this engine)" }
  if ($changes) {
    Say ("   Needed: " + ($changes -join "; ")) warn
    if (Ask "   Update BIMjaViz.uproject?") {
      $p.EngineAssociation = $engine.Version
      if ($Report.mcp_mode -ne "official") { $p.Plugins = @($p.Plugins | Where-Object { $_.Name -ne "ModelContextProtocol" }) }
      $p | ConvertTo-Json -Depth 10 | Set-Content $Project -Encoding UTF8
      Say "   updated (this is a local change; leave it out of commits unless the team agrees on the version)" ok
    }
  } else { Say "   ok" ok }
}

# ---------------------------------------------------------------- 7. MCP client config
Say "`n7. MCP client config" head
$mcpFile = Join-Path $Repo ".mcp.json"
if ($Report.mcp_mode -eq "bridge") {
  $bridgePy = (Join-Path $Repo "bridge\.venv\Scripts\python.exe") -replace '\\', '/'
  $bridgeScript = (Join-Path $Repo "bridge\bimja_unreal_bridge.py") -replace '\\', '/'
  $cfg = @{ mcpServers = @{ "bimja-unreal" = @{ command = $bridgePy; args = @($bridgeScript) } } }
  if (Ask "   Write .mcp.json for the bridge?") {
    $cfg | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $Repo ".mcp.local.json") -Encoding UTF8
    Say "   wrote .mcp.local.json (untracked). Point your MCP client at it, or copy it over .mcp.json locally." ok
  }
} else {
  Say "   .mcp.json in the repo already points at Unreal MCP on http://127.0.0.1:8000/mcp" ok
  Say "   GitHub Copilot in VS Code: copy the same server into .vscode/mcp.json (see docs/MCP.md)."
}

# ---------------------------------------------------------------- 8. Navisworks exporter
Say "`n8. Navisworks Datasmith exporter" head
$nw = Get-ChildItem "C:\Program Files\Autodesk" -Directory -Filter "Navisworks*" -ErrorAction SilentlyContinue
if ($nw) { Say ("   Navisworks found: " + (($nw | ForEach-Object Name) -join ", ")) }
$dsx = Get-ChildItem "C:\ProgramData\Autodesk\ApplicationPlugins", "C:\Program Files\Autodesk" -Recurse -Filter "*Datasmith*" -Depth 3 -ErrorAction SilentlyContinue | Select-Object -First 1
if ($dsx) { Say "   Datasmith exporter files found: $($dsx.FullName)" ok }
else { Say "   Datasmith exporter not found" warn }
$Manual.Add("Use the Datasmith Exporter for Navisworks whose version matches your Unreal version ($($Report.engine)). Download it from Epic's Datasmith exporter page and install it yourself; it needs Navisworks closed.")

# ---------------------------------------------------------------- summary
Say "`nSummary" head
$Report.GetEnumerator() | ForEach-Object { Say ("   {0}: {1}" -f $_.Key, ($_.Value -join ", ")) }
if ($Manual.Count) {
  Say "`nSteps for you" head
  $n = 1; foreach ($m in $Manual) { Say "   $n. $m"; $n++ }
}
Say "`nNext: open unreal\BIMjaViz\BIMjaViz.uproject, then give your agent the .udatasmith path (see AGENTS.md)." head
$out = Join-Path $Repo "unreal\BIMjaViz\Saved"; New-Item -ItemType Directory -Force $out | Out-Null
$Report | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $out "bimja-setup.json") -Encoding UTF8
