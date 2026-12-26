# Windows PowerShell 5.1 or PowerShell 7. Blender supplies its own Python and NumPy.
[CmdletBinding()]
param(
    [Parameter(Position=0, Mandatory)][string] $InputDir,
    [Parameter(Position=1, Mandatory)][string] $OutputFile,
    [ValidateRange(1,300)][int] $Height = 160,
    [ValidateRange(1,39)][int] $MotionNumber = 1,
    [ValidateRange(1,39)][int] $FormationNumber = 1,
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string] $Song,
    [string] $Body, [string] $Head, [string] $Dance, [string] $Scenario, [string] $Camera,
    [string] $Blender, [string] $Bin,
    [switch] $ModelOnly, [switch] $Raw, [switch] $KeepIntermediate, [switch] $Force
)
$ErrorActionPreference = 'Stop'
if (!$Bin) { $Bin = Join-Path $PSScriptRoot 'bin' }

function Find-MillionDanceBundle([string]$Prefix, [string]$File, [bool]$Required) {
    if ($File) { return (Resolve-Path -LiteralPath $File).Path }
    $matchesFound = @(Get-ChildItem -LiteralPath $inputPath -Filter ($Prefix + '_*.unity3d') -File)
    if ($matchesFound.Count -gt 1) {
        throw "Multiple $Prefix bundles. Pass the desired path using -Body, -Head, -Dance, -Scenario or -Camera."
    }
    if ($matchesFound.Count -eq 1) { return $matchesFound[0].FullName }
    if ($Required) { throw "Missing bundle $($Prefix)_*.unity3d in $inputPath" }
}

function Find-MillionDanceBlender {
    if ($Blender) { return (Resolve-Path -LiteralPath $Blender).Path }
    $root = if ($env:ProgramW6432) { $env:ProgramW6432 } else { $env:ProgramFiles }
    $lts = Join-Path $root 'Blender Foundation\Blender 4.5\blender.exe'
    if (Test-Path -LiteralPath $lts -PathType Leaf) { return $lts }
    $cmd = Get-Command blender.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    $install = Get-ChildItem -Path "$root\Blender Foundation\Blender *\blender.exe" -File -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if ($install) { return $install.FullName }
    throw 'Install Blender 4.5 LTS or specify -Blender "C:\path\to\blender.exe".'
}

$inputPath = (Resolve-Path -LiteralPath $InputDir).Path
$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputFile)
if ([IO.Path]::GetExtension($output) -ne '.blend') { throw 'OutputFile must end in .blend' }
if ((Test-Path -LiteralPath $output) -and !$Force) { throw "File exists. Choose a new name or specify -Force to replace $output" }
if (!(Test-Path -LiteralPath (Join-Path $Bin 'MillionDance.exe') -PathType Leaf)) {
    throw 'Missing bin\MillionDance.exe. Pass -Bin with the patched MillionDance directory.'
}
$program = Find-MillionDanceBlender
$bodyPath = Find-MillionDanceBundle 'cb' $Body $true
$headPath = Find-MillionDanceBundle 'ch' $Head $true
$extract = @('-Bin', (Resolve-Path -LiteralPath $Bin).Path, '-Body', $bodyPath, '-Head', $headPath,
    '-Height', $Height, '-MotionNumber', $MotionNumber, '-FormationNumber', $FormationNumber)
if (!$ModelOnly) {
    if ($Song) {
        # Restrict all three inputs to the requested song in a mixed folder.
        # Explicit paths still win, e.g. for a non-standard camera bundle.
        if (!$Dance) { $Dance = Join-Path $inputPath ('dan_{0}_{1:00}.imo.unity3d' -f $Song,$MotionNumber) }
        if (!$Scenario) { $Scenario = Join-Path $inputPath "scrobj_$Song.unity3d" }
        if (!$Camera) {
            $candidate = Join-Path $inputPath "cam_$Song.imo.unity3d"
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $Camera = $candidate }
        }
    }
    $dancePath = Find-MillionDanceBundle 'dan' $Dance $false
    $scriptPath = Find-MillionDanceBundle 'scrobj' $Scenario ([bool]$dancePath)
    if (!$Song -or $Camera) { $cameraPath = Find-MillionDanceBundle 'cam' $Camera $false }
    if ($dancePath) { $extract += @('-Dance', $dancePath) }
    if ($scriptPath) { $extract += @('-Scenario', $scriptPath) }
    if ($cameraPath) { $extract += @('-Camera', $cameraPath) }
}

[IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($output)) | Out-Null
$host32 = Join-Path $env:windir 'SysWOW64\WindowsPowerShell\v1.0\powershell.exe'
$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
$jobName = 'MillionDance-' + [guid]::NewGuid().ToString('N')
$job = Join-Path $tempRoot $jobName
New-Item -ItemType Directory -Path $job -ErrorAction Stop | Out-Null
try {
    Write-Host "Reading MLTD at $Height cm"
    & $host32 -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'extract.ps1') -OutputDir $job @extract
    if ($LASTEXITCODE -ne 0) { throw "MillionDance exited with $LASTEXITCODE" }

    # Build in isolation. A failed conversion must not truncate an existing project.
    $result = Join-Path $job 'scene.blend'
    $options = @('--background', '--factory-startup', '--python-exit-code', 1, '--python',
        (Join-Path $PSScriptRoot 'export_blend.py'), '--', $job, $result, '--height', $Height,
        '--input-name', [IO.Path]::GetFileNameWithoutExtension($bodyPath))
    if ($Raw) { $options += '--raw' }
    & $program @options
    if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $result -PathType Leaf)) {
        throw "Blender export failed with exit code $LASTEXITCODE"
    }
    [IO.File]::Copy($result, $output, $Force.IsPresent)
    Write-Output $output
} finally {
    if ($KeepIntermediate) {
        Write-Host "Intermediate files in $job"
    } elseif (Test-Path -LiteralPath $job -PathType Container) {
        # Delete only the unique directory created for this invocation.
        $resolved = (Resolve-Path -LiteralPath $job).Path
        if ([IO.Path]::GetDirectoryName($resolved) -eq $tempRoot -and [IO.Path]::GetFileName($resolved) -eq $jobName) {
            Remove-Item -LiteralPath $resolved -Recurse -Force
        }
    }
}
