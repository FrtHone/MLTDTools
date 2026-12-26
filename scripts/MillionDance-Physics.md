# MillionDance 的 PMX 物理修复

本版在 Unity 2021 读取修复上重新编译了 MillionDance.exe。旧的读取修复文档只描述 AssetStudio.dll 的变更，物理行为以本文为准。

## 转换规则

- 以合并头像和服装、修正姿势后的骨架为准。每个能定位到的球形 SwayBone 生成一个动态刚体。没有独立摆动数据的末端骨骼继承父骨骼运动，避免生成悬空刚体。
- 关节位于骨骼原点，按真实父子关系连接。摆动链首端接在跟随父骨骼的无碰撞刚体上。这样两套头像节点中名字相近的 ATAMA 不会被混用。
- 平移上下限相等，并保留 0.000001 个 PMX 单位的固定偏移，以减少 Bullet 在误差恰为零时跳过约束产生的抖动。旋转限位使用弧度，角弹簧按力臂与球体惯量设上限。链尾质量逐级减小，阻尼偏大，优先保证动作停下后迅速稳定。
- 腿、躯干和手臂的胶囊刚体沿导出后的骨骼排列。裙摆只与腿碰撞，头发可以与手臂、躯干碰撞。与某组初始相交的摆动球会忽略该组。取消发束之间和裙片之间的互撞，减少相互挤压。

这是对游戏摆动数据的近似转换。其他骨骼命名、特殊配饰、非球形摆动节点和很小的非标准模型未充分测试。大幅抬腿、快速转身或瞬间跳帧仍可能穿模。测试使用正常 PMX 比例。

## 第二版的碰撞与调节项

导出器先从蒙皮权重大于 0.2 的顶点估计裙长。较长的单节裙片把碰撞球放到腰部至下摆距离的 84% 处，再为两腿留出初始间隙。前后裙片允许沿抬腿方向掀起，侧边裙片可以向外张开。躯干、袖子和腿使用更大的碰撞胶囊，短发接近肩膀时根据初始间隙收窄手臂胶囊。

打开 Import physics 后，程序根据摆动骨骼及其子骨骼的权重追加顶点变形。SkirtWide、SkirtFront、HairOut、HairBack、HairLift 归入 PMX 的其他面板。程序导出的变形初值均为 0。没有相应可动顶点的模型会省略对应变形。

## 从附带补丁重建

在 Windows 安装 Git、Visual Studio MSBuild 和 .NET Framework 4.7.2 目标包。将解压后的 MillionDance-Blender-v2 放在源码文件夹旁边。使用[上游 e2ba4cc](https://github.com/OpenMLTD/MLTDTools/tree/e2ba4ccf839b687bdb3084728dd1c1d8d6062e37) 的干净源码时，在仓库根目录按顺序执行以下 PowerShell 命令。本分支已包含补丁的改动和构建脚本，只需执行最后一条命令。

```powershell
Copy-Item ..\MillionDance-Blender-v2\Source\* .\scripts\
git apply .\scripts\milliondance-blender.patch
.\scripts\build_milliondance_physics.ps1 -ReleaseDir ..\MillionDance-Blender-v2\bin -OutputDir ..\MillionDance-Rebuilt
```

构建脚本复用发布目录的 32 位依赖和修复后的 AssetStudio.dll。需要从源码重建该 DLL 时，按 MillionDance-Unity2021.md 操作。程序运行时需保留 Resources、各 DLL 和 TDFacial 文件。

## 回归检查

使用 Python 3.9 或更高版本，无需额外包。在仓库根目录对另存的 PMX 运行下面的命令。

```powershell
python .\scripts\test_milliondance_physics.py --sliders (Get-ChildItem ..\pack\*\*_Fit.pmx).FullName
python .\scripts\test_milliondance_physics.py --static (Get-ChildItem ..\Models-Physics-v2\*\*_NoPhysics.pmx).FullName
```

脚本检查本工具输出的 PMX 2.0 结构、贴图、权重、关节连接、旋转限制、弹簧和初始碰撞。它不运行物理引擎。

| 本地样本 | 原先未连接的动态刚体 | 新版动态刚体 | 新版关节 | 修复后未连接 |
|---|---:|---:|---:|---:|
| pr001_004yuk | 40 | 44 | 44 | 0 |
| ss010_032emi | 19 | 40 | 40 | 0 |

本轮测试使用 pr001_004yuk 的 155 cm 和 ss010_032emi 的 156 cm。用 MMD 9.32 x64 加载短发模型，在 anytime 下核对 other 菜单和 SkirtWide 调节。另用 Three.js MMDPhysics 和 Ammo.js 做合成动作测试，逐帧检查腿部皮肤和裙子外层的三角面相交，以及可动发束和上衣、肩臂间的相交。头发测试排除固定头皮和颈部接缝，裙摆测试排除内衬。实际 MMD 的求解和动作顺序可能不同。

样本目录的 Fit 副本在导出后单独加了少量形状调整，数值见模型包说明。常规导出的文件保留原始形状。合成测试不能涵盖所有舞蹈，尤其是物理时间步较大时的斜向抬腿，仍可能出现穿模。
