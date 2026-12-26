# MillionDance 导出 Blender 工程

在 64 位 Windows 上准备 .NET Framework 4.7.2 或更高版本、Visual C++ 2017 x86 运行库或兼容版本，以及 Blender 4.5 LTS。无需 MMD 插件或单独安装 Python。工具不附带游戏资源、示例工程、舞台或音频。

从 [Releases](https://github.com/FrtHone/MLTDTools/releases/latest) 下载 `MillionDance-Blender-v2.zip` 并解压整个目录。保留 `Export-Blender.cmd` 旁的脚本、`bin` 和其中的 `Resources`。双击 `bin\MillionDance.exe` 可使用 MMD 转换界面。使用源码时请先按[仓库首页](https://github.com/FrtHone/MLTDTools#milliondance-in-this-fork)构建，随后把下面命令中的 `.\MillionDance-Blender-v2\` 换成 `.\scripts\blender\`。

## 第一次导出

把一组 `cb_` 身体、`ch_` 头部和配套的 `dan_` 舞蹈、`scrobj_` 场景、可选的 `cam_` 镜头放在 `pack\motion` 下。在包含 `MillionDance-Blender-v2` 和 `pack` 的目录打开 PowerShell。第一个参数是输入目录，第二个是输出文件名。已有同名工程时会停止。

~~~powershell
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\motion .\my_dance.blend -Height 160
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\motion .\my_model.blend -Height 160 -ModelOnly
~~~

第一条命令导出带动作的工程，第二条只需要头部和身体，生成可自行摆姿势的 T 姿势模型。身高按静止网格从最低点到最高点量取，含鞋、头发和头饰。贴图已打包到工程中。用 Blender 打开后按空格播放或暂停。

### 看镜头和材质

1. 按小键盘 0 进入相机，按 F12 渲染当前帧。没有小键盘时，用三维视图的「视图 → 摄像机 → 活动摄像机」。有些歌曲以舞台空镜开场，可在时间轴上向后拖动。
2. 要一直看正面全身，在右侧「场景属性」的「摄像机」里选 Study Camera。它会跟随角色的平面位移。换回 MLTD Camera 就能看原镜头和变焦。时间轴上的 Shot 标记对应切镜。
3. 打开时使用带贴图的实体预览，便于流畅拖动。按 Z 切到「材质预览」或 F12 查看完整高光、透明和卡通明暗。材质节点使用自发光保留贴图色彩，灯光对它的影响很小。

### 试着自己做一个动作

打开只有模型的工程，先另存一份。右上角的大纲视图中展开角色集合，选 Rig。进入「姿态模式」，需要透视骨骼时在骨架的「视图显示」里启用「在前面」。在第 1 帧选中「左ひじ」，按 I 给旋转插帧。在第 20 帧按 R 转动前臂，左键确认，再按 I 给旋转插帧。退回第 1 帧按空格。若插帧菜单未弹出，检查当前插帧集是否包含旋转。

退出姿态模式，选 Character，打开绿色三角形图标的「数据 → 形态键」。尝试拖动「まばたき」控制闭眼，或用「あ」控制张口。用带动作的工程练习时，已有动画的数值随帧变化。要保留改动，可把鼠标放在形态键值上按 I。

### 微调穿模

裙子正面穿腿时，先试 SkirtFront。两侧太窄时试 SkirtWide。后发碰背时试 HairBack，碰肩时试 HairLift，头发靠身体过近时试 HairOut。每次只改一项，从 0.1 开始。在问题帧前后各约 5 帧插入 0 值，在问题帧插入调整值，就能让修正只影响附近几帧。每套模型有权重的部位才会生成相应调节项。

## 004yuk 和 s03yuk

~~~powershell
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\yuk .\004yuk_155cm_s03yuk.blend -Height 155 -Song s03yuk
~~~

普通段落的口型在约 108.96 秒闭合。约 120.11 秒的两条口型分别属于不同的特殊演出。旧版会把它们一起读入，随后报错 `Cannot find the next active lip sync frame`。请更新 `bin\MillionDance.exe`。新版按演出分支选择口型、唱歌开关与表情。若选中的演出以元音结束且没有闭口指令，最后一个元音会在 0.1 秒内收回。

要逐帧验证这组工程，可运行以下命令，检查最后一个普通口型是否保留以及第 3269 帧至片尾是否保持闭口。

~~~powershell
& 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe' -b --factory-startup .\004yuk_155cm_s03yuk.blend --python-exit-code 1 -P .\MillionDance-Blender-v2\verify_blend.py -- 155 --s03yuk
~~~

## 043nor 和 Unity 6 模型

043nor 的 ss013 头身包来自 Unity 6000.2.6f2，动作来自 Unity 2021.3.36f1。请同时更新 `bin\AssetStudio.dll` 和 `bin\MillionDance.exe`。如果只更新读取库，头部摆动配置开头的 UTF-8 字节顺序标记仍可能引发 `Key ... Top` 错误。

~~~powershell
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\motion3 .\043nor_164cm_s03nor.blend -Height 164 -Song s03nor
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\motion3 .\043nor_164cm.blend -Height 164 -ModelOnly
~~~

s03nor 的默认相机只有一段连续运镜。工程打开时停在角色入镜后的预览帧，按 Shift + 左方向键可回到第 1 帧。开头是舞台空镜。第 530 帧可看全身，第 2680 帧可检查眼镜和表情。该造型为短发和裤装，未额外生成发辫或裙摆跟随。缺少映射的表情编号 8、4、6 使用默认表情。

## 039kon 和同一目录中的多套动作

在包含 pack 和 MillionDance-Blender-v2 的目录运行。039 是角色编号，kon 是名字。身体文件是 cb_ex017_a.unity3d，头部文件是 ch_ex017_039kon.unity3d。两套动作共用这一对模型。

~~~powershell
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\motion2 .\kon02.blend -Height 143 -Song s02kon
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\motion2 .\kon03.blend -Height 143 -Song s03kon
.\MillionDance-Blender-v2\Export-Blender.cmd .\pack\motion2 .\kon.blend -Height 143 -ModelOnly
~~~

对非 160 cm 的角色，会根据镜头目标高度和景别估算竖直位置补偿。选中 MLTD Camera，在对象约束中将 Height Correction 的影响设为 0 即可查看原镜头。039kon 的辫子和及膝裙有单独的跟随规则，发饰使用头发的绑定姿势对齐。手臂靠近身体时仍可能穿过辫子。表情表未收录 s02kon 的 8、18 和 s03kon 的 8、4、6，缺失段落沿用默认表情。

| 参数 | 用途 |
| --- | --- |
| -Height 160 | 身高用厘米表示，默认 160 |
| -Song s02kon | 匹配 `dan_s02kon_01.imo.unity3d`、`scrobj_s02kon.unity3d` 和可选的 `cam_s02kon.imo.unity3d`。两位舞蹈编号由 -MotionNumber 决定。非标准文件名请显式指定路径 |
| -Blender "D:\Apps\Blender\blender.exe" | 指定 Blender，默认优先找 Program Files 下的 Blender 4.5 |
| -ModelOnly | 忽略动作和镜头，只导出可编辑模型 |
| -Raw | 跳过额外生成的头发和裙摆跟随，保留镜头身高补偿 |
| -MotionNumber 1 -FormationNumber 1 | 指定舞蹈编号和站位，默认都是 1。本组是单人普通段落 |
| -Body、-Head、-Dance、-Scenario、-Camera | 有多个同类型文件时指定具体路径。相对路径从终端当前目录计算 |
| -KeepIntermediate | 保留临时目录，终端会显示它的路径。里面有 PMX、贴图和可用的 VMD、相机 JSON |
| -Force | 显式允许替换同名输出。请先确认没有要保留的 Blender 修改 |

每个输入目录默认匹配一组 cb_ 身体和 ch_ 头部。dan_ 舞蹈需要配套的 scrobj_ 脚本，后者还负责站位、表情和口型。cam_ 可选。文件后缀均为 .unity3d，支持 .imo.unity3d。输出目录可带空格，用英文双引号括起路径即可。

## 导出细节及范围

- 以 051tmg 和 s03tmg 为例，舞蹈按 30 fps 导出，骨骼有 4399 帧。原相机按 60 Hz 采样，转换成 4400 帧、65 个镜头，末帧沿用最后一个角色姿势。相机保留原始位置、目标、倾斜和焦距。相机横向传感器宽度按该组焦距推算为 40.64 mm。只转换普通单人段落，没有添加特殊演出分支。
- 角色含 197 根骨骼，59 条角色动作轨道，另加 20 条裙摆和 3 条后发轨道。38 个形态键不计 Basis，其中 32 条有表情或口型曲线。材质将眼睛和头发的高光合入本体，避免眨眼后出现浮空高光。颜色和明暗是 Blender 中的近似呈现。
- 头发和裙摆使用根据身体动作算出的普通关键帧，跳转时间轴无需物理预热。它们不会在你重新摆姿势后自动模拟碰撞。其他发型和裙子只有骨骼结构匹配时才会生成跟随。手臂贴近头发或大幅度抬腿时仍可能穿模。可用前述形态键修正，也可以编辑 Rig 下的 Hair 和 Skirt 骨骼集合。
- 当前脚本会从横版或竖版场景补读口型。上游表情表缺少编号 8，对应片段回退到默认表情。58、59 两个口型控制码按过渡处理，不额外激活元音。表情表位于 bin\Resources\facial_expr.json。
- 已在 Windows 和 Blender 4.5.5 LTS 验证。脚本使用 Blender 4.5 的动画槽 API。遇到缺少映射或陌生的包结构，请保留终端日志。运行时不需要连接网络。

## 开发和验证

Export-Blender.ps1 调用 32 位 Windows PowerShell 执行 extract.ps1，使用修复过的 MillionDance 读取模型和动作。随后后台启动 Blender 执行 export_blend.py。其余 Python 源码和脚本可直接阅读。打包时使用的上游源码为 [MLTDTools e2ba4cc](https://github.com/OpenMLTD/MLTDTools/tree/e2ba4ccf839b687bdb3084728dd1c1d8d6062e37)。

本分支已包含修改。仅当使用上述上游提交的干净源码时，才需要应用发布包中的补丁。用 Visual Studio MSBuild 和 .NET Framework 4.7.2 目标包重新构建。示例假设仓库与发布目录并排放置，在仓库根目录执行。

~~~powershell
git apply ..\MillionDance-Blender-v2\Source\milliondance-blender.patch
& ..\MillionDance-Blender-v2\Source\build_milliondance_physics.ps1 -SourceRoot . -ReleaseDir ..\MillionDance-Blender-v2\bin -OutputDir ..\rebuilt
~~~

构建会复用 bin 中已经修复的 Unity 读取 DLL。要重建 DLL，参见 Source\MillionDance-Unity2021.md。可向 Export-Blender.cmd 传 -Bin 指定重建后的二进制目录。

在执行第一次导出命令的目录中运行以下检查，替换文件名和实际身高。仅对 051tmg 与 s03tmg 的 160 cm 默认导出结果追加 `--s03tmg`，可逐帧检查动画、眼睑与唇形权重，以及选定裙外层和腿部的三角面相交情况。

~~~powershell
& 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe' -b --factory-startup .\my_dance.blend --python-exit-code 1 -P .\MillionDance-Blender-v2\verify_blend.py -- 160
~~~

对刚导出的 043nor / s03nor 工程，改用上述命令中的文件名 `043nor_164cm_s03nor.blend` 和参数 `-- 164 --s03nor`，检查初始构图、动画轨道、几何、口型、眼睑和相机。
