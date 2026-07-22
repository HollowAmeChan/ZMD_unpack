using AnimeStudio;
using System.Text.Json;
using System.Text.RegularExpressions;

var options = ParseOptions(args);
if (!options.TryGetValue("input", out var input) ||
    !options.TryGetValue("report", out var reportPath))
{
    Console.Error.WriteLine(
        "Usage: EndfieldComponentInventory --input <bundle-dir> --report <json> " +
        "[--host-regex <pattern>]");
    return 2;
}

var hostPattern = options.GetValueOrDefault(
    "host-regex",
    @"(?i)(?:^MC_|Magica Capsule Collider)");
var hostRegex = new Regex(hostPattern, RegexOptions.CultureInvariant);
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
var scripts = objects.OfType<MonoScript>().ToArray();
var behaviours = objects.OfType<MonoBehaviour>().ToArray();
var matched = behaviours
    .Select(InspectBehaviour)
    .Where(item => hostRegex.IsMatch(item.GameObject ?? string.Empty))
    .ToArray();
var report = new
{
    input,
    host_regex = hostPattern,
    bundle_file_count = files.Length,
    loaded_asset_file_count = manager.assetsFileList.Count,
    mono_script_count = scripts.Length,
    mono_behaviour_count = behaviours.Length,
    matched_behaviour_count = matched.Length,
    mono_scripts = scripts.Select(script => new
    {
        script.m_ClassName,
        script.m_Namespace,
        script.m_AssemblyName,
        script.m_PathID,
        source_asset_file = script.assetsFile.fileName,
        source_bundle = script.assetsFile.originalPath,
    }).ToArray(),
    matched_behaviours = matched,
};
Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
File.WriteAllText(reportPath, JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
Console.WriteLine(
    $"bundles={files.Length} behaviours={behaviours.Length} matched={matched.Length} report={reportPath}");
return 0;

ComponentRecord InspectBehaviour(MonoBehaviour behaviour)
{
    MonoScript? script = null;
    GameObject? gameObject = null;
    behaviour.m_Script?.TryGet(out script);
    behaviour.m_GameObject?.TryGet(out gameObject);
    string? dump = null;
    string? dumpError = null;
    try
    {
        dump = behaviour.Dump();
    }
    catch (Exception error)
    {
        dumpError = error.Message;
    }

    var localReferences = dump is null
        ? Array.Empty<ReferenceRecord>()
        : Regex.Matches(dump, @"int m_FileID = 0\s+SInt64 m_PathID = (-?\d+)")
            .Select(match => long.Parse(match.Groups[1].Value))
            .Where(pathId => pathId != 0)
            .Distinct()
            .Select(pathId => ResolveLocalReference(behaviour, pathId))
            .ToArray();
    return new ComponentRecord(
        behaviour.m_PathID,
        gameObject?.m_Name,
        script?.m_ClassName,
        script?.m_Namespace,
        script?.m_AssemblyName,
        behaviour.m_Script?.m_FileID ?? 0,
        behaviour.m_Script?.m_PathID ?? 0,
        InferType(dump),
        behaviour.assetsFile.fileName,
        behaviour.assetsFile.originalPath,
        dump,
        dumpError,
        localReferences);
}

ReferenceRecord ResolveLocalReference(MonoBehaviour owner, long pathId)
{
    var target = owner.assetsFile.Objects.FirstOrDefault(candidate => candidate.m_PathID == pathId);
    string? name = target?.Name;
    if (target is Transform transform && transform.m_GameObject.TryGet(out var transformObject))
        name = transformObject.m_Name;
    else if (target is MonoBehaviour behaviour && behaviour.m_GameObject.TryGet(out var behaviourObject))
        name = behaviourObject.m_Name;
    return new ReferenceRecord(pathId, target?.type.ToString(), name);
}

static string? InferType(string? dump)
{
    if (dump is null)
        return null;
    if (dump.Contains("BoneClothTarget clothTarget", StringComparison.Ordinal))
        return "MagicaBoneCloth";
    if (dump.Contains("float startRadius", StringComparison.Ordinal) &&
        dump.Contains("float endRadius", StringComparison.Ordinal))
        return "MagicaCapsuleCollider";
    if (dump.Contains("float lookAtBodyWeight", StringComparison.Ordinal) &&
        dump.Contains("float lookAtHorizontal", StringComparison.Ordinal))
        return "TimelineNPCLookAtTarget";
    if (dump.Contains("float lookAtUp", StringComparison.Ordinal) &&
        dump.Contains("float lookAtDown", StringComparison.Ordinal))
        return "TimelineNPCLookAtEyeTarget";
    if (dump.Contains("forceSetPhysicsClothWeight", StringComparison.Ordinal) &&
        dump.Contains("loopBodyAddWeight", StringComparison.Ordinal))
        return "TimelineNPCClothWeightController";
    if (dump.Contains("IKSolverLookAt solver", StringComparison.Ordinal))
        return "RootMotion.FinalIK.LookAtIK";
    if (dump.Contains("float radius", StringComparison.Ordinal) &&
        dump.Contains("Vector3f center", StringComparison.Ordinal))
        return "MagicaSphereCollider";
    return null;
}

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

record ReferenceRecord(long PathId, string? Type, string? Name);

record ComponentRecord(
    long PathId,
    string? GameObject,
    string? ClassName,
    string? Namespace,
    string? AssemblyName,
    int ScriptFileId,
    long ScriptPathId,
    string? InferredType,
    string SourceAssetFile,
    string SourceBundle,
    string? Dump,
    string? DumpError,
    ReferenceRecord[] LocalReferences);
