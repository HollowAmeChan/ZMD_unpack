#include <windows.h>

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>

namespace {

HMODULE self_module = nullptr;

using domain_get_fn = void* (*)();
using thread_attach_fn = void* (*)(void*);
using domain_get_assemblies_fn = void** (*)(void*, std::uintptr_t*);
using assembly_get_image_fn = void* (*)(void*);
using image_get_name_fn = const char* (*)(void*);
using class_from_name_fn = void* (*)(void*, const char*, const char*);
using class_get_methods_fn = void* (*)(void*, void**);
using method_get_name_fn = const char* (*)(void*);
using method_get_param_count_fn = std::uint32_t (*)(void*);
using string_new_fn = void* (*)(const char*);
using runtime_invoke_fn = void* (*)(void*, void*, void**, void**);
using object_get_class_fn = void* (*)(void*);
using class_get_name_fn = const char* (*)(void*);
using class_get_namespace_fn = const char* (*)(void*);

struct Api {
    domain_get_fn domain_get;
    thread_attach_fn thread_attach;
    domain_get_assemblies_fn domain_get_assemblies;
    assembly_get_image_fn assembly_get_image;
    image_get_name_fn image_get_name;
    class_from_name_fn class_from_name;
    class_get_methods_fn class_get_methods;
    method_get_name_fn method_get_name;
    method_get_param_count_fn method_get_param_count;
    string_new_fn string_new;
    runtime_invoke_fn runtime_invoke;
    object_get_class_fn object_get_class;
    class_get_name_fn class_get_name;
    class_get_namespace_fn class_get_namespace;
};

template <typename T>
T Resolve(HMODULE module, const char* name) {
    return reinterpret_cast<T>(GetProcAddress(module, name));
}

std::filesystem::path ModuleDirectory() {
    wchar_t path[32768]{};
    const DWORD length = GetModuleFileNameW(self_module, path, _countof(path));
    return std::filesystem::path(std::wstring(path, length)).parent_path();
}

void Log(std::ofstream& stream, const std::string& line) {
    stream << line << '\n';
    stream.flush();
}

std::string ManagedString(void* value) {
    if (value == nullptr) return "<null>";
    const auto* bytes = static_cast<const std::uint8_t*>(value);
    const std::int32_t length = *reinterpret_cast<const std::int32_t*>(bytes + 0x10);
    if (length < 0 || length > 1'000'000) return "<invalid-string>";
    const auto* chars = reinterpret_cast<const wchar_t*>(bytes + 0x14);
    if (length == 0) return {};
    const int required = WideCharToMultiByte(CP_UTF8, 0, chars, length, nullptr, 0, nullptr, nullptr);
    std::string output(required, '\0');
    WideCharToMultiByte(CP_UTF8, 0, chars, length, output.data(), required, nullptr, nullptr);
    return output;
}

void LogException(std::ofstream& stream, const Api& api, void* exception) {
    if (exception == nullptr) return;
    void* klass = api.object_get_class(exception);
    Log(stream, std::string("exception=") + api.class_get_namespace(klass) + "." + api.class_get_name(klass));
}

void* FindMethod(const Api& api, void* klass, const char* name, std::uint32_t params) {
    void* iterator = nullptr;
    while (void* method = api.class_get_methods(klass, &iterator)) {
        if (std::string(api.method_get_name(method)) == name &&
            api.method_get_param_count(method) == params) {
            return method;
        }
    }
    return nullptr;
}

DWORD WINAPI ProbeThread(void*) {
    const std::filesystem::path directory = ModuleDirectory();
    std::ofstream log(directory / "probe.log", std::ios::app);
    Log(log, "probe_start");

    HMODULE game_assembly = nullptr;
    for (int attempt = 0; attempt < 600 && game_assembly == nullptr; ++attempt) {
        game_assembly = GetModuleHandleW(L"GameAssembly.dll");
        Sleep(100);
    }
    if (game_assembly == nullptr) {
        Log(log, "GameAssembly.dll not loaded");
        return 1;
    }

    const Api api{
        Resolve<domain_get_fn>(game_assembly, "il2cpp_domain_get"),
        Resolve<thread_attach_fn>(game_assembly, "il2cpp_thread_attach"),
        Resolve<domain_get_assemblies_fn>(game_assembly, "il2cpp_domain_get_assemblies"),
        Resolve<assembly_get_image_fn>(game_assembly, "il2cpp_assembly_get_image"),
        Resolve<image_get_name_fn>(game_assembly, "il2cpp_image_get_name"),
        Resolve<class_from_name_fn>(game_assembly, "il2cpp_class_from_name"),
        Resolve<class_get_methods_fn>(game_assembly, "il2cpp_class_get_methods"),
        Resolve<method_get_name_fn>(game_assembly, "il2cpp_method_get_name"),
        Resolve<method_get_param_count_fn>(game_assembly, "il2cpp_method_get_param_count"),
        Resolve<string_new_fn>(game_assembly, "il2cpp_string_new"),
        Resolve<runtime_invoke_fn>(game_assembly, "il2cpp_runtime_invoke"),
        Resolve<object_get_class_fn>(game_assembly, "il2cpp_object_get_class"),
        Resolve<class_get_name_fn>(game_assembly, "il2cpp_class_get_name"),
        Resolve<class_get_namespace_fn>(game_assembly, "il2cpp_class_get_namespace"),
    };
    if (api.domain_get == nullptr || api.runtime_invoke == nullptr) {
        Log(log, "required il2cpp exports missing");
        return 2;
    }

    void* domain = nullptr;
    std::uintptr_t assembly_count = 0;
    void** assemblies = nullptr;
    for (int attempt = 0; attempt < 1200; ++attempt) {
        domain = api.domain_get();
        if (domain != nullptr) {
            assemblies = api.domain_get_assemblies(domain, &assembly_count);
            if (assemblies != nullptr && assembly_count > 0) break;
        }
        Sleep(100);
    }
    if (assemblies == nullptr || assembly_count == 0) {
        Log(log, "il2cpp domain not ready");
        return 3;
    }
    api.thread_attach(domain);
    Log(log, "assemblies=" + std::to_string(assembly_count));

    void* asset_bundle_class = nullptr;
    for (std::uintptr_t index = 0; index < assembly_count; ++index) {
        void* image = api.assembly_get_image(assemblies[index]);
        const char* image_name = api.image_get_name(image);
        if (image_name != nullptr && std::string(image_name) == "UnityEngine.AssetBundleModule.dll") {
            asset_bundle_class = api.class_from_name(image, "UnityEngine", "AssetBundle");
            break;
        }
    }
    if (asset_bundle_class == nullptr) {
        Log(log, "UnityEngine.AssetBundle class missing");
        return 4;
    }

    void* load_from_file = FindMethod(api, asset_bundle_class, "LoadFromFile", 1);
    void* get_all_asset_names = FindMethod(api, asset_bundle_class, "GetAllAssetNames", 0);
    if (load_from_file == nullptr || get_all_asset_names == nullptr) {
        Log(log, "AssetBundle methods missing");
        return 5;
    }

    std::ifstream request(directory / "probe_bundle.txt");
    std::string bundle_path;
    std::getline(request, bundle_path);
    if (bundle_path.empty()) {
        Log(log, "probe_bundle.txt is empty");
        return 6;
    }
    Log(log, "load=" + bundle_path);

    void* managed_path = api.string_new(bundle_path.c_str());
    void* parameters[] = {managed_path};
    void* exception = nullptr;
    void* bundle = api.runtime_invoke(load_from_file, nullptr, parameters, &exception);
    LogException(log, api, exception);
    if (exception != nullptr || bundle == nullptr) {
        Log(log, "bundle=<null>");
        return 7;
    }
    Log(log, "bundle=loaded");

    exception = nullptr;
    void* names = api.runtime_invoke(get_all_asset_names, bundle, nullptr, &exception);
    LogException(log, api, exception);
    if (exception != nullptr || names == nullptr) {
        Log(log, "asset_names=<null>");
        return 8;
    }

    const auto* array = static_cast<const std::uint8_t*>(names);
    const std::uintptr_t count = *reinterpret_cast<const std::uintptr_t*>(array + 0x18);
    Log(log, "asset_count=" + std::to_string(count));
    auto* values = reinterpret_cast<void* const*>(array + 0x20);
    for (std::uintptr_t index = 0; index < count; ++index) {
        Log(log, "asset[" + std::to_string(index) + "]=" + ManagedString(values[index]));
    }
    Log(log, "probe_complete");
    return 0;
}

}  // namespace

BOOL WINAPI DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        self_module = module;
        DisableThreadLibraryCalls(module);
        HANDLE thread = CreateThread(nullptr, 0, ProbeThread, nullptr, 0, nullptr);
        if (thread != nullptr) CloseHandle(thread);
    }
    return TRUE;
}
