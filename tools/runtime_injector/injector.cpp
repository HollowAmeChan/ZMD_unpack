#include <windows.h>

#include <iostream>
#include <string>

int wmain(int argc, wchar_t** argv) {
    if (argc != 3) {
        std::wcerr << L"usage: injector <pid> <dll-path>\n";
        return 2;
    }

    const DWORD process_id = std::stoul(argv[1]);
    const std::wstring dll_path = argv[2];
    const SIZE_T path_bytes = (dll_path.size() + 1) * sizeof(wchar_t);

    HANDLE process = OpenProcess(
        PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
            PROCESS_VM_WRITE | PROCESS_VM_READ,
        FALSE, process_id);
    if (process == nullptr) {
        std::wcerr << L"OpenProcess failed: " << GetLastError() << L"\n";
        return 3;
    }

    void* remote_path = VirtualAllocEx(
        process, nullptr, path_bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (remote_path == nullptr) {
        std::wcerr << L"VirtualAllocEx failed: " << GetLastError() << L"\n";
        CloseHandle(process);
        return 4;
    }

    if (!WriteProcessMemory(process, remote_path, dll_path.c_str(), path_bytes, nullptr)) {
        std::wcerr << L"WriteProcessMemory failed: " << GetLastError() << L"\n";
        VirtualFreeEx(process, remote_path, 0, MEM_RELEASE);
        CloseHandle(process);
        return 5;
    }

    auto load_library = reinterpret_cast<LPTHREAD_START_ROUTINE>(
        GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "LoadLibraryW"));
    HANDLE thread = CreateRemoteThread(
        process, nullptr, 0, load_library, remote_path, 0, nullptr);
    if (thread == nullptr) {
        std::wcerr << L"CreateRemoteThread failed: " << GetLastError() << L"\n";
        VirtualFreeEx(process, remote_path, 0, MEM_RELEASE);
        CloseHandle(process);
        return 6;
    }

    const DWORD wait = WaitForSingleObject(thread, 30000);
    DWORD module_result = 0;
    GetExitCodeThread(thread, &module_result);
    std::wcout << L"wait=" << wait << L" module_result=0x" << std::hex << module_result << L"\n";

    CloseHandle(thread);
    VirtualFreeEx(process, remote_path, 0, MEM_RELEASE);
    CloseHandle(process);
    return wait == WAIT_OBJECT_0 && module_result != 0 ? 0 : 7;
}
