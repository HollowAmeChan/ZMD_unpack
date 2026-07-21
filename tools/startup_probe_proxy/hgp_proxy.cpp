#include <windows.h>

#include <cstdint>
#include <filesystem>

extern "C" IMAGE_DOS_HEADER __ImageBase;

namespace {

HMODULE real_hgp = nullptr;

HMODULE RealHgp() {
    if (real_hgp != nullptr) return real_hgp;
    wchar_t path[32768]{};
    const DWORD length = GetModuleFileNameW(reinterpret_cast<HMODULE>(&__ImageBase), path, _countof(path));
    if (length == 0 || length >= _countof(path)) return nullptr;
    real_hgp = LoadLibraryW(
        (std::filesystem::path(std::wstring(path, length)).parent_path() / L"HGP_real.dll").c_str());
    return real_hgp;
}

using GenericHgpFn = std::uintptr_t (*)(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);

std::uintptr_t Forward(const char* name, std::uintptr_t a, std::uintptr_t b,
                       std::uintptr_t c, std::uintptr_t d) {
    HMODULE module = RealHgp();
    auto function = module == nullptr
        ? nullptr
        : reinterpret_cast<GenericHgpFn>(GetProcAddress(module, name));
    return function == nullptr ? 0 : function(a, b, c, d);
}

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

extern "C" __declspec(dllexport) std::uintptr_t GetConst(
    std::uintptr_t a = 0, std::uintptr_t b = 0, std::uintptr_t c = 0, std::uintptr_t d = 0) {
    return Forward("GetConst", a, b, c, d);
}

extern "C" __declspec(dllexport) std::uintptr_t NoteCache(
    std::uintptr_t a = 0, std::uintptr_t b = 0, std::uintptr_t c = 0, std::uintptr_t d = 0) {
    return Forward("NoteCache", a, b, c, d);
}

extern "C" __declspec(dllexport) std::uintptr_t ReverseStr(
    std::uintptr_t a = 0, std::uintptr_t b = 0, std::uintptr_t c = 0, std::uintptr_t d = 0) {
    return Forward("ReverseStr", a, b, c, d);
}

extern "C" __declspec(dllexport) std::uintptr_t Store(
    std::uintptr_t a = 0, std::uintptr_t b = 0, std::uintptr_t c = 0, std::uintptr_t d = 0) {
    return Forward("Store", a, b, c, d);
}

extern "C" __declspec(dllexport) std::uintptr_t TestFrom(
    std::uintptr_t a = 0, std::uintptr_t b = 0, std::uintptr_t c = 0, std::uintptr_t d = 0) {
    return Forward("TestFrom", a, b, c, d);
}

BOOL WINAPI DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        HANDLE marker = CreateFileW(
            L"hgp_proxy_loaded.marker", GENERIC_WRITE, FILE_SHARE_READ, nullptr,
            CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (marker != INVALID_HANDLE_VALUE) CloseHandle(marker);
        HANDLE thread = CreateThread(nullptr, 0, LoadProbe, module, 0, nullptr);
        if (thread != nullptr) CloseHandle(thread);
    }
    return TRUE;
}
