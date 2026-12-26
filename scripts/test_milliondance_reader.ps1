# Test common MLTD head/body bundles. No game data is included in the repository.
param(
    [Parameter(Mandatory = $true)]
    [string[]] $Bundles,
    [string] $Reader = "$PSScriptRoot\..\thirdparty\AssetStudio\AssetStudio\bin\Release\AssetStudio.dll"
)

$ErrorActionPreference = 'Stop'
[void][Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $Reader).Path)

foreach ($path in $Bundles) {
    $file = Get-Item -LiteralPath $path
    $manager = [AssetStudio.AssetsManager]::new()
    try {
        $manager.LoadFiles($file.FullName)
        $objects = @($manager.assetsFileList | ForEach-Object { $_.Objects })
        $meshes = @($objects | Where-Object { $_ -is [AssetStudio.Mesh] })
        $renderers = @($objects | Where-Object { $_ -is [AssetStudio.SkinnedMeshRenderer] })
        if (!($objects | Where-Object { $_ -is [AssetStudio.Avatar] }) -or !$meshes.Count) {
            throw "Missing avatar or mesh in $file"
        }
        foreach ($asset in $manager.assetsFileList) {
            if ($asset.Objects.Count -ne $asset.m_Objects.Count) {
                throw "Some objects in $file failed to deserialize"
            }
        }

        $vertices = 0
        $slots = 0
        foreach ($mesh in $meshes) {
            $vertices += $mesh.m_VertexCount
            if (!$mesh.m_VertexCount -or !$mesh.m_Indices.Count -or $mesh.m_Skin.Length -ne $mesh.m_VertexCount) {
                throw "Incomplete geometry or skin for $($mesh.m_Name) in $file"
            }
            foreach ($skin in $mesh.m_Skin) {
                $w = $skin.weight
                $sum = $w[0] + $w[1] + $w[2] + $w[3]
                if ([double]::IsNaN($sum) -or [Math]::Abs($sum - 1) -gt 0.001) {
                    throw "Invalid weight sum $sum for $($mesh.m_Name) in $file"
                }
            }

            $renderer = $renderers | Where-Object { $_.m_Mesh.m_PathID -eq $mesh.m_PathID } | Select-Object -First 1
            if (!$renderer -or !$mesh.m_SubMeshes.Length -or $renderer.m_Materials.Length -lt $mesh.m_SubMeshes.Length) {
                throw "Missing renderer or material slots for $($mesh.m_Name) in $file"
            }
            if ($renderer.m_Bones.Length -ne $mesh.m_BindPose.Length) {
                throw "Renderer bone count differs from bind pose count for $($mesh.m_Name) in $file"
            }
            foreach ($pointer in $renderer.m_Materials) {
                $material = $null
                if (!$pointer.TryGet([ref]$material)) { throw "Unresolved material in $file" }
                $main = $material.m_SavedProperties.m_TexEnvs | Where-Object Key -eq '_MainTex'
                $texture = $null
                if (!$main -or !$main.Value.m_Texture.TryGet([ref]$texture) -or !($texture -is [AssetStudio.Texture2D])) {
                    throw "Missing main texture for $($material.m_Name) in $file"
                }
                if ($texture.m_Width -le 0 -or $texture.m_Height -le 0 -or
                    ![Enum]::IsDefined([AssetStudio.TextureFormat], $texture.m_TextureFormat)) {
                    throw "Invalid main texture dimensions or format for $($texture.m_Name) in $file"
                }
                $data = $texture.image_data.GetData()
                if (!$data.Length -or ($texture.m_StreamData -and $data.Length -ne $texture.m_StreamData.size)) {
                    throw "Empty or truncated texture $($texture.m_Name) in $file"
                }
                $slots++
            }
        }
        Write-Output "PASS $($file.Name) - meshes=$($meshes.Count), vertices=$vertices, material slots=$slots"
    } finally {
        $manager.Clear()
    }
}
