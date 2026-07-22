using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

public static class EndfieldAnimationValidator
{
    public static void Run()
    {
        var reportPath = GetArgument("-validationReport");
        if (string.IsNullOrEmpty(reportPath))
        {
            Debug.LogError("Missing -validationReport argument.");
            EditorApplication.Exit(2);
            return;
        }

        var records = new List<ClipRecord>();
        var failures = new List<string>();
        foreach (var guid in AssetDatabase.FindAssets("t:AnimationClip", new[] { "Assets/Samples" }))
        {
            var assetPath = AssetDatabase.GUIDToAssetPath(guid);
            foreach (var clip in AssetDatabase.LoadAllAssetsAtPath(assetPath).OfType<AnimationClip>())
            {
                try
                {
                    records.Add(InspectClip(assetPath, clip));
                }
                catch (Exception error)
                {
                    failures.Add(assetPath + ": " + error);
                }
            }
        }

        var report = new ValidationReport
        {
            unityVersion = Application.unityVersion,
            projectPath = Directory.GetParent(Application.dataPath).FullName,
            clipCount = records.Count,
            failedClipCount = failures.Count,
            totalBindings = records.Sum(record => record.bindingCount),
            totalKeys = records.Sum(record => record.keyCount),
            unknownPathCount = records.Sum(record => record.unknownPathCount),
            nonFiniteValueCount = records.Sum(record => record.nonFiniteValueCount),
            clips = records.ToArray(),
            failures = failures.ToArray(),
        };
        Directory.CreateDirectory(Path.GetDirectoryName(reportPath));
        File.WriteAllText(reportPath, JsonUtility.ToJson(report, true));
        Debug.Log($"Validated {report.clipCount} clips, failures={report.failedClipCount}, " +
                  $"bindings={report.totalBindings}, keys={report.totalKeys}.");
        EditorApplication.Exit(
            report.failedClipCount == 0 && report.unknownPathCount == 0 && report.nonFiniteValueCount == 0
                ? 0
                : 1);
    }

    private static ClipRecord InspectClip(string assetPath, AnimationClip clip)
    {
        var bindings = AnimationUtility.GetCurveBindings(clip);
        var keyCount = 0;
        var nonFinite = 0;
        var unknownPaths = 0;
        var ikBindings = 0;
        var faceBindings = 0;
        var clothBindings = 0;
        foreach (var binding in bindings)
        {
            if (binding.path.Split('/').Any(part => part.StartsWith("path_", StringComparison.Ordinal)))
                unknownPaths++;
            var semantic = binding.path + "/" + binding.propertyName;
            if (semantic.IndexOf("IK", StringComparison.OrdinalIgnoreCase) >= 0)
                ikBindings++;
            if (semantic.IndexOf("face", StringComparison.OrdinalIgnoreCase) >= 0 ||
                semantic.IndexOf("eye", StringComparison.OrdinalIgnoreCase) >= 0 ||
                semantic.IndexOf("jaw", StringComparison.OrdinalIgnoreCase) >= 0 ||
                semantic.IndexOf("brow", StringComparison.OrdinalIgnoreCase) >= 0)
                faceBindings++;
            if (semantic.IndexOf("cloth", StringComparison.OrdinalIgnoreCase) >= 0 ||
                semantic.IndexOf("skirt", StringComparison.OrdinalIgnoreCase) >= 0 ||
                semantic.IndexOf("dress", StringComparison.OrdinalIgnoreCase) >= 0)
                clothBindings++;
            var curve = AnimationUtility.GetEditorCurve(clip, binding);
            if (curve == null)
                continue;
            keyCount += curve.length;
            nonFinite += curve.keys.Count(key =>
                !IsFinite(key.time) || !IsFinite(key.value) ||
                !IsFinite(key.inTangent) || !IsFinite(key.outTangent));
        }
        return new ClipRecord
        {
            assetPath = assetPath,
            name = clip.name,
            length = clip.length,
            frameRate = clip.frameRate,
            legacy = clip.legacy,
            humanMotion = clip.humanMotion,
            bindingCount = bindings.Length,
            keyCount = keyCount,
            unknownPathCount = unknownPaths,
            nonFiniteValueCount = nonFinite,
            ikBindingCount = ikBindings,
            faceBindingCount = faceBindings,
            clothBindingCount = clothBindings,
        };
    }

    private static bool IsFinite(float value) => !float.IsNaN(value) && !float.IsInfinity(value);

    private static string GetArgument(string name)
    {
        var args = Environment.GetCommandLineArgs();
        for (var index = 0; index + 1 < args.Length; index++)
        {
            if (string.Equals(args[index], name, StringComparison.OrdinalIgnoreCase))
                return Path.GetFullPath(args[index + 1]);
        }
        return null;
    }

    [Serializable]
    private sealed class ValidationReport
    {
        public string unityVersion;
        public string projectPath;
        public int clipCount;
        public int failedClipCount;
        public int totalBindings;
        public int totalKeys;
        public int unknownPathCount;
        public int nonFiniteValueCount;
        public ClipRecord[] clips;
        public string[] failures;
    }

    [Serializable]
    private sealed class ClipRecord
    {
        public string assetPath;
        public string name;
        public float length;
        public float frameRate;
        public bool legacy;
        public bool humanMotion;
        public int bindingCount;
        public int keyCount;
        public int unknownPathCount;
        public int nonFiniteValueCount;
        public int ikBindingCount;
        public int faceBindingCount;
        public int clothBindingCount;
    }
}
