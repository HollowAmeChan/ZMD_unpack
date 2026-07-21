# Startup Probe Proxy

This is an isolated-work-copy bridge for clients whose protected launcher rejects
post-start process handles. The current Endfield load order brings `HGP.dll` in
before `GameAssembly.dll`. The workflow is:

1. Copy the original `HGP.dll` to `HGP_real.dll` inside a work-only runtime copy.
2. Place this proxy as `HGP.dll` and place `EndfieldProbe.dll` beside it.
3. Launch the unchanged copied `Endfield.exe` normally.

The five named exports are forwarded to `HGP.real.dll`; a new thread loads the
IL2CPP probe after the loader lock is released. This code must never replace the
original installation's `HGP.dll`.

## System dependency proxy experiment

`version.dll` is loaded early by the protected launcher and is not one of the
game's signed core modules. The generated proxy preserves all named exports,
including existing PE forwarders, forwards normal functions to a work-copy
`version_real.dll`, and starts the probe from `DllMain`. Generate the `.def` and
import library with `scripts/generate_forwarder_def.py` before configuring CMake.
This remains evidence collection only: the proxy has not restored the Unity
load chain or produced an animation export.
