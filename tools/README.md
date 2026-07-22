# 可追踪工具

本目录只提交源码和小型配置。游戏副本、下载的上游仓库、构建目录和工具安装保留在被忽略的
`work/`；解包样本、报告和生成结果统一放在被忽略的 `output/endfield/`。

## 稳定或已验证

- `Il2CppRuntimeProbe/`：直接枚举 IL2CPP metadata，并调用 XXE1 运行时；`--decrypt` 样本已经和
  Python ChaCha20 实现交叉验证。
- `../scripts/endfield_vfs.py`：带单元测试的 VFS v4 解析/解密工具。
- `../scripts/list_vfs_entries.py`：只读 BLC 索引，按路径和大小选择 Bundle/动画候选，不读取 CHK payload。
- `../scripts/find_vfs_bundle_strings.py`：在 CHK 中搜索字符串并按 BLC offset 精确映射回逻辑 Bundle 记录。
- `../scripts/extract_vfs_files.py`：按逻辑路径/显式 basename 精确提取 VFS 文件，并校验解密后 MD5；支持
  `--all-groups --require-all` 一次遍历全部 VFS group，并在任一请求未命中时失败。
- `../scripts/endfield_manifest.py` 与 `../scripts/query_endfield_manifest.py`：严格解析 Brotli 解压后的
  `manifest.hgmmap` 头部、三个索引段、固定 0x30 字节 Bundle 表和共享 RefValue 数据，按精确 Bundle 名输出
  传递依赖/直接依赖/反向直接依赖 JSON，以及可直接交给 VFS 提取器的路径清单。
- `../scripts/extract_endfield_manifest_closure.ps1`：把 ManifestProbe 解压、Bundle 依赖查询和全部 VFS group 精确
  提取收成单一入口，默认使用传递依赖并强制全部请求命中。
- `../scripts/select_vfs_string_hit_candidates.py`：把字符串命中 JSON 按逻辑路径稳定去重，输出可直接交给
  `extract_vfs_files.py` 的精确路径清单和候选计数/体积报告。
- `../scripts/probe_inner_bundle.py`：对自定义内层 `.ab` 输出签名、CAB 和资源字符串报告。
- `../scripts/manifest_strings.py`：提取 Brotli manifest 的字符串和路径证据。
- `../scripts/pe_exports.py`：无第三方依赖的 PE 导出表解析器。
- `../scripts/unity_icall_table.py`：从标记字符串定位 Unity internal-call 名称/函数表；已用合成 PE 和
  当前 `UnityPlayer.dll` 验证。
- `../scripts/prepare_runtime_copy.ps1`：把运行时外壳复制到 `work/`，并创建只读
  `Endfield_Data` 目录联接，不写入原始安装。
- `../scripts/prepare_ruri_typetree.ps1`：转换 EndField TypeTree，检查四个 AssemblyDumper 前置工件，
  运行锁定版本的 Ruri AssemblyDumper，并部署 `Ruri.SourceGenerated.dll`。
- `../scripts/prepare_studiodev.ps1`：校验仓库根目录 `StudioDev-main.zip` 的已知 SHA-256，解压到
  `work/upstream/StudioDev/` 并构建 net8.0 CLI。
- `../scripts/run_studiodev_endfield.ps1`：固定选择 `ArknightsEndfield`，用于导出已经恢复为标准
  UnityFS/SerializedFile 的终末地 `AnimationClip`；对当前缺少 UnityFS 头/块表的 VFS 切片会先给出警告。
- `../scripts/prepare_animestudio_endfield.ps1`：锁定 `EIHRTeam/AnimeStudio` 提交
  `1fbe5a570976d1f05db514993b4e1697e43cfa5d` 和本机 Ruri `3c7b4292dba07fe98b965cb02577e3b06c97bfeb`，
  顺序应用 `patches/animestudio-endfield-acl.patch`、`patches/animestudio-endfield-paths.patch` 与
  `patches/animestudio-endfield-shader-metadata.patch`，构建支持终末地 `0xac11ac11` ACL、跨 Bundle 路径哈希回填，
  以及保留 HGRP Shader 元数据并明确标记未完成 GPU 尾段的 net10 CLI。
- `../scripts/export_endfield_animations.ps1`：对当前 VFS 解出的 `.ab` 直接导出 `AnimationClip`；
  自动校验曲线数、路径数、关键帧数、未解析 `path_<hash>` 和 NaN/Infinity。默认发现未解析路径即失败，
  需要保留中间结果时显式使用 `-AllowUnknownPaths`。
- `EndfieldAnimationExporter/` 与 `../scripts/export_endfield_character.ps1`：把一组候选 Bundle 一次性装入同一个
  `AssetsManager`，让 Avatar、Animator 和层级依赖参与路径哈希还原，再按角色 token 导出 `.anim` 和 JSON 报告。
  正式工作区会把 animation/hierarchy、model closure 和 runtime character closure 一起加载，并按 Bundle basename 去重；
  Profile 的 `clip_exclude_regex` 会在导出前排除 EffectAnimation，同时把名称、PathID 和来源写入报告；
  逐 Bundle 调用普通 CLI 会清空对象图，不能用于最终角色动画导出。
- `EndfieldComponentInventory/` 与 `../scripts/inventory_endfield_components.ps1`：按宿主 GameObject 正则筛选
  MonoBehaviour，导出终末地 TypeTree 字段、源 Bundle、推断组件类型和同 CAB 的 PPtr 对象名；即使公共 MonoScript
  Bundle 未加载，也能恢复 MC1 cloth/collider 实例。
- `EndfieldAnimationGraph/` 与 `../scripts/audit_endfield_animation_graph.ps1`：以 `CAB:PathID` 建立 AnimationClip、
  AnimatorController、Animator、AssetBundle 容器和 MonoBehaviour 的跨 Bundle 引用图；从角色 clip 反向遍历
  AnimationPlayableAsset、Track、Timeline/业务资产直到闭包稳定，并把未解析外部 PPtr 单独计数。v4 报告在图遍历前应用
  与导出器相同的特效排除规则，同时保留全局与角色名称范围内的 unresolved 计数，避免把同一候选集中的场景 Animator
  噪声或 EffectAnimation 依赖误报成角色缺失。
- `EndfieldRootMotionAudit/` 与 `../scripts/audit_endfield_root_motion.ps1`：把 `RootMotionBufferData` 作为标量 ACL
  逐帧解码，同时保留原始 `.acl`；用 RootPos/Rot/Scale 索引恢复 generic root 子轨，再用 `m_IndexArray` 连续前缀
  恢复 Motion/Root/左右脚 humanoid 通道。正式审计与动画导出共享 animation/model/runtime 三类去重输入；组合维数必须与
  ACL/序列化轨数同时一致，否则才退回 raw-only。v3 审计与角色导出共享特效排除规则和排除清单。
- `EndfieldCabIndex/` 与 `../scripts/index_endfield_cabs.ps1`：把一批 `.ab` 装入同一个 AnimeStudio
  `AssetsManager`，输出每个物理 Bundle 的真实 SerializedFile CAB 名、对象数和外部 CAB 引用；用于把 VFS
  字符串候选从“引用者”与“目标资产承载包”中区分出来。
- `../scripts/select_endfield_runtime_owner_bundles.py` 与 `../scripts/map_endfield_external_bundle_refs.py`：从基础动画图选择
  角色范围内 unresolved PPtr 的引用者 Bundle，以它们为 `manifest.hgmmap` 闭包种子；闭包完成后再用真实 CAB 索引核对
  引用目标，不把明文 CAB 字符串出现位置当成目标 Bundle。
- `EndfieldShaderProbe/` 与 `../scripts/probe_endfield_shaders.ps1`：按原始 class 48 `ObjectInfo` 重放 Shader，记录
  CAB/PathID、对象 SHA-256、失败相对偏移、异常、Shader 名称和属性数；包装器要求正常 `AssetsManager` 与独立重放
  都能恢复名称/属性。当前 Endfield 补丁只把 GPU 平台二进制尾段失败降级为可审计 `metadata_only`，不冒充完整反编译。
- `EndfieldModelExporter/` 与 `../scripts/export_endfield_model.ps1`：跨 Bundle 查找精确 GameObject 根，优先走
  Animator/Avatar 优化层级，Avatar 未闭合时显式退回直接 Transform 层级；按顶点数选择候选并导出带 skin、
  blend shape、全节点和 PNG 贴图的 FBX，同时写出渲染器 Mesh/Material PPtr、缺失 CAB、`materials.json` 及
  `material_properties.json`。v2 还会审计闭包内全部 Avatar，避开 Animator 可能引用的空 `genericAvatar`，按有效
  HumanBone/骨架/Axes/TOS 完整度选择候选并写出最小 `avatar_retarget.json`，供 Blender 重建 Humanoid muscle。
  材质报告保留 Unity `m_TexEnvs` 原始槽名、纹理 PPtr/解析路径、scale/offset、全部
  int/float/color、Shader PPtr、HGRP Shader 名称/属性契约和 metadata-only 尾段状态；主报告另行统计
  Material -> Texture/Shader 的深层引用解析状态及完整/metadata-only Shader 数。
  导出器支持多个 Bundle 目录并按 basename 去重，使 Profile 声明的附件 manifest 闭包可以独立物化为 FBX/Blend。
- `../scripts/extract_endfield_model_materialized.ps1`：模型与贴图的正式交付入口。依次调用低层模型导出器和 Blender 5.1
  材质接入器，把 FBX、全部 PNG、`material_properties.json`、贴好 Base Color 的最终 `.blend`、验证报告和统一
  `endfield-model-materialized-flow-v1` 报告放在同一输出目录。流程要求每个实际 FBX 材质都命中审计定义、所有材质槽均已
  分配、所有已选底图文件存在，并重新打开保存后的 `.blend` 核对材质数和图片节点使用点，避免把内存中接线误报为最终产物。
- `../scripts/extract_endfield_character_workspace.ps1`：按需角色工作区的正式入口。读取
  `../profiles/endfield/characters/*.json`，从角色 token 发现候选动画/层级 Bundle，用 Profile 固化的模型种子走
  `manifest.hgmmap` 传递闭包，然后在同一个工作区生成材质化模型、角色 `.anim`、RootMotion sidecar、Animator/Timeline
  引用图和 TypeTree 组件报告。`A_fx_*`/`P_*` EffectAnimation 只进入排除审计，不会写入角色 `.anim`、RootMotion、
  运行时闭包或 Blender Action 列表。运行时阶段保存闭包前图、引用者种子、外部 Bundle/CAB 映射和闭包后图；只有角色范围的
  unresolved 清零才满足工作区契约，全局噪声仍原样保留。默认只生成一个模型 `.blend`；只有传入 `-AnimationName` 才为该动作生成组合 `.blend`，不把
  全角色动作一次性烘焙成海量 Blender 文件。`-PlanOnly` 不要求游戏目录存在，只写 `extraction_plan.json`，不会扫描 VFS
  或创建工作区目录树。
- `../profiles/endfield/characters/`：版本锁定的角色选择描述。Profile 记录 build ID、VFS group、模型根/PathID、Manifest
  种子、已验证补充 Bundle，以及附件根/PathID/Bundle 种子/动作前缀；它是可审计的角色入口，不把全局 VFS 候选硬编码进
  Blender 插件。工作区会为每个附件生成独立 manifest 闭包和材质化模型。
- `../blender_addons/endfield_character_workspace/`：最小 Blender 4.4+ 插件。打开工作区的材质化模型后，通过 Sidebar 的
  `Endfield` 面板按 Body/Secondary/Attachment 类别和名称筛选并加载单条角色动画，同时显示被排除的 EffectAnimation 数、runtime closure、
  Timeline、MC1 cloth/collider 和 LookAtIK 摘要；它复用 RuriRipperImporter 的磁盘快路径和骨架路径匹配门禁，拒绝外部骨架或
  float-only 片段强行套到主体模型。主体 Humanoid Clip 必须成功加载工作区 Avatar sidecar 才能构建 Action，避免只播放辅助
  Transform 骨而静默丢失主体 muscle；材质化 FBX 的祖先后缀与 `Root/` 路径别名会同时参与实际 FCurve 写入。当前支持主骨、
  Humanoid muscle 和基础 twist/helper 骨；IK/LookAt 控制器、MC1 动力学和 Timeline 编排不做复原。含这些通道的动作仍可导入，
  下拉项和详情显示 `Partial`，未知辅助骨保留原名但不猜测语义。
  Profile 动作前缀命中附件时，`Open Target` 自动打开对应附件 Blend；否则打开主体模型。
  `../scripts/validate_endfield_workspace_addon.ps1` 提供无头注册回归。
  该验证器也可传入 `-WorkspacePath` 与 `-AnimationName`，实际打开工作区模型并构建一个 Action；成功报告记录 Blender 版本、
  骨架数、Action/Fcurve 数、帧范围、路径匹配状态及实际写入的 Avatar HumanBone 数；空 Action 会直接失败。
- `../validation/EndfieldAnimationValidator/` 与 `../scripts/validate_endfield_unity_import.ps1`：用真实 Unity Editor
  批处理导入代表性 `.anim`，枚举组件级绑定和全部 key，审计未知路径与非有限值；样本、Library、Packages 和日志不提交。
- `../validation/BlenderAnimationValidator/validate_endfield_animations.py` 与
  `../scripts/validate_endfield_blender_import.ps1`：在 Blender 5.1 内直接调用 RuriRipperImporter 的磁盘 `.anim`
  快路径，核对通道/key 数及数值有限性；不加载 Avatar 时只证明曲线数据面，不冒充最终 humanoid 重定向结果。
- `../validation/BlenderAnimationValidator/validate_endfield_retarget.py` 与
  `../scripts/validate_endfield_blender_retarget.ps1`：把当前 `.anim` 应用到外部现成 FBX，显式修复
  `Root/<祖先骨链>` 锚点，比较 0 帧/中间帧并保存 `.blend`；报告会列出旧模型缺少的目标骨和未测试的 Avatar/shape-key 面。
  可选读取 `materials.json` 或 `material_properties.json`，生成同时含审计预览材质与 Action 的组合 `.blend`。
- `../validation/BlenderModelValidator/validate_endfield_model.py` 与
  `../scripts/validate_endfield_blender_model.ps1`：在 Blender 5.1 的空场景中实际导入当前 FBX，核对网格、顶点、
  面、UV、骨架、骨骼、shape key、材质、图像和有限包围盒，并保存可复查 `.blend`。旧 `materials.json` 继续使用
  文件名启发式；`material_properties.json` v2 只按精确 `_BaseMap` 接 Base Color，并把 FBX 自带节点树重建为
  Output + Principled + 可选 Base Texture。Normal/PBR/Emission/SDF/NPR/VFX 均不做近似实现，其他贴图只保留在
  导出目录和 JSON 审计中。v2 报告仍把 HGRP Shader 名称、metadata-only 标志、尾段失败偏移和对象大小写入
  Blender 材质自定义属性；包装器要求节点类型只有 `OUTPUT_MATERIAL`、`BSDF_PRINCIPLED`、`TEX_IMAGE`。
- `../scripts/audit_blender_material_project.py` 与 `../scripts/audit_gooblender_reference.ps1`：用匹配的 Goo Engine
  runtime 只读审计参考 `.blend`，逐个导出 packed image 原始字节/SHA-256，并记录图片节点到目标 socket 的直接链接。
  同时通过本机 HoGLTF adapters 输出 Object Scene IR、重点材质 root-only Material Node IR 和 Compositor IR；Object
  Scene IR 只记录 Geometry Nodes modifier 与 mesh attribute 的存在，明确不导出或迁移参考工程的描边、方向输入和运行时
  hack。包装器以 UTF-8 复读全部 IR，强制校验 schema、重点材质名称和 `geometry_nodes_exported=false`。
- `../scripts/inventory_unity_animations.py`：从已有 Unity 工程或样本目录读取 `.anim` 的 `m_Name`，生成去重、重复名和
  来源路径清单。
- `../scripts/map_character_animation_bundles.py`：把角色字符串命中报告与旧样本动画名对照，按 UnityFS 共享前缀后的
  角色名后缀及 `animations/` 路径筛选当前版本候选 Bundle。
- `../scripts/compare_animation_names.py`：比较旧工程清单和当前导出报告，单独识别有基名证据的 `_1` 复制别名。
- `../scripts/audit_animation_paths.py`：快速审计全部 `.anim` 的未知路径、NaN/Infinity、IK、twist、脸骨、头发、尾部和布料路径覆盖；v2
  同时记录每类 marker 对应的动作文件，使 Blender 工作区能逐动作提示未复原能力，而不把部分支持误判为导入失败。

## 实验性工具

`runtime_injector/` 包含原生进程注入器和托管调用探针。当前受保护进程以 Win32 error 5 拒绝
`OpenProcess`，因此这里只保留可审计实验，不把它描述为已经成功的提取链路。
