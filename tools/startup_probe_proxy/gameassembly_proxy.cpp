#include <windows.h>

#include <filesystem>

DWORD WINAPI LoadProbe(void* module) {
    wchar_t path[32768]{};
    const DWORD length = GetModuleFileNameW(static_cast<HMODULE>(module), path, _countof(path));
    if (length == 0 || length >= _countof(path)) return 1;
    const auto probe = std::filesystem::path(std::wstring(path, length)).parent_path() / L"EndfieldProbe.dll";
    return LoadLibraryW(probe.c_str()) == nullptr ? 2 : 0;
}

BOOL WINAPI DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        HANDLE marker = CreateFileW(
            L"startup_proxy_loaded.marker", GENERIC_WRITE, FILE_SHARE_READ, nullptr,
            CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (marker != INVALID_HANDLE_VALUE) CloseHandle(marker);
        HANDLE thread = CreateThread(nullptr, 0, LoadProbe, module, 0, nullptr);
        if (thread != nullptr) CloseHandle(thread);
    }
    return TRUE;
}
