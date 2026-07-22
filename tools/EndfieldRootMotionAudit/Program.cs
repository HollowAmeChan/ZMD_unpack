using AnimeStudio;
using Ruri.ACL;
using System.Text.Json;
using System.Text.RegularExpressions;

var options = ParseOptions(args);
if (!options.TryGetValue("input", out var input) ||
    !options.TryGetValue("output", out var outputPath) ||
    !options.TryGetValue("report", out var reportPath))
{
    Console.Error.WriteLine(
        "Usage: EndfieldRootMotionAudit --input <bundle-dir> --output <sidecar-dir> " +
        "--report <json> [--additional-input <bundle-dir>] [--clip-regex <pattern>] [--clip-exclude-regex <pattern>]");
    return 2;
}

var clipPattern = options.GetValueOrDefault("clip-regex", "(?i)yvonne");
var clipRegex = new Regex(clipPattern, RegexOptions.CultureInvariant);
var clipExcludePattern = options.GetValueOrDefault("clip-exclude-regex");
var clipExcludeRegex = string.IsNullOrWhiteSpace(clipExcludePattern)
    ? null
    : new Regex(clipExcludePattern, RegexOptions.CultureInvariant);
input = Path.GetFullPath(input);
outputPath = Path.GetFullPath(outputPath);
reportPath = Path.GetFullPath(reportPath);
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
var candidateClips = manager.assetsFileList
    .SelectMany(file => file.Objects)
    .OfType<AnimationClip>()
    .Where(clip => clipRegex.IsMatch(clip.m_Name))
    .ToArray();
var excludedClips = candidateClips
    .Where(clip => clipExcludeRegex?.IsMatch(clip.m_Name) == true)
    .ToArray();
var clips = candidateClips
    .Where(clip => clipExcludeRegex?.IsMatch(clip.m_Name) != true)
    .ToArray();
Directory.CreateDirectory(outputPath);

var exports = new List<ClipReport>();
foreach (var clip in clips)
{
    var buffer = clip.m_AclCompressedBuffer;
    var data = buffer?.RootMotionBufferData ?? [];
    if (data.Length == 0)
    {
        exports.Add(new ClipReport(
            clip.m_Name,
            clip.m_PathID,
            clip.assetsFile.fileName,
            clip.assetsFile.originalPath,
            0,
            buffer?.RootTrackCount ?? 0,
            buffer?.RootPosIndex ?? ushort.MaxValue,
            buffer?.RootRotIndex ?? ushort.MaxValue,
            buffer?.RootScaleIndex ?? ushort.MaxValue,
            false,
            null,
            0,
            false,
            false,
            0,
            0,
            0,
            null,
            null,
            "empty"));
        continue;
    }

    var decoder = new AclFloatDecompressor(data);
    var mappedAttributePrefix = CountMappedAttributePrefix(clip.m_MuscleClip?.m_IndexArray);
    var humanoidPrefixCount = Math.Min(mappedAttributePrefix, RootMotionSchema.HumanoidTrackNames.Length);
    var genericRootTrackNames = BuildGenericRootTrackNames(buffer!);
    var trackNames = genericRootTrackNames
        .Concat(RootMotionSchema.HumanoidTrackNames.Take(humanoidPrefixCount))
        .ToArray();
    var trackCountMatchesSerialized = decoder.NumTracks == buffer!.RootTrackCount;
    var indexPrefixMapped = trackNames.Length == decoder.NumTracks && trackCountMatchesSerialized;
    var layout = indexPrefixMapped
        ? (genericRootTrackNames.Length, humanoidPrefixCount) switch
        {
            (0, 7) => "endfield-motion-only-v1",
            (7, 14) => "endfield-generic-root-motion-root-v1",
            (0, 28) => "endfield-humanoid-motion-root-feet-v1",
            _ => "endfield-mapped-composite-v1",
        }
        : "unresolved-raw-track-order";
    var sampleRate = clip.m_SampleRate > 0 ? clip.m_SampleRate : 60.0f;
    var frameCount = decoder.IsValid
        ? checked((int)MathF.Round(decoder.Duration * sampleRate) + 1)
        : 0;
    var frames = new List<FrameRecord>(frameCount);
    var sampleFailures = 0;
    var nonFiniteValues = 0;
    double maxQuaternionNormError = 0;
    for (var frameIndex = 0; frameIndex < frameCount; frameIndex++)
    {
        var time = Math.Min(frameIndex / sampleRate, decoder.Duration);
        if (!decoder.Sample(time, out var values) || values is null)
        {
            sampleFailures++;
            continue;
        }
        nonFiniteValues += values.Count(value => !float.IsFinite(value));
        if (indexPrefixMapped)
        {
            foreach (var start in trackNames
                .Select((name, index) => (name, index))
                .Where(item => item.name.EndsWith("Q.x", StringComparison.Ordinal))
                .Select(item => item.index))
            {
                var norm = Math.Sqrt(
                    values[start] * values[start] +
                    values[start + 1] * values[start + 1] +
                    values[start + 2] * values[start + 2] +
                    values[start + 3] * values[start + 3]);
                maxQuaternionNormError = Math.Max(maxQuaternionNormError, Math.Abs(norm - 1.0));
            }
        }
        frames.Add(new FrameRecord(frameIndex, time, values));
    }

    var baseName = SanitizeFileName($"{clip.m_Name}_{clip.m_PathID}");
    var rawPath = Path.Combine(outputPath, baseName + ".rootmotion.acl");
    var sidecarPath = Path.Combine(outputPath, baseName + ".rootmotion.json");
    File.WriteAllBytes(rawPath, data);
    var sidecar = new
    {
        schema = "endfield-root-motion-sidecar-v2",
        clip = new
        {
            clip.m_Name,
            clip.m_PathID,
            source_asset_file = clip.assetsFile.fileName,
            source_bundle = clip.assetsFile.originalPath,
        },
        layout,
        semantic_status = indexPrefixMapped ? "mapped" : "raw-only",
        track_names = indexPrefixMapped
            ? trackNames
            : Enumerable.Range(0, checked((int)decoder.NumTracks)).Select(index => $"raw_track_{index}").ToArray(),
        root_indices = new
        {
            buffer!.RootPosIndex,
            buffer.RootRotIndex,
            buffer.RootScaleIndex,
        },
        mapping_evidence = new
        {
            index_prefix_mapped = indexPrefixMapped,
            mapped_attribute_prefix_count = mappedAttributePrefix,
            humanoid_prefix_track_count = humanoidPrefixCount,
            generic_root_track_count = genericRootTrackNames.Length,
            track_count_matches_serialized = trackCountMatchesSerialized,
        },
        sample_rate = sampleRate,
        decoder_duration = decoder.Duration,
        decoder_track_count = decoder.NumTracks,
        serialized_root_track_count = buffer!.RootTrackCount,
        frames,
    };
    File.WriteAllText(sidecarPath, JsonSerializer.Serialize(sidecar, RootMotionSchema.JsonOptions));
    exports.Add(new ClipReport(
        clip.m_Name,
        clip.m_PathID,
        clip.assetsFile.fileName,
        clip.assetsFile.originalPath,
        data.Length,
        buffer.RootTrackCount,
        buffer.RootPosIndex,
        buffer.RootRotIndex,
        buffer.RootScaleIndex,
        decoder.IsValid,
        decoder.IsValid ? decoder.Duration : null,
        checked((int)decoder.NumTracks),
        indexPrefixMapped,
        trackCountMatchesSerialized,
        frameCount,
        sampleFailures,
        nonFiniteValues,
        layout,
        maxQuaternionNormError,
        sampleFailures == 0 && nonFiniteValues == 0 ? "exported" : "invalid-samples",
        rawPath,
        sidecarPath));
}

var nonEmpty = exports.Where(item => item.RootMotionBytes > 0).ToArray();
var staleOutputs = ReadManagedOutputs(reportPath)
    .Where(path => IsManagedOutput(path, outputPath))
    .Except(exports.SelectMany(item => new[] { item.RawOutput, item.SidecarOutput })
        .OfType<string>(), StringComparer.OrdinalIgnoreCase)
    .ToArray();
foreach (var staleOutput in staleOutputs)
    File.Delete(staleOutput);

var report = new
{
    schema = "endfield-root-motion-audit-v3",
    input,
    inputs,
    output = outputPath,
    clip_regex = clipPattern,
    clip_exclude_regex = clipExcludePattern,
    bundle_file_count = files.Length,
    loaded_asset_file_count = manager.assetsFileList.Count,
    candidate_clip_count = candidateClips.Length,
    excluded_clip_count = excludedClips.Length,
    excluded_clips = excludedClips.Select(clip => new
    {
        clip.m_Name,
        clip.m_PathID,
        source_asset_file = clip.assetsFile.fileName,
        source_bundle = clip.assetsFile.originalPath,
    }).ToArray(),
    selected_clip_count = clips.Length,
    nonempty_root_motion_clip_count = nonEmpty.Length,
    empty_root_motion_clip_count = exports.Count - nonEmpty.Length,
    valid_scalar_acl_count = nonEmpty.Count(item => item.DecoderValid),
    mapped_layout_count = nonEmpty.Count(item => item.Layout != "unresolved-raw-track-order"),
    mapped_humanoid_layout_count = nonEmpty.Count(item => item.Layout == "endfield-humanoid-motion-root-feet-v1"),
    raw_only_layout_count = nonEmpty.Count(item => item.Layout == "unresolved-raw-track-order"),
    mapped_index_prefix_count = nonEmpty.Count(item => item.IndexPrefixMapped),
    serialized_track_mismatch_count = nonEmpty.Count(item => !item.TrackCountMatchesSerialized),
    sample_failure_count = exports.Sum(item => item.SampleFailures),
    nonfinite_value_count = exports.Sum(item => item.NonFiniteValues),
    removed_stale_output_count = staleOutputs.Length,
    removed_stale_outputs = staleOutputs,
    root_track_count_histogram = nonEmpty
        .GroupBy(item => item.DecoderTrackCount)
        .OrderBy(group => group.Key)
        .ToDictionary(group => group.Key.ToString(), group => group.Count()),
    root_index_histogram = nonEmpty
        .GroupBy(item => $"{item.RootPosIndex}/{item.RootRotIndex}/{item.RootScaleIndex}")
        .OrderBy(group => group.Key)
        .ToDictionary(group => group.Key, group => group.Count()),
    exports,
};
Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
File.WriteAllText(reportPath, JsonSerializer.Serialize(report, RootMotionSchema.JsonOptions));
Console.WriteLine(
    $"clips={clips.Length} excluded={excludedClips.Length} root={nonEmpty.Length} mapped={report.mapped_layout_count} mapped28={report.mapped_humanoid_layout_count} " +
    $"raw={report.raw_only_layout_count} failures={report.sample_failure_count} " +
    $"nonfinite={report.nonfinite_value_count} report={reportPath}");
return report.sample_failure_count == 0 && report.nonfinite_value_count == 0 ? 0 : 1;

static string SanitizeFileName(string value)
{
    foreach (var invalid in Path.GetInvalidFileNameChars())
        value = value.Replace(invalid, '_');
    return value;
}

static int CountMappedAttributePrefix(int[]? indices)
{
    if (indices is null || indices.Length == 0 || indices[0] < 0)
        return 0;
    var first = indices[0];
    var count = 0;
    while (count < indices.Length && indices[count] == first + count)
        count++;
    return count;
}

static string[] BuildGenericRootTrackNames(AnimClipAclCompressedBuffer buffer)
{
    var names = new List<string>(10);
    if (buffer.RootPosIndex != ushort.MaxValue)
        names.AddRange(["GenericRootT.x", "GenericRootT.y", "GenericRootT.z"]);
    if (buffer.RootRotIndex != ushort.MaxValue)
        names.AddRange(["GenericRootQ.x", "GenericRootQ.y", "GenericRootQ.z", "GenericRootQ.w"]);
    if (buffer.RootScaleIndex != ushort.MaxValue)
        names.AddRange(["GenericRootS.x", "GenericRootS.y", "GenericRootS.z"]);
    return names.ToArray();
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

static IEnumerable<string> ReadManagedOutputs(string reportPath)
{
    if (!File.Exists(reportPath))
        return [];
    try
    {
        using var document = JsonDocument.Parse(File.ReadAllText(reportPath));
        if (!document.RootElement.TryGetProperty("exports", out var exports))
            return [];
        var outputs = new List<string>();
        foreach (var item in exports.EnumerateArray())
        {
            foreach (var property in new[] { "raw_output", "sidecar_output" })
            {
                if (item.TryGetProperty(property, out var value) &&
                    !string.IsNullOrWhiteSpace(value.GetString()))
                    outputs.Add(Path.GetFullPath(value.GetString()!));
            }
        }
        return outputs;
    }
    catch (JsonException)
    {
        return [];
    }
}

static bool IsManagedOutput(string path, string output)
{
    var fullPath = Path.GetFullPath(path);
    var relative = Path.GetRelativePath(output, fullPath);
    return !relative.StartsWith(".." + Path.DirectorySeparatorChar, StringComparison.Ordinal) &&
        !Path.IsPathRooted(relative) &&
        (fullPath.EndsWith(".rootmotion.acl", StringComparison.OrdinalIgnoreCase) ||
            fullPath.EndsWith(".rootmotion.json", StringComparison.OrdinalIgnoreCase));
}

record FrameRecord(int Frame, float Time, float[] Values);
record ClipReport(
    string Name,
    long PathId,
    string SourceAssetFile,
    string SourceBundle,
    int RootMotionBytes,
    ushort RootTrackCount,
    ushort RootPosIndex,
    ushort RootRotIndex,
    ushort RootScaleIndex,
    bool DecoderValid,
    float? DecoderDuration,
    int DecoderTrackCount,
    bool IndexPrefixMapped,
    bool TrackCountMatchesSerialized,
    int FrameCount,
    int SampleFailures,
    int NonFiniteValues,
    string? Layout,
    double? MaxQuaternionNormError,
    string Status,
    string? RawOutput = null,
    string? SidecarOutput = null);

static class RootMotionSchema
{
    public static readonly string[] HumanoidTrackNames =
    [
        "MotionT.x", "MotionT.y", "MotionT.z",
        "MotionQ.x", "MotionQ.y", "MotionQ.z", "MotionQ.w",
        "RootT.x", "RootT.y", "RootT.z",
        "RootQ.x", "RootQ.y", "RootQ.z", "RootQ.w",
        "LeftFootT.x", "LeftFootT.y", "LeftFootT.z",
        "LeftFootQ.x", "LeftFootQ.y", "LeftFootQ.z", "LeftFootQ.w",
        "RightFootT.x", "RightFootT.y", "RightFootT.z",
        "RightFootQ.x", "RightFootQ.y", "RightFootQ.z", "RightFootQ.w",
    ];

    public static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
    };
}
