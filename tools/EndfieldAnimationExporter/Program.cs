using AnimeStudio;
using System.Text.Json;
using System.Text.RegularExpressions;

var options = ParseOptions(args);
if (!options.TryGetValue("input", out var input) ||
    !options.TryGetValue("output", out var output) ||
    !options.TryGetValue("name-contains", out var nameContains))
{
    Console.Error.WriteLine("Usage: EndfieldAnimationExporter --input <bundle-dir> --output <dir> --name-contains <token> [--additional-input <bundle-dir>] [--report <json>]");
    return 2;
}

input = Path.GetFullPath(input);
output = Path.GetFullPath(output);
var reportPath = Path.GetFullPath(options.GetValueOrDefault("report", Path.Combine(output, "export_report.json")));
var inputs = new[] { input }
    .Concat(options.TryGetValue("additional-input", out var additionalInput)
        ? additionalInput.Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .Select(Path.GetFullPath)
        : Array.Empty<string>())
    .Distinct(StringComparer.OrdinalIgnoreCase)
    .ToArray();
var files = inputs
    .SelectMany(path => Directory.Exists(path)
        ? Directory.GetFiles(path, "*.ab", SearchOption.AllDirectories)
        : new[] { path })
    .GroupBy(Path.GetFileName, StringComparer.OrdinalIgnoreCase)
    .Select(group => group.First())
    .OrderBy(path => path, StringComparer.OrdinalIgnoreCase)
    .ToArray();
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
Directory.CreateDirectory(output);

var allClips = manager.assetsFileList.SelectMany(file => file.Objects).OfType<AnimationClip>().ToArray();
var clips = allClips
    .Where(clip => clip.m_Name.Contains(nameContains, StringComparison.OrdinalIgnoreCase))
    .ToArray();
var exports = new List<object>();
var failures = new List<object>();
foreach (var clip in clips)
{
    try
    {
        var yaml = clip.Convert();
        var fileName = $"{SafeName(clip.m_Name)}_{clip.m_PathID}.anim";
        var target = Path.Combine(output, fileName);
        File.WriteAllText(target, yaml);
        exports.Add(new
        {
            clip.m_Name,
            clip.m_PathID,
            source_asset_file = clip.assetsFile.fileName,
            source_bundle = clip.assetsFile.originalPath,
            output = target,
            bytes = new FileInfo(target).Length,
            curves = Regex.Matches(yaml, "(?m)^  - curve:").Count,
            paths = Regex.Matches(yaml, "(?m)^    path:").Count,
            keys = Regex.Matches(yaml, "(?m)^        time:").Count,
            unknown_paths = Regex.Matches(yaml, "(?m)^    path: path_[0-9]+$").Count,
        });
    }
    catch (Exception error)
    {
        failures.Add(new
        {
            clip.m_Name,
            clip.m_PathID,
            source_asset_file = clip.assetsFile.fileName,
            source_bundle = clip.assetsFile.originalPath,
            error = error.Message,
        });
        Console.Error.WriteLine($"{clip.m_Name}: {error.Message}");
    }
}

var report = new
{
    schema = "endfield-animation-export-v2",
    input,
    inputs,
    output,
    name_contains = nameContains,
    bundle_file_count = files.Length,
    loaded_asset_file_count = manager.assetsFileList.Count,
    all_clip_count = allClips.Length,
    selected_clip_count = clips.Length,
    exported_clip_count = exports.Count,
    failed_clip_count = failures.Count,
    exports,
    failures,
};
Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
File.WriteAllText(reportPath, JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
Console.WriteLine($"bundles={files.Length} selected={clips.Length} exported={exports.Count} failed={failures.Count} report={reportPath}");
return exports.Count == 0 ? 1 : 0;

static Dictionary<string, string> ParseOptions(string[] values)
{
    var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    for (var index = 0; index + 1 < values.Length; index += 2)
    {
        if (!values[index].StartsWith("--", StringComparison.Ordinal))
            continue;
        result[values[index][2..]] = values[index + 1];
    }
    return result;
}

static string SafeName(string value)
{
    foreach (var character in Path.GetInvalidFileNameChars())
        value = value.Replace(character, '_');
    return string.IsNullOrWhiteSpace(value) ? "unnamed" : value;
}
