using System.IO;

namespace FModel.Settings
{
    // The upstream renderer only needs this setting to place ImGui's layout file.
    public sealed class UserSettings
    {
        public static UserSettings Default { get; } = new();
        public string OutputDirectory { get; set; } = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "EndfieldWorkspace");
    }
}
