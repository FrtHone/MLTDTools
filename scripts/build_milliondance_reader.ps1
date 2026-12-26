# Build only the managed reader used by MillionDance v0.3.0.
# Keep the other binaries, including the x86 texture decoder, from the release.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$studio = Join-Path $root 'thirdparty\AssetStudio'
$patch = Join-Path $PSScriptRoot 'assetstudio-unity2021.patch'
$project = Join-Path $studio 'AssetStudio\AssetStudio.csproj'
if (!(Test-Path -LiteralPath $project)) {
    throw 'Initialize the dependency first with git submodule update --init thirdparty/AssetStudio'
}

$msbuild = (Get-Command MSBuild.exe -ErrorAction SilentlyContinue).Source
if (!$msbuild) {
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if (Test-Path -LiteralPath $vswhere) {
        $msbuild = & $vswhere -latest -products '*' -requires Microsoft.Component.MSBuild -find 'MSBuild\**\Bin\MSBuild.exe' |
            Select-Object -First 1
    }
}
if (!$msbuild) { throw 'Install MSBuild and the .NET Framework 4.7.2 targeting pack.' }

# A submodule checkout does not include local edits from its parent repository.
# Do not reset the checkout or overwrite conflicting edits.
git -C $studio apply --reverse --check --quiet $patch
if ($LASTEXITCODE -ne 0) {
    git -C $studio apply $patch
    if ($LASTEXITCODE -ne 0) { throw 'Cannot apply the reader patch. Check the AssetStudio revision and local edits.' }
}

& $msbuild $project /nologo /verbosity:minimal /p:Configuration=Release /p:Platform=AnyCPU `
    /p:DebugType=none /p:DebugSymbols=false /p:Deterministic=true
if ($LASTEXITCODE -ne 0) { throw 'AssetStudio build failed.' }
Write-Output (Join-Path $studio 'AssetStudio\bin\Release\AssetStudio.dll')
