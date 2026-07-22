# 角色工作区与 Blender

本文从一个干净仓库开始，覆盖本机配置、工具准备、角色工作区生成、Blender 预览编辑和常见错误。底层 VFS、Bundle、TypeTree 和运行时图工具不是用户入口；日常操作统一从根目录 `endfield.ps1` 开始。

## 1. 本机配置

```powershell
.\endfield.ps1 configure `
  -GameRoot "E:\Games\Endfield Game" `
  -BlenderPath "D:\Blender\blender.exe" `
  -WorkspaceRoot "D:\EndfieldWorkspaces"
```

`-WorkspaceRoot` 可省略，默认使用仓库内被 Git 忽略的 `output/endfield/builds`。Python 通常从 `py -3` 自动发现；无法发现时增加 `-PythonPath "C:\path\python.exe"`。

配置文件位于 `work/endfield-user-config.json`，只保存本机路径，不应提交。也可使用环境变量 `ENDFIELD_GAME_ROOT`、`BLENDER_PATH` 和 `ENDFIELD_PYTHON`。

## 2. 准备工具

```powershell
.\endfield.ps1 setup
```

该命令完成以下操作：

- 下载并校验锁定提交的 AnimeStudio 源码归档。
- 克隆锁定提交的 `Ruri.RipperHook` 与 `RuriRipperImporter`。
- 应用仓库内 Endfield ACL、路径和 Shader metadata 补丁。
- 构建所需 .NET 工具。
- 生成包含 importer 的 `dist/endfield-character-workspace.zip`。

随后运行：

```powershell
.\endfield.ps1 doctor
```

所有项目均为 `[OK]` 后再抽取。`doctor` 不读取 VFS payload，也不修改游戏目录。

## 3. 生成工作区

先查看计划，不扫描或抽取游戏资源：

```powershell
.\endfield.ps1 extract -Character yvonne -PlanOnly
```

执行完整流程：

```powershell
.\endfield.ps1 extract -Character yvonne
```

指定独立输出目录：

```powershell
.\endfield.ps1 extract -Character yvonne -Workspace "D:\MyWorkspaces\yvonne-test"
```

目录已存在时，入口自动使用 Resume 模式，复用通过 schema、build ID 和输入集合门禁的阶段；不符合门禁的阶段会重建。不会删除工作区或覆盖 `blender/` 下的用户工作副本。

## 4. 工作区结构

```text
<workspace>/
  workspace.json
  manifest.md
  source/
    character_profile.json
    manifest/
    bundles/
  assets/
    model/
    attachments/
    animations/
    root_motion/
  reports/
  blender/
    body.blend
    attachment_<id>.blend
```

- `workspace.json`：Blender 和其他消费端的唯一正式入口，路径均相对工作区解析。
- `source/`：抽取闭包和 Profile 快照，用于审计与复现，不在 Blender 中编辑。
- `assets/`：材质化模型、贴图、Avatar、`.anim`、RootMotion sidecar 和附件基线。
- `reports/`：每阶段输入、来源、计数、引用闭包与验证结果。
- `blender/`：首次打开时创建的用户工作副本；正常 Blender 保存只写这里。

整个目录可以移动。永久安装版插件内置 importer，不依赖原仓库的 `work/upstream`。

## 5. 在 Blender 中查看和编辑

### 独立 ImGui 工作区中心

如果需要先浏览 Profile、检查闭包状态或选择动作，再进入 Blender，可运行：

```powershell
.\endfield.ps1 ui -Workspace "D:\MyWorkspaces\yvonne-test\workspace.json"
```

该窗口采用 Dear ImGui/OpenTK，布局参考 GBFR_modtools：左侧是 Profile 和当前工作区，中央是动作库和筛选器，摘要区明确显示外部引用、Timeline、MC1、IK/LookAt 的状态，底部保留提取命令输出。它只加载 `workspace.json` 与报告，点击 `Open Blender` 才把编辑工作交给 Blender 插件。

也可以直接双击根目录的 `open_endfield_workspace.bat`；将 `workspace.json` 或工作区目录拖到该文件上，会跳过文件选择并打开指定工作区。

### 从命令打开

```powershell
.\endfield.ps1 open -Workspace "D:\MyWorkspaces\yvonne-test\workspace.json"
```

Blender 打开 `blender/body.blend`，并把工作区路径写入当前 Scene。

### 从已安装插件打开

1. 运行 `.\endfield.ps1 addon`。
2. 在 Blender 中安装 `dist/endfield-character-workspace.zip`。
3. 打开 `3D Viewport > Sidebar > Endfield`。
4. 点 `Open Workspace` 选择 `workspace.json`；右侧回退图标可再次打开最近工作区。

### 加载动作

1. `Target` 选择 Body、Secondary 或 Attachment。
2. `Filter` 输入动作名片段，例如 `battle_skill`。
3. `Animation` 选择目标动作。
4. 若目标是附件，先点 `Open Target`。
5. 点 `Load Selected Animation`。

插件会选择并激活目标 Armature，设置时间范围，并把 Action 分配给骨架。之后可以直接切换 Pose Mode、Dope Sheet、Action Editor 或 Graph Editor。

动作下拉项中的 `Partial` 不是导入失败。它表示源片段含当前未复原的 IK/LookAt 通道；主骨、Humanoid 和 twist/helper 曲线仍会生成。面板会逐项列出未复原能力。

## 6. 保存和更新

主体工作副本为 `blender/body.blend`，附件工作副本为 `blender/attachment_<id>.blend`。再次 `extract` 不会覆盖它们。

如果确实要从最新 `assets/` 基线重新开始，先自行备份或改名现有工作副本，再删除对应 `blender/*.blend`；下次打开会重新创建。不要把唯一编辑成果只保存在 `assets/model/model_materialized.blend`。

## 7. 常见错误

### `Setup is incomplete`

运行 `.\endfield.ps1 doctor` 查看缺少的具体项目。路径问题使用 `configure` 修复，工具问题使用 `setup` 修复。

### `Character profile build ... does not match installed build ...`

Profile 严格锁定游戏版本。不要忽略该错误继续导出；需要为当前 build 重新验证并提交角色 Profile。

### `RuriRipperImporter was not found`

源码会话运行 `.\endfield.ps1 setup`。永久安装插件则重新运行 `.\endfield.ps1 addon` 并安装新生成的 zip。

### 动作显示 `Partial`

这是已知支持状态。IK/LookAt 不会写入 Action，但角色骨、Humanoid 和基础 twist/helper 骨仍可编辑。只有空 Action、Avatar 缺失、非有限值或明显错误骨架才会被拒绝。

### 附件动作套到了主体

选择动作后查看面板中的 Target，先点 `Open Target` 打开附件工作副本，再加载动作。Profile 中的附件前缀决定路由；不要强行绕过骨架匹配门禁。
