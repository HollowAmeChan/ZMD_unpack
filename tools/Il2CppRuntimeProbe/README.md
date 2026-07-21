# IL2CPP Runtime Probe

This probe is the verified, read-only metadata path for the Endfield client.
It loads `GameAssembly.dll` from an isolated host, points IL2CPP at
`Endfield_Data\il2cpp_data`, and enumerates assemblies, classes, methods, and fields.
The `--decrypt` mode also invokes `Common.Beyond.XXEnc.XXE1` and was checked against the
Python ChaCha20 implementation and the known VFS sample hash.

`--load-file` is a diagnostic experiment that registers the discovered
`UnityEngine.AssetBundle` internal calls. It requires a real UnityPlayer runtime;
the bare IL2CPP host alone is intentionally not described as a working AssetBundle
loader.

Build from PowerShell with the repository-local NuGet configuration:

```powershell
dotnet publish .\tools\Il2CppRuntimeProbe\Il2CppRuntimeProbe.csproj `
  -c Release -o .\work\il2cpp_runtime_probe\publish --configfile .\tools\Il2CppRuntimeProbe\NuGet.Config
```

The original game directory is read-only by convention. Use a separate scratch
directory and pass the installed game root as the first argument. Set
`ENDFIELD_PROBE_SCRATCH` when the default `%TEMP%\EndfieldRuntimeProbe` location is
not suitable.
