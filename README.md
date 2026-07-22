# Endfield Character Workspace

Windows 上的《终末地》本机角色资源工作区与 Blender 动画预览/编辑流程。工具按版本锁定的角色 Profile，从本机游戏 VFS 中抽取所需 Bundle 及运行时引用闭包，生成一个可移动、可审计的 `workspace.json`；Blender 只按需打开模型和单条角色动作。

当前公开 Profile：`yvonne`，锁定游戏 build `20260711_22ed0593`。

## 开始

需要 Windows 10/11、Git、.NET 10 SDK、Python 3，以及 Blender 4.4 或更高版本。当前真实回归使用 Blender 5.1。

先保存本机路径。配置写入被 Git 忽略的 `work/endfield-user-config.json`：

```powershell
.\endfield.ps1 configure `
  -GameRoot "E:\path\to\Endfield Game" `
  -BlenderPath "D:\path\to\blender.exe"
```

安装并校验锁定版本的 AnimeStudio、Ruri 依赖和 Blender importer，然后检查环境：

```powershell
.\endfield.ps1 setup
.\endfield.ps1 doctor
```

生成角色工作区：

```powershell
.\endfield.ps1 extract -Character yvonne
```

首次完整抽取可能需要较长时间。再次执行同一命令会安全续跑现有工作区，不会批量生成数百个动作 `.blend`。

抽取完成后直接打开 Blender：

```powershell
.\endfield.ps1 open -Character yvonne
```

也可以打开独立的 Dear ImGui 工作区中心：

```powershell
.\endfield.ps1 ui -Workspace "D:\path\to\workspace.json"
```

它提供类似 GBFR_modtools 的左侧 Profile/工作区树、动作筛选表、运行时闭包状态、Timeline/MC1/IK 未复原提示、提取控制台和 Blender 快捷入口。ImGui 工具只管理工作区，不把游戏资源复制到仓库，也不替 Blender 承担最终编辑职责。

也可以直接双击仓库根目录的 `open_endfield_workspace.bat`。把 `workspace.json` 或工作区目录拖到这个 bat 上，会直接打开指定工作区；不带参数时打开最近一次找到的工作区。

也可以在抽取结束后自动打开：

```powershell
.\endfield.ps1 extract -Character yvonne -OpenAfter
```

## Blender

快速打开命令会载入角色工作副本并注册本次会话所需的 Endfield 面板。进入 `3D Viewport > Sidebar > Endfield`：

1. 按 `Body / Secondary / Attachment` 和名称筛选动作。
2. 选择动作；附件动作先点 `Open Target` 切换到对应附件工作副本。
3. 点 `Load Selected Animation`，Action 会应用到当前骨架并进入可编辑状态。
4. 在 Dope Sheet、Action Editor 或 Graph Editor 中查看和修改关键帧，然后正常保存 `.blend`。

首次打开会在工作区的 `blender/` 下建立主体或附件工作副本。后续抽取只更新 `assets/` 基线，不覆盖已经保存的 Blender 编辑。

需要永久安装插件时生成安装包：

```powershell
.\endfield.ps1 addon
```

在 Blender 的 `Edit > Preferences > Add-ons > Install from Disk` 选择 `dist/endfield-character-workspace.zip`。安装包内含锁定版本的 importer，工作区移动到仓库外仍能加载动作。

## 支持边界

- 角色 Action：主骨、Humanoid muscle、基础 twist/helper 骨。
- `Partial`：源动作含 IK/LookAt 通道，但 Blender Action 仍可预览和编辑已恢复的角色骨动画。
- 未复原：IK 控制器、LookAt solver、MC1 动力学和 Timeline 编排。
- EffectAnimation：`A_fx_*` 与 `P_*` 仅进入排除审计，不进入角色动作列表。
- 材质：连接已审计的 BaseMap；不复制 Goo/GN/描边或 HGRP NPR hack。

完整流程、工作区目录和排错见 [角色工作区与 Blender](docs/角色工作区与Blender.md)。内部格式证据与研究工具见 [tools/README.md](tools/README.md)。

## 安全

流程只读访问游戏安装，输出写入独立工作区。请仅处理你有权访问的本机资源，不要分发游戏原始资产。
