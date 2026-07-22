using System.Runtime.InteropServices;

const string gameAssembly = "GameAssembly.dll";

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_set_data_dir")]
static extern void SetDataDir([MarshalAs(UnmanagedType.LPStr)] string path);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_set_persistent_path")]
static extern void SetPersistentPath([MarshalAs(UnmanagedType.LPStr)] string path);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_set_temp_dir")]
static extern void SetTempDir([MarshalAs(UnmanagedType.LPStr)] string path);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_init")]
static extern IntPtr Init([MarshalAs(UnmanagedType.LPStr)] string domainName);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_thread_attach")]
static extern IntPtr ThreadAttach(IntPtr domain);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_domain_get_assemblies")]
static extern IntPtr GetAssemblies(IntPtr domain, out UIntPtr size);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_assembly_get_image")]
static extern IntPtr GetImage(IntPtr assembly);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_image_get_name")]
static extern IntPtr GetImageName(IntPtr image);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_image_get_class_count")]
static extern UIntPtr GetClassCount(IntPtr image);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_image_get_class")]
static extern IntPtr GetClass(IntPtr image, UIntPtr index);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_class_get_name")]
static extern IntPtr GetClassName(IntPtr klass);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_class_get_namespace")]
static extern IntPtr GetClassNamespace(IntPtr klass);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_class_get_methods")]
static extern IntPtr GetMethods(IntPtr klass, ref IntPtr iterator);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_method_get_name")]
static extern IntPtr GetMethodName(IntPtr method);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_method_get_param_count")]
static extern UIntPtr GetParamCount(IntPtr method);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_method_get_param")]
static extern IntPtr GetParam(IntPtr method, UIntPtr index);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_method_get_return_type")]
static extern IntPtr GetReturnType(IntPtr method);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_type_get_name")]
static extern IntPtr GetTypeName(IntPtr type);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_method_get_param_name")]
static extern IntPtr GetParamName(IntPtr method, UIntPtr index);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_class_get_fields")]
static extern IntPtr GetFields(IntPtr klass, ref IntPtr iterator);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_field_get_name")]
static extern IntPtr GetFieldName(IntPtr field);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_field_get_type")]
static extern IntPtr GetFieldType(IntPtr field);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_field_get_offset")]
static extern int GetFieldOffset(IntPtr field);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_object_new")]
static extern IntPtr ObjectNew(IntPtr klass);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_runtime_invoke")]
static extern IntPtr RuntimeInvoke(IntPtr method, IntPtr instance, IntPtr parameters, out IntPtr exception);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_array_new")]
static extern IntPtr ArrayNew(IntPtr elementClass, UIntPtr length);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_add_internal_call")]
static extern void AddInternalCall([MarshalAs(UnmanagedType.LPStr)] string name, IntPtr method);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_string_new")]
static extern IntPtr StringNew([MarshalAs(UnmanagedType.LPStr)] string value);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_object_get_class")]
static extern IntPtr ObjectGetClass(IntPtr instance);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_class_get_parent")]
static extern IntPtr GetClassParent(IntPtr klass);

[DllImport(gameAssembly, CallingConvention = CallingConvention.Cdecl, EntryPoint = "il2cpp_field_get_value")]
static extern void GetFieldValue(IntPtr instance, IntPtr field, IntPtr output);

[DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
static extern IntPtr GetModuleHandle(string moduleName);

static string NativeString(IntPtr pointer) => Marshal.PtrToStringAnsi(pointer) ?? "<null>";

static string ManagedString(IntPtr pointer)
{
    if (pointer == IntPtr.Zero) return "<null>";
    int length = Marshal.ReadInt32(pointer, 0x10);
    return length is < 0 or > 1_000_000 ? $"<bad-string length={length}>" : Marshal.PtrToStringUni(pointer + 0x14, length) ?? "<null>";
}

static string NativeMethodPointer(IntPtr method)
{
    // Newer IL2CPP MethodInfo layouts place the native entry point after
    // auxiliary metadata. Prefer a slot that falls inside GameAssembly.
    long baseAddress = GetModuleHandle(gameAssembly).ToInt64();
    for (int offset = 0; offset <= 0x80; offset += IntPtr.Size)
    {
        long candidate = Marshal.ReadIntPtr(method, offset).ToInt64();
        if (candidate >= baseAddress && candidate - baseAddress < 0x20000000)
            return $" native=0x{candidate:x} rva=0x{candidate - baseAddress:x} slot=0x{offset:x}";
    }
    return " native=<unresolved>";
}

if (args.Length < 1)
{
    Console.Error.WriteLine("usage: probe <game-root>");
    return 2;
}

string gameRoot = Path.GetFullPath(args[0]);
string mode = args.Length >= 2 ? args[1] : "";
string classNeedle = mode.StartsWith("--", StringComparison.Ordinal) ? "" : mode;
IntPtr unityPlayer = IntPtr.Zero;
if (mode.Equals("--load-file", StringComparison.OrdinalIgnoreCase))
{
    if (args.Any(arg => arg.Equals("--preload-base", StringComparison.OrdinalIgnoreCase)))
    {
        IntPtr endfieldBase = NativeLibrary.Load(Path.Combine(gameRoot, "EndfieldBase.dll"));
        Console.WriteLine($"endfieldBase=0x{endfieldBase.ToInt64():x}");
    }
    unityPlayer = NativeLibrary.Load(Path.Combine(gameRoot, "UnityPlayer.dll"));
    Console.WriteLine($"unityPlayerBase=0x{unityPlayer.ToInt64():x}");
}
// This build keeps metadata under Endfield_Data/il2cpp_data/Metadata rather
// than the stock Endfield_Data/Metadata location expected by libil2cpp.
string dataDir = Path.Combine(gameRoot, "Endfield_Data", "il2cpp_data");
string scratch = Environment.GetEnvironmentVariable("ENDFIELD_PROBE_SCRATCH")
    ?? Path.Combine(Path.GetTempPath(), "EndfieldRuntimeProbe");
scratch = Path.GetFullPath(scratch);
Directory.CreateDirectory(scratch);
SetDataDir(dataDir);
SetPersistentPath(Path.Combine(scratch, "persistent"));
SetTempDir(Path.Combine(scratch, "temp"));
Directory.CreateDirectory(Path.Combine(scratch, "persistent"));
Directory.CreateDirectory(Path.Combine(scratch, "temp"));

IntPtr domain = Init("EndfieldRuntimeProbe");
Console.WriteLine($"domain=0x{domain.ToInt64():x}");
Console.WriteLine($"gameAssemblyBase=0x{GetModuleHandle(gameAssembly).ToInt64():x}");
if (domain == IntPtr.Zero)
    return 1;
ThreadAttach(domain);

IntPtr assemblies = GetAssemblies(domain, out UIntPtr assemblyCount);
Console.WriteLine($"assemblies={assemblyCount}");
IntReturnStub batchCountStub = static () => 16;
if (mode.Equals("--load-file", StringComparison.OrdinalIgnoreCase))
{
    AddInternalCall(
        "UnityEngine.AssetBundle::GetBatchLoadFromFileIntegrateMaxCount_Internal()",
        Marshal.GetFunctionPointerForDelegate(batchCountStub));
    AddInternalCall(
        "UnityEngine.AssetBundle::LoadFromFile_Internal(System.String,System.UInt32,System.UInt64)",
        unityPlayer + 0x2220A0);
}
IntPtr xxClass = IntPtr.Zero;
IntPtr xxCtor = IntPtr.Zero;
IntPtr xxTransform = IntPtr.Zero;
IntPtr byteClass = IntPtr.Zero;
IntPtr assetBundleLoadFromFile = IntPtr.Zero;
for (ulong i = 0; i < assemblyCount.ToUInt64(); i++)
{
    IntPtr assembly = Marshal.ReadIntPtr(assemblies, checked((int)(i * (ulong)IntPtr.Size)));
    IntPtr image = GetImage(assembly);
    string imageName = Marshal.PtrToStringAnsi(GetImageName(image)) ?? "<null>";
    Console.WriteLine($"IMAGE {imageName} classes={GetClassCount(image)}");
    if (imageName.Equals("mscorlib.dll", StringComparison.OrdinalIgnoreCase))
    {
        // System.Byte is the element class needed by il2cpp_array_new.
        byteClass = FindClass(image, "System", "Byte");
    }
    if (!string.IsNullOrEmpty(classNeedle))
    {
        // With an explicit class filter, inspect every image rather than only
        // the game assemblies selected by the default diagnostic pass.
    }
    else if (!imageName.Contains("Beyond", StringComparison.OrdinalIgnoreCase)
        && !imageName.Contains("Manifest", StringComparison.OrdinalIgnoreCase)
        && !imageName.Contains("Unsafe", StringComparison.OrdinalIgnoreCase)
        && !imageName.Contains("AssetBundleModule", StringComparison.OrdinalIgnoreCase))
        continue;
    ulong classCount = GetClassCount(image).ToUInt64();
    for (ulong classIndex = 0; classIndex < classCount; classIndex++)
    {
        IntPtr klass = GetClass(image, (UIntPtr)classIndex);
        if (klass == IntPtr.Zero) continue;
        string ns = Marshal.PtrToStringAnsi(GetClassNamespace(klass)) ?? "";
        string name = Marshal.PtrToStringAnsi(GetClassName(klass)) ?? "";
        if (ns == "UnityEngine" && name == "AssetBundle")
        {
            IntPtr assetIterator = IntPtr.Zero;
            while (true)
            {
                IntPtr assetMethod = GetMethods(klass, ref assetIterator);
                if (assetMethod == IntPtr.Zero) break;
                if (NativeString(GetMethodName(assetMethod)) == "LoadFromFile"
                    && GetParamCount(assetMethod).ToUInt64() == 1)
                {
                    assetBundleLoadFromFile = assetMethod;
                    Console.WriteLine($"FOUND_ASSETBUNDLE_LOAD param={NativeString(GetTypeName(GetParam(assetMethod, UIntPtr.Zero)))}");
                }
            }
        }
        if (ns == "Beyond.XXEnc" && name == "XXE1")
            xxClass = klass;
        if (!string.IsNullOrEmpty(classNeedle) && !name.Contains(classNeedle, StringComparison.OrdinalIgnoreCase))
            continue;
        if (string.IsNullOrEmpty(classNeedle)
            && !name.Contains("XX", StringComparison.OrdinalIgnoreCase)
            && !name.Contains("Manifest", StringComparison.OrdinalIgnoreCase)
            && !name.Contains("VFS", StringComparison.OrdinalIgnoreCase))
            continue;
        Console.WriteLine($"CLASS {ns}.{name}");
        IntPtr fieldIterator = IntPtr.Zero;
        while (true)
        {
            IntPtr field = GetFields(klass, ref fieldIterator);
            if (field == IntPtr.Zero) break;
            Console.WriteLine($"  FIELD {NativeString(GetFieldName(field))} type={NativeString(GetTypeName(GetFieldType(field)))} offset=0x{GetFieldOffset(field):x}");
        }
        IntPtr iterator = IntPtr.Zero;
        while (true)
        {
            IntPtr method = GetMethods(klass, ref iterator);
            if (method == IntPtr.Zero) break;
            string methodName = NativeString(GetMethodName(method));
            if (ns == "Beyond.XXEnc" && name == "XXE1")
            {
                if (methodName == ".ctor" && GetParamCount(method).ToUInt64() == 3) xxCtor = method;
                if (methodName == "TransformBytes" && GetParamCount(method).ToUInt64() == 1
                    && NativeString(GetTypeName(GetParam(method, UIntPtr.Zero))) == "System.Byte[]")
                    xxTransform = method;
            }
            ulong paramCount = GetParamCount(method).ToUInt64();
            var parameters = new List<string>();
            for (ulong parameterIndex = 0; parameterIndex < paramCount; parameterIndex++)
            {
                parameters.Add($"{NativeString(GetParamName(method, (UIntPtr)parameterIndex))}:{NativeString(GetTypeName(GetParam(method, (UIntPtr)parameterIndex)))}");
            }
            bool nativeInteresting = ns.Contains("VFS", StringComparison.OrdinalIgnoreCase)
                || ns.Contains("Manifest", StringComparison.OrdinalIgnoreCase)
                || name.Contains("Bundle", StringComparison.OrdinalIgnoreCase);
            string native = nativeInteresting ? NativeMethodPointer(method) : "";
            Console.WriteLine($"  METHOD {methodName}({string.Join(", ", parameters)}) -> {NativeString(GetTypeName(GetReturnType(method)))} ptr=0x{method.ToInt64():x}{native}");
        }
    }
}

if (mode.Equals("--decrypt", StringComparison.OrdinalIgnoreCase))
{
    if (args.Length < 3) throw new ArgumentException("--decrypt requires an input file");
    if (xxClass == IntPtr.Zero || xxCtor == IntPtr.Zero || xxTransform == IntPtr.Zero || byteClass == IntPtr.Zero)
        throw new InvalidOperationException("XXE1 or System.Byte was not found");
    byte[] input = File.ReadAllBytes(args[2]);
    byte[] key = Convert.FromHexString("E95B317AC4F828569D23A86BF271DCB53E846FA75C924D671DBA8E38F4CA52E1");
    byte[] nonce = new byte[12];
    GCHandle keyHandle = GCHandle.Alloc(key, GCHandleType.Pinned);
    GCHandle nonceHandle = GCHandle.Alloc(nonce, GCHandleType.Pinned);
    NativeReadOnlySpan keySpan = new() { Pointer = keyHandle.AddrOfPinnedObject(), Length = key.Length };
    NativeReadOnlySpan nonceSpan = new() { Pointer = nonceHandle.AddrOfPinnedObject(), Length = nonce.Length };
    IntPtr keySpanMemory = Marshal.AllocHGlobal(Marshal.SizeOf<NativeReadOnlySpan>());
    IntPtr nonceSpanMemory = Marshal.AllocHGlobal(Marshal.SizeOf<NativeReadOnlySpan>());
    IntPtr counterMemory = Marshal.AllocHGlobal(sizeof(uint));
    IntPtr parameterMemory = Marshal.AllocHGlobal(IntPtr.Size * 3);
    try
    {
        Marshal.StructureToPtr(keySpan, keySpanMemory, false);
        Marshal.StructureToPtr(nonceSpan, nonceSpanMemory, false);
        Marshal.WriteInt32(counterMemory, 1);
        Marshal.WriteIntPtr(parameterMemory, keySpanMemory);
        Marshal.WriteIntPtr(parameterMemory, IntPtr.Size, nonceSpanMemory);
        Marshal.WriteIntPtr(parameterMemory, IntPtr.Size * 2, counterMemory);
        IntPtr instance = ObjectNew(xxClass);
        IntPtr exception;
        RuntimeInvoke(xxCtor, instance, parameterMemory, out exception);
        if (exception != IntPtr.Zero) throw new InvalidOperationException($"XXE1 ctor threw 0x{exception.ToInt64():x}");
        Console.WriteLine($"XXE1_INSTANCE 0x{instance.ToInt64():x} state=0x{Marshal.ReadIntPtr(instance, 0x10).ToInt64():x} x=0x{Marshal.ReadIntPtr(instance, 0x20).ToInt64():x} tmp=0x{Marshal.ReadIntPtr(instance, 0x28).ToInt64():x} processed={Marshal.ReadByte(instance, 0x30)}");
        IntPtr array = ArrayNew(byteClass, (UIntPtr)input.Length);
        Marshal.Copy(input, 0, array + 0x20, input.Length);
        IntPtr arrayParameter = Marshal.AllocHGlobal(IntPtr.Size);
        try
        {
            Marshal.WriteIntPtr(arrayParameter, array);
            RuntimeInvoke(xxTransform, instance, arrayParameter, out exception);
            if (exception != IntPtr.Zero) throw new InvalidOperationException($"XXE1 TransformBytes threw 0x{exception.ToInt64():x}");
        }
        finally { Marshal.FreeHGlobal(arrayParameter); }
        byte[] output = new byte[input.Length];
        Marshal.Copy(array + 0x20, output, 0, output.Length);
        string destination = Path.Combine(Path.GetDirectoryName(args[2])!, Path.GetFileNameWithoutExtension(args[2]) + ".xxe1.bin");
        File.WriteAllBytes(destination, output);
        Console.WriteLine($"XXE1_OUTPUT {destination} md5={Convert.ToHexString(System.Security.Cryptography.MD5.HashData(output))}");
    }
    finally
    {
        Marshal.FreeHGlobal(keySpanMemory);
        Marshal.FreeHGlobal(nonceSpanMemory);
        Marshal.FreeHGlobal(counterMemory);
        Marshal.FreeHGlobal(parameterMemory);
        keyHandle.Free();
        nonceHandle.Free();
    }
}

if (mode.Equals("--load-file", StringComparison.OrdinalIgnoreCase))
{
    if (args.Length < 3) throw new ArgumentException("--load-file requires a path");
    if (assetBundleLoadFromFile == IntPtr.Zero) throw new InvalidOperationException("AssetBundle.LoadFromFile(string) not found");
    IntPtr pathParameter = Marshal.AllocHGlobal(IntPtr.Size);
    try
    {
        Marshal.WriteIntPtr(pathParameter, StringNew(args[2]));
        IntPtr result = RuntimeInvoke(assetBundleLoadFromFile, IntPtr.Zero, pathParameter, out IntPtr exception);
        Console.WriteLine($"ASSETBUNDLE_LOAD result=0x{result.ToInt64():x} exception=0x{exception.ToInt64():x}");
        if (exception != IntPtr.Zero) DescribeException(exception, 0);
    }
    finally { Marshal.FreeHGlobal(pathParameter); }
}

return 0;

static IntPtr FindClass(IntPtr image, string @namespace, string name)
{
    ulong count = GetClassCount(image).ToUInt64();
    for (ulong index = 0; index < count; index++)
    {
        IntPtr klass = GetClass(image, (UIntPtr)index);
        if (klass == IntPtr.Zero) continue;
        if (NativeString(GetClassNamespace(klass)) == @namespace && NativeString(GetClassName(klass)) == name)
            return klass;
    }
    return IntPtr.Zero;
}

static void DescribeException(IntPtr exception, int depth)
{
    if (exception == IntPtr.Zero || depth > 8) return;
    IntPtr klass = ObjectGetClass(exception);
    Console.WriteLine($"EXCEPTION depth={depth} type={NativeString(GetClassNamespace(klass))}.{NativeString(GetClassName(klass))} ptr=0x{exception.ToInt64():x}");
    IntPtr valueMemory = Marshal.AllocHGlobal(IntPtr.Size);
    try
    {
        for (IntPtr current = klass; current != IntPtr.Zero; current = GetClassParent(current))
        {
            IntPtr iterator = IntPtr.Zero;
            while (true)
            {
                IntPtr field = GetFields(current, ref iterator);
                if (field == IntPtr.Zero) break;
                string name = NativeString(GetFieldName(field));
                string type = NativeString(GetTypeName(GetFieldType(field)));
                if (!type.Equals("System.String", StringComparison.Ordinal)
                    && !type.EndsWith("Exception", StringComparison.Ordinal))
                    continue;
                Marshal.WriteIntPtr(valueMemory, IntPtr.Zero);
                GetFieldValue(exception, field, valueMemory);
                IntPtr value = Marshal.ReadIntPtr(valueMemory);
                if (value == IntPtr.Zero) continue;
                if (type == "System.String")
                    Console.WriteLine($"EXCEPTION_FIELD depth={depth} owner={NativeString(GetClassName(current))} name={name} value={ManagedString(value)}");
                else
                {
                    Console.WriteLine($"EXCEPTION_FIELD depth={depth} owner={NativeString(GetClassName(current))} name={name} ptr=0x{value.ToInt64():x}");
                    DescribeException(value, depth + 1);
                }
            }
        }
    }
    finally { Marshal.FreeHGlobal(valueMemory); }
}

[StructLayout(LayoutKind.Sequential)]
struct NativeReadOnlySpan
{
    public IntPtr Pointer;
    public int Length;
}

[UnmanagedFunctionPointer(CallingConvention.Cdecl)]
delegate int IntReturnStub();
