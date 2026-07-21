#include <windows.h>

#include <filesystem>

namespace {

HMODULE self_module = nullptr;

DWORD WINAPI LoadProbe(void* module) {
    wchar_t path[32768]{};
    const DWORD length = GetModuleFileNameW(static_cast<HMODULE>(module), path, _countof(path));
    if (length == 0 || length >= _countof(path)) return 1;
    const std::filesystem::path directory =
        std::filesystem::path(std::wstring(path, length)).parent_path();
    const std::filesystem::path probe = directory / L"EndfieldProbe.dll";
    return LoadLibraryW(probe.c_str()) == nullptr ? 2 : 0;
}

}  // namespace

BOOL WINAPI DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        self_module = module;
        DisableThreadLibraryCalls(module);
        HANDLE marker = CreateFileW(
            L"base_proxy_loaded.marker", GENERIC_WRITE, FILE_SHARE_READ, nullptr,
            CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (marker != INVALID_HANDLE_VALUE) CloseHandle(marker);
        HANDLE thread = CreateThread(nullptr, 0, LoadProbe, module, 0, nullptr);
        if (thread != nullptr) CloseHandle(thread);
    }
    return TRUE;
}
