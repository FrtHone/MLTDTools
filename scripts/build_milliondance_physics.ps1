# Build the WinForms converter using existing v0.3.0 binaries, including the
# patched reader. No FBX SDK, C++ build or NuGet restore is required.
param(
    [string] $SourceRoot = (Split-Path -Parent $PSScriptRoot),
    [string] $ReleaseDir = (Join-Path $SourceRoot '..\MillionDance-Fixed'),
    [string] $OutputDir = (Join-Path $SourceRoot 'src\MillionDance\bin\x86\Physics')
)
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $SourceRoot 'src\MillionDance\MillionDance.csproj')).Path
$targets = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'milliondance_release_refs.targets')).Path
$release = (Resolve-Path -LiteralPath $ReleaseDir).Path.TrimEnd('\')
$bin = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir).TrimEnd('\')
if ($bin -eq $release) { throw 'Choose an output directory separate from the release binaries.' }

$msbuild = (Get-Command MSBuild.exe -ErrorAction SilentlyContinue).Source
if (!$msbuild) {
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if (Test-Path -LiteralPath $vswhere) {
        $msbuild = & $vswhere -latest -products '*' -requires Microsoft.Component.MSBuild -find 'MSBuild\**\Bin\MSBuild.exe' |
            Select-Object -First 1
    }
}
if (!$msbuild) { throw 'Install MSBuild and the .NET Framework 4.7.2 targeting pack.' }

& $msbuild $project /nologo /verbosity:minimal /p:Configuration=Release /p:Platform=x86 `
    "/p:CustomAfterMicrosoftCommonTargets=$targets" "/p:MillionDanceDeps=$release" `
    "/p:OutputPath=$bin/" "/p:BaseIntermediateOutputPath=$bin.obj/" /p:DebugType=none /p:Deterministic=true
if ($LASTEXITCODE -ne 0) { throw 'MillionDance build failed.' }
Write-Output (Join-Path $bin 'MillionDance.exe')
