using System;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

namespace CoursewareForge
{
    /// <summary>
    /// 单文件分发支持。
    ///
    /// 引擎脚本与内置 Python 运行时以自定义归档（CFPK1 + gzip）的形式内嵌在 exe 里，
    /// 首次运行时解压到 %LOCALAPPDATA%\CoursewareForge\rt-&lt;指纹&gt;，之后直接复用。
    /// 指纹由「归档长度 + exe 修改时间」算出，换了 exe 就换目录，不会用到上一版的残留。
    ///
    /// 归档本身的读写逻辑在 Payload.cs（安装器也用同一套），这里只管缓存目录策略。
    /// </summary>
    internal static class Bundle
    {
        const string ResourceName = "CoursewareForge.payload";

        static string _root;
        static bool _probed;
        static bool _hasPayload;

        // ---------- 探测 ----------

        public static bool HasPayload()
        {
            if (_probed) return _hasPayload;
            _probed = true;
            try
            {
                var asm = Assembly.GetExecutingAssembly();
                using (var s = asm.GetManifestResourceStream(ResourceName))
                    _hasPayload = s != null;
            }
            catch { _hasPayload = false; }
            return _hasPayload;
        }

        /// <summary>引擎与运行时所在的根目录（单文件版是解压缓存，文件夹版是 exe 目录）。</summary>
        public static string Root()
        {
            if (_root != null) return _root;
            if (HasPayload()) _root = CacheDir();
            else _root = ExeDir();
            return _root;
        }

        public static string ExeDir()
        {
            return Path.GetDirectoryName(Application.ExecutablePath);
        }

        public static string CacheDir()
        {
            string baseDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "CoursewareForge");
            return Path.Combine(baseDir, "rt-" + Fingerprint());
        }

        static string Fingerprint()
        {
            try
            {
                long len = 0;
                var asm = Assembly.GetExecutingAssembly();
                using (var s = asm.GetManifestResourceStream(ResourceName))
                    if (s != null) len = s.Length;
                long ticks = new FileInfo(Application.ExecutablePath).LastWriteTimeUtc.Ticks;
                return len.ToString("x", CultureInfo.InvariantCulture) + "-" +
                       (ticks & 0xFFFFFFFF).ToString("x8", CultureInfo.InvariantCulture);
            }
            catch { return "0"; }
        }

        public static bool IsExtracted()
        {
            if (!HasPayload()) return true;
            return File.Exists(Path.Combine(CacheDir(), ".ok"));
        }

        // ---------- 解压 ----------

        /// <summary>解压内嵌归档。progress 可为 null；回调参数是 0~100。</summary>
        public static void Extract(Action<int> progress)
        {
            if (!HasPayload() || IsExtracted()) return;

            var asm = Assembly.GetExecutingAssembly();
            Payload.Extract(asm, ResourceName, CacheDir(), progress);
        }

        /// <summary>清掉旧版本解压出来的缓存目录（只保留当前指纹对应的那份）。</summary>
        public static void CleanupOldCache()
        {
            if (!HasPayload()) return;
            try
            {
                string keep = CacheDir();
                string baseDir = Path.GetDirectoryName(keep);
                if (!Directory.Exists(baseDir)) return;
                foreach (string d in Directory.GetDirectories(baseDir, "rt-*"))
                {
                    if (string.Equals(d, keep, StringComparison.OrdinalIgnoreCase)) continue;
                    if (string.Equals(d, keep + ".tmp", StringComparison.OrdinalIgnoreCase)) continue;
                    try { Directory.Delete(d, true); } catch { }
                }
            }
            catch { }
        }
    }
}
