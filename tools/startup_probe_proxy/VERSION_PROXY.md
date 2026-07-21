## System dependency proxy experiment

`version.dll` is loaded early by the protected launcher and is not one of the
game's signed core modules. The generated proxy preserves all 17 named exports:
normal functions forward to a work-copy `version_real.dll`, while the two
existing `KERNEL32.*` forwarders remain unchanged. A background thread starts
`EndfieldProbe.dll` after `DllMain` returns. This is an isolated experiment; the
original Windows DLL is never replaced.

Observed in `work/full_runtime_versionproxy`:

- `startup_proxy_loaded.marker` was created and `version.dll` plus
  `EndfieldProbe.dll` appeared in the target module list.
- `probe.log` reached `probe_start`, then after the 60-second wait recorded
  `GameAssembly.dll not loaded`.

The proxy proves an early in-process execution point, but it does not bypass the
protected launcher's decision to withhold Unity/IL2CPP modules.
