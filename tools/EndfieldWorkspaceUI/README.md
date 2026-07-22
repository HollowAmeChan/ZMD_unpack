# Endfield Workspace UI

这是提取器侧的 Dear ImGui 工作区中心，参考 GBFR_modtools 的工作区/资源浏览模式。它读取 `workspace.json` 和报告，不直接解析游戏资源，也不替代 Blender 的模型和动作编辑。

开发运行：

```powershell
dotnet run --project tools/EndfieldWorkspaceUI/EndfieldWorkspaceUI.csproj -- `
  --repo-root . `
  --workspace output/endfield/builds/20260711_22ed0593/character_workspaces/yvonne_v1/workspace.json
```

无窗口数据回归：

```powershell
dotnet run --project tools/EndfieldWorkspaceUI/EndfieldWorkspaceUI.csproj -- `
  --dump-workspace `
  --workspace <workspace.json>
```

OpenTK/ImGui 渲染控制器在开发构建时链接锁定的 `Ruri.RipperHook/FModel` 实现；发布包只包含自包含的 `EndfieldWorkspaceUI.exe` 和运行时依赖，不携带上游源码或 Git 元数据。
