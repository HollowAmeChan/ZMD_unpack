using System.Diagnostics;
using System.IO;
using System.Numerics;
using System.Text.Json;
using System.Windows.Forms;
using EndfieldWorkspaceUI;
using FModel.Framework;
using ImGuiNET;
using OpenTK.Graphics.OpenGL4;
using OpenTK.Windowing.Common;
using OpenTK.Windowing.Desktop;
using OpenTK.Windowing.Common.Input;
using OpenTKColor4 = OpenTK.Mathematics.Color4;
using OpenTKVector2i = OpenTK.Mathematics.Vector2i;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        var options = UiOptions.Parse(args);
        if (options.DumpWorkspace)
        {
            if (string.IsNullOrWhiteSpace(options.WorkspacePath)) throw new ArgumentException("--dump-workspace requires --workspace <workspace.json>");
            var snapshot = WorkspaceSnapshot.Load(options.WorkspacePath);
            Console.WriteLine(JsonSerializer.Serialize(snapshot, new JsonSerializerOptions { WriteIndented = true }));
            return;
        }
        using var window = new WorkspaceWindow(options);
        window.Run();
    }
}

internal sealed record UiOptions(string RepoRoot, string? WorkspacePath, bool DumpWorkspace)
{
    public static UiOptions Parse(string[] args)
    {
        var repo = Directory.GetCurrentDirectory();
        string? workspace = null;
        var dumpWorkspace = false;
        for (var i = 0; i < args.Length; i++)
        {
            if (args[i] == "--repo-root" && i + 1 < args.Length) repo = Path.GetFullPath(args[++i]);
            else if (args[i] == "--workspace" && i + 1 < args.Length) workspace = Path.GetFullPath(args[++i]);
            else if (args[i] == "--dump-workspace") dumpWorkspace = true;
        }
        return new UiOptions(repo, workspace, dumpWorkspace);
    }
}

internal sealed class WorkspaceWindow : GameWindow
{
    private readonly UiOptions _options;
    private readonly WorkspaceUi _ui;
    private ImGuiController? _controller;

    public WorkspaceWindow(UiOptions options)
        : base(
            new GameWindowSettings { UpdateFrequency = 60 },
            new NativeWindowSettings
            {
                Title = "Endfield Character Workspaces",
                ClientSize = new OpenTKVector2i(1440, 900),
                APIVersion = new Version(3, 3),
                Profile = ContextProfile.Core,
                Flags = ContextFlags.ForwardCompatible
            })
    {
        _options = options;
        _ui = new WorkspaceUi(options);
    }

    protected override void OnLoad()
    {
        base.OnLoad();
        GL.ClearColor(new OpenTKColor4(0.055f, 0.065f, 0.08f, 1f));
        GL.Enable(EnableCap.Blend);
        GL.BlendFunc(BlendingFactor.SrcAlpha, BlendingFactor.OneMinusSrcAlpha);
        _controller = new ImGuiController(ClientSize.X, ClientSize.Y);
        _ui.LoadInitialWorkspace();
    }

    protected override void OnUpdateFrame(FrameEventArgs args)
    {
        base.OnUpdateFrame(args);
        if (_controller is null || !IsFocused) return;
        _controller.Update(this, (float)args.Time);
    }

    protected override void OnRenderFrame(FrameEventArgs args)
    {
        base.OnRenderFrame(args);
        if (_controller is null) return;
        GL.Clear(ClearBufferMask.ColorBufferBit);
        _ui.Draw();
        _controller.Render();
        SwapBuffers();
    }

    protected override void OnResize(ResizeEventArgs e)
    {
        base.OnResize(e);
        GL.Viewport(0, 0, e.Width, e.Height);
        _controller?.WindowResized(e.Width, e.Height);
    }

    protected override void OnTextInput(TextInputEventArgs e)
    {
        base.OnTextInput(e);
        // The reused FModel controller keeps this helper internal; reflection
        // preserves text input without maintaining a fork of its renderer.
        _controller?.GetType().GetMethod("PressChar", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)?.Invoke(_controller, [(char)e.Unicode]);
    }
}

namespace EndfieldWorkspaceUI
{

internal sealed class WorkspaceUi
{
    private readonly UiOptions _options;
    private readonly List<string> _log = [];
    private readonly List<ProfileEntry> _profiles = [];
    private readonly List<ActionEntry> _actions = [];
    private WorkspaceSnapshot? _workspace;
    private string _filter = string.Empty;
    private int _selectedProfile;
    private int _selectedAction;
    private bool _showOnlyPartial;
    private string? _processStatus;

    public WorkspaceUi(UiOptions options) => _options = options;

    public void LoadInitialWorkspace()
    {
        LoadProfiles();
        if (!string.IsNullOrWhiteSpace(_options.WorkspacePath)) LoadWorkspace(_options.WorkspacePath!);
        else
        {
            var candidate = Directory.Exists(Path.Combine(_options.RepoRoot, "output"))
                ? Directory.GetFiles(Path.Combine(_options.RepoRoot, "output"), "workspace.json", SearchOption.AllDirectories)
                    .OrderByDescending(File.GetLastWriteTimeUtc).FirstOrDefault()
                : null;
            if (candidate is not null) LoadWorkspace(candidate);
        }
    }

    public void Draw()
    {
        DrawMenuBar();
        ImGui.SetNextWindowPos(new Vector2(0, 20), ImGuiCond.Always);
        ImGui.SetNextWindowSize(new Vector2(1440, 880), ImGuiCond.Always);
        ImGui.Begin("Endfield Workspace Hub", ImGuiWindowFlags.NoMove | ImGuiWindowFlags.NoResize | ImGuiWindowFlags.NoCollapse | ImGuiWindowFlags.NoTitleBar);
        DrawSidebar();
        ImGui.SameLine();
        ImGui.BeginChild("main", new Vector2(0, 0), ImGuiChildFlags.None);
        DrawToolbar();
        DrawOverview();
        DrawActions();
        DrawLog();
        ImGui.EndChild();
        ImGui.End();
    }

    private void DrawMenuBar()
    {
        if (!ImGui.BeginMainMenuBar()) return;
        if (ImGui.BeginMenu("Workspace"))
        {
            if (ImGui.MenuItem("Open workspace...")) BrowseWorkspace();
            if (ImGui.MenuItem("Refresh")) RefreshWorkspace();
            if (ImGui.MenuItem("Quit")) Environment.Exit(0);
            ImGui.EndMenu();
        }
        if (ImGui.BeginMenu("Actions"))
        {
            if (ImGui.MenuItem("Plan selected profile")) RunCommand("extract", "-Character", SelectedProfileId(), "-PlanOnly");
            if (ImGui.MenuItem("Extract selected profile")) RunCommand("extract", "-Character", SelectedProfileId());
            if (ImGui.MenuItem("Open in Blender", null, false, _workspace is not null)) OpenBlender();
            ImGui.EndMenu();
        }
        ImGui.EndMainMenuBar();
    }

    private void DrawSidebar()
    {
        ImGui.BeginChild("profiles", new Vector2(270, 0), ImGuiChildFlags.Borders);
        ImGui.Text("CHARACTER PROFILES");
        ImGui.Separator();
        for (var i = 0; i < _profiles.Count; i++)
        {
            var profile = _profiles[i];
            if (ImGui.Selectable($"{profile.DisplayName}##profile{i}", _selectedProfile == i)) _selectedProfile = i;
            ImGui.PushStyleColor(ImGuiCol.Text, new Vector4(0.55f, 0.58f, 0.64f, 1f));
            ImGui.TextWrapped($"  {profile.BuildId}");
            ImGui.PopStyleColor();
        }
        ImGui.Spacing();
        ImGui.Text("WORKSPACE");
        ImGui.Separator();
        if (_workspace is null) ImGui.TextDisabled("No workspace loaded");
        else
        {
            ImGui.TextWrapped(_workspace.DisplayName);
            ImGui.TextDisabled(_workspace.Path);
            ImGui.Spacing();
            StatusBadge("CHARACTER RUNTIME", _workspace.CharacterUnresolved == 0 ? "RESOLVED" : $"{_workspace.CharacterUnresolved} UNRESOLVED", _workspace.CharacterUnresolved == 0);
            StatusBadge("ANIMATION", _workspace.AnimationCount > 0 ? $"{_workspace.AnimationCount} CLIPS" : "NONE", _workspace.AnimationCount > 0);
            StatusBadge("ATTACHMENTS", _workspace.AttachmentCount > 0 ? $"{_workspace.AttachmentCount} TARGETS" : "NONE", _workspace.AttachmentCount > 0);
        }
        ImGui.EndChild();
    }

    private void DrawToolbar()
    {
        if (ImGui.Button("Open Workspace")) BrowseWorkspace();
        ImGui.SameLine();
        if (ImGui.Button("Refresh")) RefreshWorkspace();
        ImGui.SameLine();
        if (ImGui.Button("Open Blender") && _workspace is not null) OpenBlender();
        ImGui.SameLine();
        ImGui.TextDisabled(_processStatus ?? "Ready");
        ImGui.Separator();
    }

    private void DrawOverview()
    {
        ImGui.BeginChild("overview", new Vector2(0, 190), ImGuiChildFlags.Borders);
        if (_workspace is null)
        {
            ImGui.Text("Choose a character profile or open an existing workspace.");
            ImGui.TextWrapped("The hub never copies game assets into the repository. Extraction writes only the selected workspace and keeps unsupported IK, LookAt, Timeline and MC1 state visible as unresolved metadata.");
            ImGui.EndChild();
            return;
        }
        ImGui.TextColored(new Vector4(0.75f, 0.86f, 1f, 1f), $"{_workspace.DisplayName}  /  {_workspace.BuildId}");
        ImGui.TextDisabled(_workspace.Path);
        if (ImGui.BeginTable("summary", 4, ImGuiTableFlags.Borders | ImGuiTableFlags.RowBg | ImGuiTableFlags.SizingStretchProp))
        {
            SummaryCell("Actions", _workspace.AnimationCount.ToString(), "on-demand");
            SummaryCell("External refs", _workspace.Unresolved.ToString(), _workspace.CharacterUnresolved == 0 ? "character scope clear" : "needs closure");
            SummaryCell("Timeline", _workspace.TimelineCount.ToString(), "metadata only");
            SummaryCell("MC1 / IK", $"{_workspace.Mc1Count} / {_workspace.IkCount}", "not reconstructed");
            ImGui.EndTable();
        }
        ImGui.Spacing();
        ImGui.TextColored(new Vector4(1f, 0.78f, 0.35f, 1f), "Partial support is explicit: main skeleton, Humanoid and twist/helper curves are editable; IK/LookAt/MC1/Timeline remain visible but are not guessed.");
        ImGui.EndChild();
    }

    private void DrawActions()
    {
        ImGui.BeginChild("actions", new Vector2(0, -165), ImGuiChildFlags.Borders);
        ImGui.Text("ANIMATION LIBRARY");
        ImGui.SameLine();
        ImGui.SetNextItemWidth(260);
        ImGui.InputTextWithHint("##filter", "Filter clips...", ref _filter, 256);
        ImGui.SameLine();
        ImGui.Checkbox("Partial only", ref _showOnlyPartial);
        ImGui.SameLine();
        ImGui.TextDisabled(_workspace is null ? "Timeline metadata" : $"Timeline metadata: {_workspace.TimelineCount}");
        if (ImGui.BeginTable("actions_table", 4, ImGuiTableFlags.Borders | ImGuiTableFlags.RowBg | ImGuiTableFlags.ScrollY | ImGuiTableFlags.Resizable, new Vector2(0, 0)))
        {
            ImGui.TableSetupColumn("Action", ImGuiTableColumnFlags.WidthStretch);
            ImGui.TableSetupColumn("State", ImGuiTableColumnFlags.WidthFixed, 100);
            ImGui.TableSetupColumn("Frames", ImGuiTableColumnFlags.WidthFixed, 70);
            ImGui.TableSetupColumn("Source", ImGuiTableColumnFlags.WidthStretch);
            ImGui.TableHeadersRow();
            var visible = _actions.Where(MatchesFilter).Take(500).ToArray();
            for (var i = 0; i < visible.Length; i++)
            {
                var action = visible[i];
                ImGui.TableNextRow();
                ImGui.TableNextColumn();
                if (ImGui.Selectable(action.Name + $"##action{i}", _selectedAction == _actions.IndexOf(action))) _selectedAction = _actions.IndexOf(action);
                ImGui.TableNextColumn();
                ImGui.TextColored(action.Partial ? new Vector4(1f, .72f, .32f, 1f) : new Vector4(.45f, .9f, .6f, 1f), action.Partial ? "Partial" : "Supported");
                ImGui.TableNextColumn(); ImGui.Text(action.Frames.ToString());
                ImGui.TableNextColumn(); ImGui.TextDisabled(action.Source);
            }
            ImGui.EndTable();
        }
        ImGui.EndChild();
    }

    private void DrawLog()
    {
        ImGui.BeginChild("log", new Vector2(0, 150), ImGuiChildFlags.Borders);
        ImGui.Text("RUN LOG");
        foreach (var line in _log.TakeLast(8)) ImGui.TextWrapped(line);
        ImGui.EndChild();
    }

    private void SummaryCell(string label, string value, string detail)
    {
        ImGui.TableNextColumn();
        ImGui.TextDisabled(label);
        ImGui.Text(value);
        ImGui.TextDisabled(detail);
    }

    private void StatusBadge(string label, string value, bool good)
    {
        ImGui.TextDisabled(label);
        ImGui.SameLine(150);
        ImGui.TextColored(good ? new Vector4(.45f, .9f, .6f, 1f) : new Vector4(1f, .72f, .32f, 1f), value);
    }

    private bool MatchesFilter(ActionEntry action) =>
        (string.IsNullOrWhiteSpace(_filter) || action.Name.Contains(_filter, StringComparison.OrdinalIgnoreCase)) &&
        (!_showOnlyPartial || action.Partial);

    private string SelectedProfileId() => _profiles.Count == 0 ? "yvonne" : _profiles[Math.Clamp(_selectedProfile, 0, _profiles.Count - 1)].Id;

    private void LoadProfiles()
    {
        _profiles.Clear();
        var directory = Path.Combine(_options.RepoRoot, "profiles", "endfield", "characters");
        if (!Directory.Exists(directory)) return;
        foreach (var path in Directory.GetFiles(directory, "*.json"))
        {
            try
            {
                using var doc = JsonDocument.Parse(File.ReadAllText(path));
                var root = doc.RootElement;
                _profiles.Add(new ProfileEntry(
                    root.GetProperty("character_id").GetString() ?? Path.GetFileNameWithoutExtension(path),
                    root.GetProperty("display_name").GetString() ?? "Unnamed",
                    root.GetProperty("build_id").GetString() ?? "unknown",
                    path));
            }
            catch (Exception ex) { _log.Add($"Profile skipped: {path}: {ex.Message}"); }
        }
    }

    private void BrowseWorkspace()
    {
        using var dialog = new OpenFileDialog { Filter = "Endfield workspace|workspace.json|JSON files|*.json", Title = "Open Endfield workspace" };
        if (dialog.ShowDialog() == DialogResult.OK) LoadWorkspace(dialog.FileName);
    }

    private void LoadWorkspace(string path)
    {
        try
        {
            _workspace = WorkspaceSnapshot.Load(path);
            _actions.Clear();
            _actions.AddRange(_workspace.Actions);
            _log.Add($"Loaded {_workspace.DisplayName}: {_workspace.AnimationCount} actions");
        }
        catch (Exception ex) { _processStatus = "Workspace load failed"; _log.Add(ex.Message); }
    }

    private void RefreshWorkspace()
    {
        if (_workspace is not null) LoadWorkspace(_workspace.Path);
        else LoadInitialWorkspace();
    }

    private void OpenBlender()
    {
        if (_workspace is null) return;
        RunProcess("powershell.exe", $"-NoProfile -ExecutionPolicy Bypass -File \"{Path.Combine(_options.RepoRoot, "endfield.ps1")}\" open -Workspace \"{_workspace.Path}\"");
    }

    private void RunCommand(params string[] arguments)
    {
        var command = arguments.Length > 0 ? arguments[0] : "doctor";
        var rest = string.Join(" ", arguments.Skip(1).Select(Quote));
        RunProcess("powershell.exe", $"-NoProfile -ExecutionPolicy Bypass -File \"{Path.Combine(_options.RepoRoot, "endfield.ps1")}\" {command} {rest}");
    }

    private void RunProcess(string fileName, string arguments)
    {
        try
        {
            _processStatus = "Running...";
            var start = new ProcessStartInfo(fileName, arguments) { WorkingDirectory = _options.RepoRoot, UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
            var process = Process.Start(start) ?? throw new InvalidOperationException("Could not start process");
            _ = Task.Run(async () =>
            {
                var output = await process.StandardOutput.ReadToEndAsync();
                var error = await process.StandardError.ReadToEndAsync();
                await process.WaitForExitAsync();
                _processStatus = process.ExitCode == 0 ? "Completed" : $"Failed ({process.ExitCode})";
                foreach (var line in (output + Environment.NewLine + error).SplitLines()) if (!string.IsNullOrWhiteSpace(line)) _log.Add(line);
            });
        }
        catch (Exception ex) { _processStatus = "Failed"; _log.Add(ex.Message); }
    }

    private static string Quote(string value) => $"\"{value.Replace("\"", "\\\"")}\"";
}

internal sealed record ProfileEntry(string Id, string DisplayName, string BuildId, string Path);
internal sealed record ActionEntry(string Name, bool Partial, bool Timeline, int Frames, string Source);

internal sealed class WorkspaceSnapshot
{
    public required string Path { get; init; }
    public required string DisplayName { get; init; }
    public string BuildId { get; init; } = "unknown";
    public int AnimationCount { get; init; }
    public int Unresolved { get; init; }
    public int CharacterUnresolved { get; init; }
    public int TimelineCount { get; init; }
    public int Mc1Count { get; init; }
    public int IkCount { get; init; }
    public int AttachmentCount { get; init; }
    public List<ActionEntry> Actions { get; init; } = [];

    public static WorkspaceSnapshot Load(string path)
    {
        path = System.IO.Path.GetFullPath(path);
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var root = doc.RootElement;
        var character = root.GetProperty("character");
        var runtime = root.GetProperty("runtime");
        var assets = root.GetProperty("assets");
        var animation = assets.GetProperty("animations");
        var snapshot = new WorkspaceSnapshot
        {
            Path = path,
            DisplayName = character.GetProperty("display_name").GetString() ?? "Endfield character",
            BuildId = character.GetProperty("build_id").GetString() ?? "unknown",
            AnimationCount = animation.GetProperty("clip_count").GetInt32(),
            Unresolved = runtime.GetProperty("unresolved_reference_count").GetInt32(),
            CharacterUnresolved = runtime.GetProperty("character_unresolved_reference_count").GetInt32(),
            TimelineCount = runtime.GetProperty("timeline_binding_count").GetInt32(),
            AttachmentCount = assets.GetProperty("attachments").GetArrayLength(),
            Mc1Count = CountComponent(runtime, "MagicaBoneCloth") + CountComponent(runtime, "MagicaCapsuleCollider"),
            IkCount = CountComponent(runtime, "RootMotion.FinalIK.LookAtIK")
        };
        var reportPath = ResolveWorkspacePath(path, animation.GetProperty("report").GetString());
        var partialNames = LoadMarkerNames(path, animation.TryGetProperty("path_audit", out var auditPathNode) ? auditPathNode.GetString() : null);
        if (File.Exists(reportPath))
        {
            using var report = JsonDocument.Parse(File.ReadAllText(reportPath));
            if (report.RootElement.TryGetProperty("exports", out var exports))
            {
                foreach (var item in exports.EnumerateArray())
                {
                    var name = item.GetProperty("m_Name").GetString() ?? "Unnamed";
                    var output = item.TryGetProperty("output", out var outputNode) ? outputNode.GetString() ?? "" : "";
                    var fileName = System.IO.Path.GetFileName(output);
                    var frames = item.TryGetProperty("curves", out var curvesNode) && item.TryGetProperty("keys", out var keysNode) && curvesNode.GetInt32() > 0
                        ? keysNode.GetInt32() / curvesNode.GetInt32()
                        : 0;
                    snapshot.Actions.Add(new ActionEntry(name, partialNames.Contains(fileName), false, frames, fileName));
                }
            }
        }
        return snapshot;
    }

    private static HashSet<string> LoadMarkerNames(string workspacePath, string? relativePath)
    {
        var result = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if (string.IsNullOrWhiteSpace(relativePath)) return result;
        var path = ResolveWorkspacePath(workspacePath, relativePath);
        if (!File.Exists(path)) return result;
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        if (!doc.RootElement.TryGetProperty("marker_files", out var markerFiles)) return result;
        foreach (var marker in new[] { "ik", "head_lookat", "cloth" })
        {
            if (!markerFiles.TryGetProperty(marker, out var files)) continue;
            foreach (var file in files.EnumerateArray())
            {
                var value = file.GetString();
                if (!string.IsNullOrWhiteSpace(value)) result.Add(System.IO.Path.GetFileName(value));
            }
        }
        return result;
    }

    private static int CountComponent(JsonElement runtime, string name)
    {
        if (!runtime.TryGetProperty("component_type_counts", out var counts) || !counts.TryGetProperty(name, out var value)) return 0;
        return value.GetInt32();
    }

    private static string ResolveWorkspacePath(string workspace, string? relative)
    {
        if (string.IsNullOrWhiteSpace(relative)) return string.Empty;
        return System.IO.Path.GetFullPath(System.IO.Path.Combine(System.IO.Path.GetDirectoryName(workspace)!, relative.Replace('/', System.IO.Path.DirectorySeparatorChar)));
    }
}

internal static class StringExtensions
{
    public static IEnumerable<string> SplitLines(this string value) => value.Replace("\r\n", "\n").Split('\n');
}

}
