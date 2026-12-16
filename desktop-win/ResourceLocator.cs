using System;
using System.IO;

namespace TouchMe;

internal sealed record ResolvedResources(string StageHtmlPath, string PartsDirectoryPath)
{
    public bool SharesRootDirectory
    {
        get
        {
            var htmlDir = Path.GetDirectoryName(StageHtmlPath);
            var partsParent = Path.GetDirectoryName(PartsDirectoryPath.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar));
            if (string.IsNullOrEmpty(htmlDir) || string.IsNullOrEmpty(partsParent))
            {
                return false;
            }
            return string.Equals(
                Path.GetFullPath(htmlDir).TrimEnd(Path.DirectorySeparatorChar),
                Path.GetFullPath(partsParent).TrimEnd(Path.DirectorySeparatorChar),
                StringComparison.OrdinalIgnoreCase);
        }
    }

    public string SharedRootDirectory => Path.GetDirectoryName(StageHtmlPath) ?? AppContext.BaseDirectory;
}

internal static class ResourceLocator
{
    public static ResolvedResources? Resolve()
    {
        var baseDir = AppContext.BaseDirectory;

        // 1. Packaged layout: <exeDir>\Resources\stage.html + <exeDir>\Resources\parts\
        var packaged = TryMatch(Path.Combine(baseDir, "Resources"), Path.Combine(baseDir, "Resources"));
        if (packaged is not null)
        {
            return packaged;
        }

        // 2. Flat layout next to exe: <exeDir>\stage.html + <exeDir>\parts\
        var flat = TryMatch(baseDir, baseDir);
        if (flat is not null)
        {
            return flat;
        }

        // 3. Development checkout: walk up looking for desktop\Resources\stage.html + parts\
        var probeRoots = new[] { baseDir, Environment.CurrentDirectory };
        foreach (var start in probeRoots)
        {
            var dir = new DirectoryInfo(start);
            while (dir is not null)
            {
                var dev = TryMatch(Path.Combine(dir.FullName, "desktop", "Resources"), dir.FullName);
                if (dev is not null)
                {
                    return dev;
                }
                dir = dir.Parent;
            }
        }

        return null;
    }

    private static ResolvedResources? TryMatch(string htmlDir, string partsParent)
    {
        var html = Path.Combine(htmlDir, "stage.html");
        var parts = Path.Combine(partsParent, "parts");
        if (File.Exists(html) && Directory.Exists(parts))
        {
            return new ResolvedResources(Path.GetFullPath(html), Path.GetFullPath(parts));
        }
        return null;
    }
}
