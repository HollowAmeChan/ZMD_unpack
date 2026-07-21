## GameAssembly forwarder

`generate_forwarder_def.py` emits a complete named-export forwarder table from the
installed `GameAssembly.dll`. The work-copy recipe renames that file to
`GameAssembly_real.dll`, installs the generated proxy as `GameAssembly.dll`, and
places `EndfieldProbe.dll` beside it. Unity's normal loader then resolves every
IL2CPP export through the proxy while the proxy thread starts the probe. This is
kept separate from the protected launcher experiments because it runs after
UnityPlayer initialization and does not alter the original installation.
