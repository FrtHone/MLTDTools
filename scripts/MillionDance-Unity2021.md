# MillionDance 的 Unity 2020、2021 和 Unity 6 模型读取修复

本文记录单独替换 [MLTDTools v0.3.0](https://github.com/OpenMLTD/MLTDTools/releases/tag/v0.3.0) 中 `AssetStudio.dll` 的读取测试。完整的 Blender 发布包还重建了 `MillionDance.exe`，包含物理、表情和头饰等修复。上游 v0.3.0 和 MLTDTools 的 `e2ba4cc` 都指向 [hozuki/AssetStudio 的 e81c66b](https://github.com/hozuki/AssetStudio/tree/e81c66b7a8bd48d97c76f8b25ee72cd9d6f33ee3)。读取补丁保存在 `scripts/assetstudio-unity2021.patch`。

## 原因

原版从错误的偏移开始读取压缩数据，解出的头、身资源都无法通过 `SerializedFile.IsSerializedFile` 检查。转换先加载身体，因此日志显示 `Cannot load body avatar.`。两个 2021.3.21f1 样本都含有 Avatar。

- 读取 UnityFS 时分别处理 v7 起的文件头对齐和标志位 `0x200` 指定的数据起始对齐。旧版 v6 样本不需要这些填充。
- 更新渲染器标志、材质关键字与整型参数、贴图 mip 和平台数据的读取。网格与贴图共用的流偏移在 Unity 2020 起占 64 位。版本分支参考了 [AssetStudio 上游](https://github.com/Perfare/AssetStudio/tree/d158e86/AssetStudio)。
- 仅在只有一个骨骼索引且没有权重通道时赋予权重 1。新版脸、眼和头饰共 1,352 个顶点使用这种布局。
- MillionDance 使用材质中的纹理引用。自 Unity 2020 起，着色器程序的序列化布局与旧版解析器不兼容。读取器将这些 Shader 保留为原始对象，继续读取材质和贴图。该处理不还原 Unity 的着色器程序。Unity 2018 和 2019 仍使用原解析器。读取失败时将文件或对象信息写入程序日志。

## 重建与测试

在 Windows 上安装 Git、Visual Studio 的 MSBuild 和 .NET Framework 4.7.2 目标包。[本分支](https://github.com/FrtHone/MLTDTools) 已包含下列脚本。若使用上游 `e2ba4cc`，将发布包 Source 中的 `assetstudio-unity2021.patch`、`build_milliondance_reader.ps1` 和 `test_milliondance_reader.ps1` 复制到仓库的 `scripts` 目录。在 MLTDTools 根目录用 PowerShell 执行。若已有初始化好的子模块，可跳过第一条命令。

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

两组都通过了 PMX 结构、索引、骨骼权重与贴图检查。两种模式下旧包的 PMX 和 PNG 均与未修改的 v0.3.0 逐字节一致。Generic MMD 的 TDA 姿势刚体旋转校正仍是原版已知限制。

### Unity 2020.3.32f1 补充验证

039kon 的 `cb_ex017_a` 和 `ch_ex017_039kon` 合计包含 10 个 Shader。早期补丁只对 Unity 2021 及以后版本跳过着色器程序的解析，处理这组 Unity 2020 模型时曾出现整数溢出、内存分配异常和读取越界。修复后身体包保留了 304 个对象，头部包保留了 96 个对象，数量均与文件索引相符。四组模型（004yuk、051tmg、039kon、032emi）的八个头身包均通过读取测试。

使用 143 cm 身高分别搭配 s02kon（Unity 2018.4.12f1）和 s03kon（Unity 2021.3.21f1）导出。每组的模型、14 张贴图、三个 VMD 和相机 JSON 与修复前成功输出的文件逐字节一致，日志中不再出现 Shader 读取错误。表情映射表缺少的编号仍由 MillionDance 单独处理。

### Unity 6000.2.6f2 和 043nor

ss013 的头身包带有序列化字段表（TypeTree）。按字段表读取新增的光线追踪、剔除和网格 LOD 字段后，材质数组长度在对象偏移 80。旧版在偏移 68 把浮点数 1.0 的位模式当成 1,065,353,216 个材质，导致内存分配失败。现在还会在分配材质、骨骼和形态权重数组前核对对象剩余字节。另按字段表处理贴图回退字段、mipmap 分组名与网格碰撞烘焙选项。未验证剥离字段表的 Unity 6 文件。

此样本还需要重新编译 MillionDance.exe。读取头部 `_sway` 文本时去除开头的 UTF-8 BOM，避免把它当成键名 `Top` 的一部分。输入文件无需改动。

在 164 cm 下，身体网格有 6,258 个顶点和 8 个材质槽，头部 5 个网格合计 3,070 个顶点和 7 个材质槽。五组模型的 10 个头身包均通过读取检查。对 004yuk、032emi、051tmg 和 039kon 重新导出，PMX 和贴图与 Blender v2.0.0 逐字节一致。
