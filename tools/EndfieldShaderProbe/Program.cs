using AnimeStudio;
using System.Security.Cryptography;
using System.Text.Json;

if (args.Length != 2)
{
    Console.Error.WriteLine("Usage: EndfieldShaderProbe <bundle-or-directory> <report.json>");
    return 2;
}

var input = Path.GetFullPath(args[0]);
var reportPath = Path.GetFullPath(args[1]);
var bundles = Directory.Exists(input)
    ? Directory.GetFiles(input, "*.ab", SearchOption.AllDirectories)
        .OrderBy(path => path, StringComparer.OrdinalIgnoreCase)
        .ToArray()
    : new[] { input };
if (bundles.Length == 0)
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
manager.LoadFiles(bundles);

var results = new List<object>();
foreach (var assetFile in manager.assetsFileList.OrderBy(file => file.fileName))
{
    foreach (var objectInfo in assetFile.m_Objects.Where(item => item.classID == 48))
    {
        var rawReader = new ObjectReader(assetFile.reader, assetFile, objectInfo, manager.Game);
        rawReader.Reset();
        var raw = rawReader.ReadBytes(checked((int)objectInfo.byteSize));
        var prefix = raw.AsSpan(0, Math.Min(raw.Length, 256));

        var reader = new ObjectReader(assetFile.reader, assetFile, objectInfo, manager.Game);
        var managerShader = assetFile.ObjectsDic.GetValueOrDefault(objectInfo.m_PathID) as Shader;
        Shader? shader = null;
        Exception? failure = null;
        try
        {
            shader = new Shader(reader);
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            failure = error;
        }

        results.Add(new
        {
            cab = assetFile.fileName,
            bundle = assetFile.originalPath,
            unity_version = assetFile.unityVersion,
            parsed_version = assetFile.version,
            path_id = objectInfo.m_PathID,
            byte_start = objectInfo.byteStart,
            byte_size = objectInfo.byteSize,
            sha256 = Convert.ToHexString(SHA256.HashData(raw)),
            prefix_hex = Convert.ToHexString(prefix),
            instantiated_by_manager = managerShader is not null,
            manager_name = managerShader?.Name,
            manager_property_count = managerShader?.m_ParsedForm?.m_PropInfo?.m_Props?.Count,
            manager_metadata_only = managerShader?.m_MetadataOnly,
            replay_succeeded = failure is null,
            replay_name = shader?.Name,
            replay_property_count = shader?.m_ParsedForm?.m_PropInfo?.m_Props?.Count,
            metadata_only = shader?.m_MetadataOnly,
            tail_parse_warning = shader?.m_TailParseWarning,
            tail_failure_relative_position = shader?.m_TailFailureRelativePosition,
            replay_position = reader.Position,
            replay_relative_position = reader.Position - objectInfo.byteStart,
            replay_remaining = reader.Remaining,
            exception_type = failure?.GetType().FullName,
            exception_message = failure?.Message,
            exception = failure?.ToString(),
        });
    }
}

var report = new
{
    schema = "endfield-shader-probe-v1",
    input,
    bundle_count = bundles.Length,
    loaded_asset_file_count = manager.assetsFileList.Count,
    shader_object_count = results.Count,
    shaders = results,
};
Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
File.WriteAllText(reportPath, JsonSerializer.Serialize(
    report,
    new JsonSerializerOptions { WriteIndented = true }));
Console.WriteLine(
    $"bundles={bundles.Length} asset_files={manager.assetsFileList.Count} " +
    $"shaders={results.Count} report={reportPath}");
return 0;
