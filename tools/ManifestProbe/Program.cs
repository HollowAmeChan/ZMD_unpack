using System.IO.Compression;

if (args.Length is < 1 or > 2)
{
    Console.Error.WriteLine("usage: ManifestProbe <manifest.hgmmap> [output.bin]");
    return 2;
}

var inputPath = Path.GetFullPath(args[0]);
var data = await File.ReadAllBytesAsync(inputPath);
Console.WriteLine($"input={inputPath} bytes={data.Length}");

var found = false;
for (var offset = 0; offset < Math.Min(128, data.Length); offset++)
{
    try
    {
        await using var source = new MemoryStream(data, offset, data.Length - offset, writable: false);
        await using var brotli = new BrotliStream(source, CompressionMode.Decompress);
        await using var output = new MemoryStream();
        await brotli.CopyToAsync(output);
        if (output.Length == 0)
        {
            continue;
        }

        found = true;
        Console.WriteLine($"brotli_offset={offset} output_bytes={output.Length}");
        if (args.Length == 2)
        {
            var outputPath = Path.GetFullPath(args[1]);
            Directory.CreateDirectory(Path.GetDirectoryName(outputPath)!);
            await File.WriteAllBytesAsync(outputPath, output.ToArray());
            Console.WriteLine($"output={outputPath}");
        }
        break;
    }
    catch (Exception) when (offset < 128)
    {
        // Most offsets are expected to fail; this probe only reports a hit.
    }
}

if (!found)
{
    Console.WriteLine("brotli_direct=false");
}

return 0;
