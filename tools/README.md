# Tracked Tools

The repository tracks source and small configuration here. Large game copies,
downloaded upstream repositories, build trees, logs, and extracted resources stay
under ignored `work/`.

## Stable or verified

- `Il2CppRuntimeProbe/`: direct IL2CPP metadata and XXE1 runtime probe. Its
  `--decrypt` sample path is verified against the Python ChaCha20 implementation.
- `../scripts/endfield_vfs.py`: VFS v4 parser/decryptor with unit tests.
- `../scripts/list_vfs_entries.py`: index-only size/path listing for choosing a
  small representative Bundle or animation candidate before payload extraction.
- `../scripts/probe_inner_bundle.py`: read-only signature/CAB/asset-string report
  for the custom inner `.ab` layer.
- `../scripts/manifest_strings.py`: Brotli manifest string/path evidence tool.
- `../scripts/pe_exports.py`: dependency-free PE export parser.
- `../scripts/unity_icall_table.py`: relocates Unity internal-call name/function
  tables from a marker string; tested with a synthetic PE and the current
  UnityPlayer.dll.
- `../scripts/prepare_runtime_copy.ps1`: copies a runtime shell into `work/` and
  creates a read-only `Endfield_Data` junction without writing the source install.

## Experimental

`runtime_injector/` contains the native process injector and managed-call probe.
The current protected process rejects `OpenProcess` with error 5, so this directory
is an auditable experiment rather than a claimed extraction path.
