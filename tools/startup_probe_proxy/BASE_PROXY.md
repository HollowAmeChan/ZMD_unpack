## EndfieldBase proxy

The launcher imports ordinal 1 from `EndfieldBase.dll`. For a work-only copy, the
proxy keeps that ordinal, loads `real\EndfieldBase.dll`, and calls its ordinal 1;
the proxy's background thread loads `EndfieldProbe.dll` while the real protection
shell continues to initialize UnityPlayer. This is the preferred startup bridge
when post-start handles are protected. Keep the original DLL untouched.
