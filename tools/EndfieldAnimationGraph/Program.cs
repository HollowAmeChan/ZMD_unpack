using AnimeStudio;
using System.Text.Json;
using System.Text.RegularExpressions;

var options = ParseOptions(args);
if (!options.TryGetValue("input", out var input) ||
    !options.TryGetValue("report", out var reportPath))
{
    Console.Error.WriteLine(
        "Usage: EndfieldAnimationGraph --input <bundle-dir> --report <json> " +
        "[--clip-regex <pattern>]");
    return 2;
}

var clipPattern = options.GetValueOrDefault("clip-regex", "(?i)yvonne");
var clipRegex = new Regex(clipPattern, RegexOptions.CultureInvariant);
input = Path.GetFullPath(input);
reportPath = Path.GetFullPath(reportPath);
var files = Directory.Exists(input)
    ? Directory.GetFiles(input, "*.ab", SearchOption.AllDirectories).OrderBy(path => path).ToArray()
    : new[] { input };
if (files.Length == 0)
{
    Console.Error.WriteLine($"No .ab files found under {input}");
    return 2;
}

var manager = new AssetsManager
{
    Game = GameManager.GetGame(GameType.ArknightsEndfield),
    Silent = true,
    SkipProcess = false,
};
manager.LoadFiles(files);
var objects = manager.assetsFileList.SelectMany(file => file.Objects).ToArray();
var clips = objects.OfType<AnimationClip>().ToArray();
var selectedClips = clips.Where(clip => clipRegex.IsMatch(clip.m_Name)).ToArray();
var selectedClipKeys = selectedClips.Select(ObjectKey).ToHashSet();

var controllerRecords = objects.OfType<AnimatorController>().Select(controller =>
{
    var references = controller.m_AnimationClips.Select(pointer => Reference(controller, pointer)).ToArray();
    return new ControllerRecord(
        Describe(controller),
        references,
        references.Count(reference => reference.Resolved && selectedClipKeys.Contains(reference.TargetKey!)));
}).ToArray();
var matchedControllerKeys = controllerRecords
    .Where(record => record.SelectedClipReferenceCount > 0)
    .Select(record => record.Controller.Key)
    .ToHashSet();

var overrideRecords = objects.OfType<AnimatorOverrideController>().Select(controller =>
{
    var baseController = Reference(controller, controller.m_Controller);
    var overrides = controller.m_Clips.Select(item => new OverridePairRecord(
        Reference(controller, item.m_OriginalClip),
        Reference(controller, item.m_OverrideClip))).ToArray();
    var matched = baseController.Resolved && matchedControllerKeys.Contains(baseController.TargetKey!) ||
        overrides.Any(pair =>
            pair.Original.Resolved && selectedClipKeys.Contains(pair.Original.TargetKey!) ||
            pair.Override.Resolved && selectedClipKeys.Contains(pair.Override.TargetKey!));
    return new OverrideControllerRecord(Describe(controller), baseController, overrides, matched);
}).ToArray();
var matchedOverrideKeys = overrideRecords
    .Where(record => record.MatchesSelection)
    .Select(record => record.Controller.Key)
    .ToHashSet();

var animatorRecords = objects.OfType<Animator>().Select(animator =>
{
    animator.m_GameObject.TryGet(out var gameObject);
    var root = FindRoot(gameObject);
    var controller = Reference(animator, animator.m_Controller);
    var matched = controller.Resolved &&
        (matchedControllerKeys.Contains(controller.TargetKey!) || matchedOverrideKeys.Contains(controller.TargetKey!));
    return new AnimatorRecord(
        Describe(animator),
        gameObject is null ? null : Describe(gameObject),
        root is null ? null : Describe(root),
        controller,
        matched);
}).ToArray();
var matchedRootKeys = animatorRecords
    .Where(record => record.MatchesSelection && record.RootGameObject is not null)
    .Select(record => record.RootGameObject!.Key)
    .ToHashSet();

var interestingKeys = new HashSet<string>(selectedClipKeys);
interestingKeys.UnionWith(matchedControllerKeys);
interestingKeys.UnionWith(matchedOverrideKeys);
interestingKeys.UnionWith(matchedRootKeys);
var containerRecords = objects.OfType<AssetBundle>()
    .SelectMany(bundle => bundle.m_Container.Select(entry =>
    {
        var reference = Reference(bundle, entry.Value.asset);
        return new ContainerRecord(
            entry.Key,
            Describe(bundle),
            reference,
            reference.Resolved && interestingKeys.Contains(reference.TargetKey!));
    }))
    .Where(record => record.MatchesSelection)
    .ToArray();

var behaviours = objects.OfType<MonoBehaviour>().ToArray();
var behaviourDumpCount = 0;
var behaviourDumpErrorCount = 0;
var behaviourReferenceCount = 0;
var behaviourUnresolvedReferenceCount = 0;
var behaviourCandidates = new List<BehaviourCandidate>();
foreach (var behaviour in behaviours)
{
    string dump;
    try
    {
        dump = behaviour.Dump();
        behaviourDumpCount++;
    }
    catch
    {
        behaviourDumpErrorCount++;
        continue;
    }

    var references = ParseDumpReferences(behaviour, dump).ToArray();
    behaviourReferenceCount += references.Length;
    behaviourUnresolvedReferenceCount += references.Count(reference =>
        !reference.Reference.Resolved && reference.Reference.PathId != 0);
    behaviour.m_GameObject.TryGet(out var gameObject);
    var root = FindRoot(gameObject);
    behaviour.m_Script.TryGet(out var script);
    behaviourCandidates.Add(new BehaviourCandidate(
        Describe(behaviour),
        gameObject is null ? null : Describe(gameObject),
        root is null ? null : Describe(root),
        script?.m_ClassName,
        script?.m_Namespace,
        script?.m_AssemblyName,
        InferBehaviourType(dump, behaviour.m_Name),
        references));
}

var closureKeys = new HashSet<string>(selectedClipKeys);
var behaviourRecords = new List<BehaviourRecord>();
var remainingCandidates = new HashSet<string>(behaviourCandidates.Select(candidate => candidate.Behaviour.Key));
var depth = 1;
while (true)
{
    var layer = behaviourCandidates
        .Where(candidate => remainingCandidates.Contains(candidate.Behaviour.Key))
        .Select(candidate => new
        {
            Candidate = candidate,
            References = candidate.References
                .Where(reference => reference.Reference.Resolved &&
                    closureKeys.Contains(reference.Reference.TargetKey!))
                .ToArray(),
        })
        .Where(item => item.References.Length > 0)
        .ToArray();
    if (layer.Length == 0)
        break;
    foreach (var item in layer)
    {
        remainingCandidates.Remove(item.Candidate.Behaviour.Key);
        closureKeys.Add(item.Candidate.Behaviour.Key);
        behaviourRecords.Add(new BehaviourRecord(
            item.Candidate.Behaviour,
            item.Candidate.GameObject,
            item.Candidate.RootGameObject,
            item.Candidate.ScriptClass,
            item.Candidate.ScriptNamespace,
            item.Candidate.ScriptAssembly,
            item.Candidate.InferredType,
            depth,
            item.References));
    }
    depth++;
}

var matchingBehaviourKeys = behaviourRecords.Select(record => record.Behaviour.Key).ToHashSet();
var behaviourContainerRecords = objects.OfType<AssetBundle>()
    .SelectMany(bundle => bundle.m_Container.Select(entry =>
    {
        var reference = Reference(bundle, entry.Value.asset);
        return new ContainerRecord(
            entry.Key,
            Describe(bundle),
            reference,
            reference.Resolved && matchingBehaviourKeys.Contains(reference.TargetKey!));
    }))
    .Where(record => record.MatchesSelection)
    .ToArray();

var selectedClipRecords = selectedClips.Select(clip => new SelectedClipRecord(
    Describe(clip),
    controllerRecords
        .Where(controller => controller.AnimationClips.Any(reference => reference.TargetKey == ObjectKey(clip)))
        .Select(controller => controller.Controller)
        .ToArray(),
    containerRecords
        .Where(container => container.Asset.TargetKey == ObjectKey(clip))
        .Select(container => container.Path)
        .Distinct()
        .OrderBy(path => path)
        .ToArray(),
    behaviourRecords
        .Where(behaviour => behaviour.ReferencesToClosure.Any(reference => reference.Reference.TargetKey == ObjectKey(clip)))
        .Select(behaviour => behaviour.Behaviour)
        .ToArray())).ToArray();

var allReferences = controllerRecords.SelectMany(record => record.AnimationClips)
    .Concat(overrideRecords.Select(record => record.BaseController))
    .Concat(overrideRecords.SelectMany(record => record.Overrides.SelectMany(pair => new[] { pair.Original, pair.Override })))
    .Concat(animatorRecords.Select(record => record.Controller))
    .Concat(containerRecords.Select(record => record.Asset))
    .ToArray();
var report = new
{
    input,
    clip_regex = clipPattern,
    bundle_file_count = files.Length,
    loaded_asset_file_count = manager.assetsFileList.Count,
    all_clip_count = clips.Length,
    selected_clip_count = selectedClips.Length,
    animator_controller_count = controllerRecords.Length,
    matching_animator_controller_count = matchedControllerKeys.Count,
    animator_override_controller_count = overrideRecords.Length,
    matching_animator_override_controller_count = matchedOverrideKeys.Count,
    animator_count = animatorRecords.Length,
    matching_animator_count = animatorRecords.Count(record => record.MatchesSelection),
    matching_container_entry_count = containerRecords.Length,
    mono_behaviour_count = behaviours.Length,
    dumped_mono_behaviour_count = behaviourDumpCount,
    mono_behaviour_dump_error_count = behaviourDumpErrorCount,
    mono_behaviour_pptr_count = behaviourReferenceCount,
    unresolved_mono_behaviour_pptr_count = behaviourUnresolvedReferenceCount,
    matching_mono_behaviour_count = behaviourRecords.Count,
    mono_behaviour_reference_closure_depth = behaviourRecords.Count == 0 ? 0 : behaviourRecords.Max(record => record.Depth),
    matching_mono_behaviour_container_entry_count = behaviourContainerRecords.Length,
    inspected_reference_count = allReferences.Length,
    unresolved_reference_count = allReferences.Count(reference => !reference.Resolved && reference.PathId != 0),
    selected_clips = selectedClipRecords,
    matching_animator_controllers = controllerRecords.Where(record => record.SelectedClipReferenceCount > 0).ToArray(),
    matching_override_controllers = overrideRecords.Where(record => record.MatchesSelection).ToArray(),
    matching_animators = animatorRecords.Where(record => record.MatchesSelection).ToArray(),
    matching_container_entries = containerRecords,
    matching_mono_behaviours = behaviourRecords,
    matching_mono_behaviour_container_entries = behaviourContainerRecords,
};
Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
File.WriteAllText(reportPath, JsonSerializer.Serialize(report, new JsonSerializerOptions
{
    WriteIndented = true,
    PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
}));
Console.WriteLine(
    $"bundles={files.Length} clips={clips.Length} selected={selectedClips.Length} " +
    $"controllers={matchedControllerKeys.Count} animators={animatorRecords.Count(record => record.MatchesSelection)} " +
    $"unresolved={allReferences.Count(reference => !reference.Resolved && reference.PathId != 0)} report={reportPath}");
return 0;

GameObject? FindRoot(GameObject? gameObject)
{
    if (gameObject is null)
        return null;
    var current = gameObject;
    var visited = new HashSet<string>();
    while (visited.Add(ObjectKey(current)))
    {
        var transform = current.m_Components
            .Select(pointer => pointer.TryGet<Transform>(out var candidate) ? candidate : null)
            .FirstOrDefault(candidate => candidate is not null);
        if (transform is null || !transform.m_Father.TryGet(out var father) ||
            !father.m_GameObject.TryGet(out var parent))
            return current;
        current = parent;
    }
    return current;
}

ReferenceRecord Reference<T>(AnimeStudio.Object owner, PPtr<T> pointer) where T : AnimeStudio.Object
{
    if (pointer.TryGet(out var target))
        return new ReferenceRecord(
            pointer.m_FileID,
            pointer.m_PathID,
            true,
            ObjectKey(target),
            target.type.ToString(),
            target.Name,
            target.assetsFile.fileName,
            target.assetsFile.originalPath);
    return new ReferenceRecord(
        pointer.m_FileID,
        pointer.m_PathID,
        pointer.m_PathID == 0,
        null,
        null,
        null,
        null,
        null);
}

IEnumerable<FieldReferenceRecord> ParseDumpReferences(MonoBehaviour owner, string dump)
{
    var pattern = new Regex(
        @"(?m)^\s*PPtr<(?<type>[^>]+)>\s+(?<field>[^\r\n]+)\r?\n" +
        @"\s*int m_FileID = (?<file>-?\d+)\r?\n" +
        @"\s*SInt64 m_PathID = (?<path>-?\d+)",
        RegexOptions.CultureInvariant);
    foreach (Match match in pattern.Matches(dump))
    {
        var fileId = int.Parse(match.Groups["file"].Value);
        var pathId = long.Parse(match.Groups["path"].Value);
        var pointer = new PPtr<AnimeStudio.Object>(fileId, pathId, owner.assetsFile);
        yield return new FieldReferenceRecord(
            match.Groups["type"].Value,
            match.Groups["field"].Value.Trim(),
            Reference(owner, pointer));
    }
}

static string InferBehaviourType(string dump, string? objectName)
{
    if (objectName?.StartsWith("AnimationPlayableAsset", StringComparison.Ordinal) == true ||
        dump.Contains("int m_MatchTargetFields", StringComparison.Ordinal) &&
        dump.Contains("m_ClothResetOption", StringComparison.Ordinal))
        return "UnityEngine.Timeline.AnimationPlayableAsset";
    if (dump.Contains("montageStart", StringComparison.Ordinal) &&
        dump.Contains("montageLoop", StringComparison.Ordinal))
        return "field-signature:animation-montage";
    if (dump.Contains("startAnimationClip", StringComparison.Ordinal))
        return "field-signature:start-animation-clip";
    if (dump.Contains("animationClip", StringComparison.Ordinal))
        return "field-signature:animation-clip";
    if (dump.Contains("m_Clip", StringComparison.Ordinal))
        return "field-signature:m_Clip";
    if (!string.IsNullOrWhiteSpace(objectName))
        return $"object-name:{Regex.Replace(objectName, @"(?:\(Clone\))+$", string.Empty)}";
    return "unknown";
}

ObjectRecord Describe(AnimeStudio.Object value) => new(
    ObjectKey(value),
    value.m_PathID,
    value.type.ToString(),
    value.Name,
    value.assetsFile.fileName,
    value.assetsFile.originalPath);

string ObjectKey(AnimeStudio.Object value) => $"{value.assetsFile.fileName}:{value.m_PathID}";

static Dictionary<string, string> ParseOptions(string[] values)
{
    var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    for (var index = 0; index + 1 < values.Length; index += 2)
    {
        if (values[index].StartsWith("--", StringComparison.Ordinal))
            result[values[index][2..]] = values[index + 1];
    }
    return result;
}

record ObjectRecord(string Key, long PathId, string Type, string? Name, string SourceAssetFile, string SourceBundle);
record ReferenceRecord(int FileId, long PathId, bool Resolved, string? TargetKey, string? TargetType, string? TargetName, string? TargetAssetFile, string? TargetBundle);
record ControllerRecord(ObjectRecord Controller, ReferenceRecord[] AnimationClips, int SelectedClipReferenceCount);
record OverridePairRecord(ReferenceRecord Original, ReferenceRecord Override);
record OverrideControllerRecord(ObjectRecord Controller, ReferenceRecord BaseController, OverridePairRecord[] Overrides, bool MatchesSelection);
record AnimatorRecord(ObjectRecord Animator, ObjectRecord? GameObject, ObjectRecord? RootGameObject, ReferenceRecord Controller, bool MatchesSelection);
record ContainerRecord(string Path, ObjectRecord AssetBundle, ReferenceRecord Asset, bool MatchesSelection);
record FieldReferenceRecord(string PointerType, string Field, ReferenceRecord Reference);
record BehaviourCandidate(ObjectRecord Behaviour, ObjectRecord? GameObject, ObjectRecord? RootGameObject, string? ScriptClass, string? ScriptNamespace, string? ScriptAssembly, string InferredType, FieldReferenceRecord[] References);
record BehaviourRecord(ObjectRecord Behaviour, ObjectRecord? GameObject, ObjectRecord? RootGameObject, string? ScriptClass, string? ScriptNamespace, string? ScriptAssembly, string InferredType, int Depth, FieldReferenceRecord[] ReferencesToClosure);
record SelectedClipRecord(ObjectRecord Clip, ObjectRecord[] ReferencingControllers, string[] ContainerPaths, ObjectRecord[] ReferencingMonoBehaviours);
