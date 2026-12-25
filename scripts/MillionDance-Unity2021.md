# MillionDance 的 Unity 2021 模型读取修复

本地构建使用 [MLTDTools v0.3.0](https://github.com/OpenMLTD/MLTDTools/releases/tag/v0.3.0) 的 MillionDance 和配套依赖，只重建了 `AssetStudio.dll`。该版本和 MLTDTools 的 `e2ba4cc` 都指向 [hozuki/AssetStudio 的 e81c66b](https://github.com/hozuki/AssetStudio/tree/e81c66b7a8bd48d97c76f8b25ee72cd9d6f33ee3)。补丁保存在 `scripts/assetstudio-unity2021.patch`，以便在另一份源码中重建子模块的改动。

## 原因

原版从错误的偏移开始读取压缩数据，解出的头、身资源都无法通过 `SerializedFile.IsSerializedFile` 检查。转换先加载身体，因此日志显示 `Cannot load body avatar.`。两个 2021.3.21f1 样本都含有 Avatar。

- 读取 UnityFS 时分别处理 v7 起的文件头对齐和标志位 `0x200` 指定的数据起始对齐。旧版 v6 样本不需要这些填充。
- 更新渲染器标志、材质关键字与整型参数、贴图 mip 和平台数据的读取。网格与贴图共用的流偏移在 Unity 2020 起占 64 位。版本分支参考了 [AssetStudio 上游](https://github.com/Perfare/AssetStudio/tree/d158e86/AssetStudio)。
- 仅在只有一个骨骼索引且没有权重通道时赋予权重 1。新版脸、眼和头饰共 1,352 个顶点使用这种布局。
- MillionDance 使用材质中的纹理引用。2021 及以上的着色器程序保留为原始对象，不交给旧版着色器解析器。读取失败时将文件或对象信息写入程序日志。

## 重建与测试

在 Windows 上安装 Git、Visual Studio 的 MSBuild 和 .NET Framework 4.7.2 目标包。如果从发布包重建，用 Git 克隆 [MLTDTools](https://github.com/OpenMLTD/MLTDTools)，将本目录中的补丁和两个 ps1 文件复制到仓库的 `scripts` 目录。在 MLTDTools 根目录用 PowerShell 执行。若已有初始化好的子模块，可跳过第一条命令。

```powershell
git submodule update --init thirdparty/AssetStudio
.\scripts\build_milliondance_reader.ps1
$samples = (Get-ChildItem ..\pack -Recurse -File -Filter *.unity3d | Where-Object { $_.Name -match '^c[bh]_' }).FullName
.\scripts\test_milliondance_reader.ps1 -Bundles $samples
```

构建脚本会在子模块工作区应用补丁。已经应用时会直接编译。将 `thirdparty\AssetStudio\AssetStudio\bin\Release\AssetStudio.dll` 放入单独解压的 v0.3.0 工具目录，保留同目录的 `AssetStudioUtility.dll`、`Texture2DDecoder.dll` 和其他原版依赖。只编译读取库无需 FBX SDK。

测试脚本读取指定的常规头部和身体模型包，检查 Avatar、网格、蒙皮权重、渲染器、材质及贴图数据。测试样本未包含在源码补丁中。完整导出可按 [MillionDance 手册](https://github.com/OpenMLTD/MLTDTools/wiki/MillionDance-Manual) 只勾选 Generate model (PMX)，分别选择 ch 和 cb 文件并按 Go。

## 本次验证

以下是保留默认高光、物理和 160 cm 身高时的导出结果。两种模式共用纹理，骨骼数量不同。

| 样本 | 顶点 | 三角面 | PNG | MLTD / Generic MMD 骨骼 | 表情 |
|---|---:|---:|---:|---:|---:|
| pr001_004yuk，Unity 2018.4 | 7,022 | 8,579 | 9 | 204 / 215 | 33 |
| ss010_032emi，Unity 2021.3 | 10,908 | 12,369 | 13 | 184 / 195 | 33 |

两组都通过了 PMX 结构、索引、骨骼权重与贴图检查。两种模式下旧包的 PMX 和 PNG 均与未修改的 v0.3.0 逐字节一致。未验证舞蹈、镜头包或其他 Unity 版本。Generic MMD 的 TDA 姿势刚体旋转校正仍是原版已知限制。
