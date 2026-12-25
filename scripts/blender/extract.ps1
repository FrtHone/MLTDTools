# Internal MillionDance bridge. Run with the x86 Windows PowerShell host.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Bin,
    [Parameter(Mandatory)][string]$Body,
    [Parameter(Mandatory)][string]$Head,
    [string]$Dance,
    [string]$Scenario,
    [string]$Camera,
    [Parameter(Mandatory)][string]$OutputDir,
    [ValidateRange(1, 300)][int]$Height = 160,
    [ValidateRange(1, 39)][int]$MotionNumber = 1,
    [ValidateRange(1, 39)][int]$FormationNumber = 1
)
$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess) {
    throw 'MillionDance requires 32-bit Windows PowerShell (SysWOW64).'
}
if ($Dance -and !$Scenario) {
    throw 'The scenario bundle (scrobj_*.unity3d) is required for animation.'
}
$binDir = (Resolve-Path -LiteralPath $Bin).Path
$outDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir)
[IO.Directory]::CreateDirectory($outDir) | Out-Null
[Environment]::CurrentDirectory = $binDir
$asm = [Reflection.Assembly]::LoadFrom((Join-Path $binDir 'MillionDance.exe'))
# Avoid blocking a batch conversion on WinForms assertion dialogs.
[Diagnostics.Trace]::Listeners.Clear()
[Diagnostics.Trace]::Listeners.Add([Diagnostics.ConsoleTraceListener]::new($true)) | Out-Null
$prefix = 'OpenMLTD.MillionDance.'
$ip = [Activator]::CreateInstance($asm.GetType($prefix+'MainWorkerInputParams'), $true)
$ip.GenerateModel = $true
$ip.InputHead = (Resolve-Path -LiteralPath $Head).Path
$ip.InputBody = (Resolve-Path -LiteralPath $Body).Path
$ip.OutputModel = Join-Path $outDir 'model.pmx'
$expected = @($ip.OutputModel)
$ip.FacialExpressionMappingFilePath = Join-Path $binDir 'Resources\facial_expr.json'
$ip.MotionSource = 'Mltd'
$ip.ScalePmx = $ip.ConsiderIdolHeight = $ip.ScaleVmd = $true
$ip.IdolHeight = $Height / 100.0
$ip.TranslateBoneNames = $ip.HideUnityGeneratedBones = $ip.TranslateFacialExpressionNames = $true
$ip.ImportPhysics = $ip.ApplyGameStyledToon = $ip.AddHairHighlights = $ip.AddEyesHighlights = $true
$ip.SkinToonNumber = 5
$ip.ClothesToonNumber = 4
$ip.TransformTo30Fps = $true
$ip.MotionNumber = $MotionNumber
$ip.FormationNumber = $FormationNumber
if ($Scenario) {
    $ip.InputScenario = (Resolve-Path -LiteralPath $Scenario).Path
    $ip.GenerateLipSync = $ip.GenerateFacialExpressions = $true
    $ip.OutputLipSync = Join-Path $outDir 'lip.vmd'
    $ip.OutputFacialExpressions = Join-Path $outDir 'face.vmd'
    $expected += $ip.OutputLipSync, $ip.OutputFacialExpressions
}
if ($Dance) {
    $ip.GenerateCharacterMotion = $true
    $ip.InputDance = (Resolve-Path -LiteralPath $Dance).Path
    $ip.OutputCharacterAnimation = Join-Path $outDir 'motion.vmd'
    $expected += $ip.OutputCharacterAnimation
}
if ($Camera) {
    # VMD replaces animated focal lengths with a fixed FOV. Keep the original 60 Hz samples.
    $cameraPath = (Resolve-Path -LiteralPath $Camera).Path
    $loader = $asm.GetType($prefix + 'Core.IO.ResourceLoader')
    $cameraSet = $loader.GetMethod('LoadCamera').Invoke($null, @($cameraPath, $null))
    if (!$cameraSet.Default) { throw "Cannot load camera $cameraPath" }
    $cameraType = $asm.GetType($prefix + 'Entities.Internal.CameraAnimation')
    $cameraClip = $cameraType.GetMethod('CreateFrom').Invoke($null, @($cameraSet.Default))
    [Reflection.Assembly]::LoadFrom((Join-Path $binDir 'Newtonsoft.Json.dll')) | Out-Null
    $cameraFile = Join-Path $outDir 'camera.json'
    [IO.File]::WriteAllText($cameraFile, [Newtonsoft.Json.JsonConvert]::SerializeObject($cameraClip.CameraFrames))
    $expected += $cameraFile
}
# The worker uses the form for its log. Run it synchronously without showing a window.
$form = [Activator]::CreateInstance($asm.GetType($prefix+'FMain'), $true)
$flags = [Reflection.BindingFlags]'NonPublic,Instance'
try {
    $worker = [Activator]::CreateInstance($asm.GetType($prefix+'MainWorker'), @($form, $ip))
    $worker.GetType().GetMethod('DoWorkInternal', $flags).Invoke($worker, @($ip))
} catch {
    throw $_.Exception.ToString()
} finally {
    Write-Host $form.GetType().GetField('txtLog', $flags).GetValue($form).Text
    $form.Dispose()
}
foreach ($file in $expected) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf) -or !(Get-Item -LiteralPath $file).Length) {
        throw "MillionDance failed to generate $file. Check the preceding conversion log."
    }
}
