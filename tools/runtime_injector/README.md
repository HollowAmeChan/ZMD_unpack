# Runtime Injector (Experimental)

This native component is retained as a reproducible experiment, not as the stable
extraction path. It contains:

- `endfield_injector.exe`: a minimal `OpenProcess`/`LoadLibraryW` injector.
- `EndfieldProbe.dll`: an IL2CPP probe that calls the real
  `UnityEngine.AssetBundle.LoadFromFile` and records asset names.

On the current protected work-copy process, `OpenProcess` returns Win32 error 5
even with an elevated caller. That is recorded evidence. Do not claim this route
works until a future run produces `probe_complete` in the target process log.
The source remains tracked so the experiment can be rebuilt and audited.
