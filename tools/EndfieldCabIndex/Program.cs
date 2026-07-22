using AnimeStudio;
using System.Text.Json;

if (args.Length != 2)
{
    Console.Error.WriteLine("Usage: EndfieldCabIndex <bundle-or-directory> <report.json>");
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

var assetFiles = manager.assetsFileList
    .OrderBy(file => file.fileName, StringComparer.OrdinalIgnoreCase)
    .ThenBy(file => file.originalPath, StringComparer.OrdinalIgnoreCase)
    .Select(file => new
    {
        cab = file.fileName,
        bundle = file.originalPath,
        object_count = file.Objects.Count,
        externals = file.m_Externals
            .Select(external => external.fileName)
            .OrderBy(name => name, StringComparer.OrdinalIgnoreCase)
            .ToArray(),
    })
    .ToArray();
var report = new
{
    schema = "endfield-cab-index-v1",
    input,
    bundle_count = bundles.Length,
    loaded_asset_file_count = assetFiles.Length,
    asset_files = assetFiles,
};

Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
File.WriteAllText(reportPath, JsonSerializer.Serialize(
    report,
    new JsonSerializerOptions { WriteIndented = true }));
Console.WriteLine(
    $"bundles={bundles.Length} asset_files={assetFiles.Length} report={reportPath}");
return 0;
