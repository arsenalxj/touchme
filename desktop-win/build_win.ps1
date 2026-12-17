[CmdletBinding()]
param(
    [string]$Configuration = "Release",
    [string]$Runtime = "win-x64",
    [switch]$SkipZip
)

$ErrorActionPreference = "Stop"

$WinDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $WinDir
$CsprojPath = Join-Path $WinDir "TouchMe.csproj"
$DistDir = Join-Path $WinDir "dist"
$StageRoot = Join-Path $DistDir "TouchMe"
$ResourcesDst = Join-Path $StageRoot "Resources"
$PartsDst = Join-Path $ResourcesDst "parts"
$ZipPath = Join-Path $DistDir "TouchMe-$Runtime.zip"

$RequiredParts = @(
    "body_arms_crossed.png",
    "body_sitting.png",
    "leg_sitting_fg.png",
    "head_base.png",
    "eye_L_sclera.png",
    "eye_R_sclera.png",
    "eye_L_iris.png",
    "eye_R_iris.png",
    "eye_L_gloss.png",
    "eye_R_gloss.png",
    "eye_L_lash.png",
    "eye_R_lash.png",
    "glasses.png",
    "eyes_closed_patch.png",
    "mouth_open_patch.png",
    "purple_sofa_body.png",
    "purple_sofa_head.png",
    "purple_sofa_mouth.png",
    "purple_sofa_feet_fg.png",
    "purple_kneel.png",
    "purple_kneel_head.png",
    "purple_kneel_mouth.png",
    "purple_floor.png",
    "purple_floor_head.png",
    "purple_floor_mouth.png",
    "purple_floor_hand_fg.png",
    "purple_floor_leg_fg.png",
    "purple_eyes/purple_sofa_eye_L_sclera.png",
    "purple_eyes/purple_sofa_eye_L_iris.png",
    "purple_eyes/purple_sofa_eye_L_gloss.png",
    "purple_eyes/purple_sofa_eye_L_lash.png",
    "purple_eyes/purple_sofa_eye_R_sclera.png",
    "purple_eyes/purple_sofa_eye_R_iris.png",
    "purple_eyes/purple_sofa_eye_R_gloss.png",
    "purple_eyes/purple_sofa_eye_R_lash.png",
    "purple_eyes/purple_sofa_blink.png",
    "purple_eyes/purple_kneel_eye_L_sclera.png",
    "purple_eyes/purple_kneel_eye_L_iris.png",
    "purple_eyes/purple_kneel_eye_L_gloss.png",
    "purple_eyes/purple_kneel_eye_L_lash.png",
    "purple_eyes/purple_kneel_eye_R_sclera.png",
    "purple_eyes/purple_kneel_eye_R_iris.png",
    "purple_eyes/purple_kneel_eye_R_gloss.png",
    "purple_eyes/purple_kneel_eye_R_lash.png",
    "purple_eyes/purple_kneel_blink.png",
    "purple_eyes/purple_floor_eye_L_sclera.png",
    "purple_eyes/purple_floor_eye_L_iris.png",
    "purple_eyes/purple_floor_eye_L_gloss.png",
    "purple_eyes/purple_floor_eye_L_lash.png",
    "purple_eyes/purple_floor_eye_R_sclera.png",
    "purple_eyes/purple_floor_eye_R_iris.png",
    "purple_eyes/purple_floor_eye_R_gloss.png",
    "purple_eyes/purple_floor_eye_R_lash.png",
    "purple_eyes/purple_floor_blink.png"
)

Write-Host "==> Cleaning staging directory: $StageRoot"
if (Test-Path $StageRoot) {
    Remove-Item -Recurse -Force $StageRoot
}
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null

Write-Host "==> Publishing TouchMe ($Configuration, $Runtime, self-contained)..."
& dotnet publish $CsprojPath `
    -c $Configuration `
    -r $Runtime `
    --self-contained true `
    -p:PublishSingleFile=false `
    -p:DebugType=none `
    -p:DebugSymbols=false `
    -o $StageRoot

if ($LASTEXITCODE -ne 0) {
    throw "dotnet publish failed with exit code $LASTEXITCODE"
}

# Keep only the target runtime native WebView2Loader if extra runtime folders exist
$RuntimesDir = Join-Path $StageRoot "runtimes"
if (Test-Path $RuntimesDir) {
    Get-ChildItem -Directory $RuntimesDir | Where-Object { $_.Name -ne $Runtime } | ForEach-Object {
        Remove-Item -Recurse -Force $_.FullName
    }
}

Write-Host "==> Staging shared stage.html and $($RequiredParts.Count) PNG assets..."
$StageHtmlSrc = Join-Path $ProjectRoot "desktop/Resources/stage.html"
if (-not (Test-Path $StageHtmlSrc)) {
    throw "Missing required stage.html at $StageHtmlSrc"
}
New-Item -ItemType Directory -Force -Path $PartsDst | Out-Null
Copy-Item -Force $StageHtmlSrc (Join-Path $ResourcesDst "stage.html")

foreach ($part in $RequiredParts) {
    $src = Join-Path $ProjectRoot ("parts/" + $part)
    if (-not (Test-Path $src)) {
        throw "Missing required part asset: $src"
    }
    $dst = Join-Path $PartsDst $part
    $dstParent = Split-Path -Parent $dst
    if (-not (Test-Path $dstParent)) {
        New-Item -ItemType Directory -Force -Path $dstParent | Out-Null
    }
    Copy-Item -Force $src $dst
}

$VoiceSrcDir = Join-Path $ProjectRoot "parts/voice"
if (Test-Path $VoiceSrcDir) {
    $VoiceDstDir = Join-Path $PartsDst "voice"
    New-Item -ItemType Directory -Force -Path $VoiceDstDir | Out-Null
    Copy-Item -Force (Join-Path $VoiceSrcDir "*.mp3") $VoiceDstDir
    $VoiceManifest = Join-Path $VoiceSrcDir "voice_manifest.json"
    if (Test-Path $VoiceManifest) {
        Copy-Item -Force $VoiceManifest $VoiceDstDir
    }
    $voiceCount = (Get-ChildItem -File $VoiceDstDir -Filter *.mp3).Count
    Write-Host "==> Staged $voiceCount voice MP3 clips."
}

$ExePath = Join-Path $StageRoot "TouchMe.exe"
if (-not (Test-Path $ExePath)) {
    throw "Expected executable not found at $ExePath"
}

if (-not $SkipZip) {
    if (Test-Path $ZipPath) {
        Remove-Item -Force $ZipPath
    }
    Write-Host "==> Creating portable archive: $ZipPath"
    Compress-Archive -Path $StageRoot -DestinationPath $ZipPath -CompressionLevel Optimal
    $zipSizeMb = [Math]::Round((Get-Item $ZipPath).Length / 1MB, 2)
    Write-Host "==> Done: $ZipPath ($zipSizeMb MB)"
} else {
    Write-Host "==> Done (folder): $StageRoot"
}
