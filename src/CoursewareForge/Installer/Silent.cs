using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text;

namespace CoursewareForge
{
    /// <summary>
    /// 静默安装（给批量部署用）：
    ///   Setup.exe /S                    装到默认位置
    ///   Setup.exe /S /D=D:\CoursewareForge   指定位置
    ///   Setup.exe /S /D=D:\XXX /PORTABLE     按绿色版处理（跳过桌面快捷方式）
    /// </summary>
    internal static class Silent
    {
        const string AppExe = "CoursewareForge.exe";
        const string UninstallExe = "Uninstall.exe";
        const string PayloadResource = "CoursewareForge.installer.payload";
        const string AppPayloadResource = "CoursewareForge.installer.app";

        public static bool TryRun(string[] args)
        {
            string dir = null;
            bool silent = false;
            bool portable = false;
            bool desktop = true;

            foreach (string a in args)
            {
                if (a.Equals("/S", StringComparison.OrdinalIgnoreCase) ||
                    a.Equals("/SILENT", StringComparison.OrdinalIgnoreCase))
                    silent = true;
                else if (a.StartsWith("/D=", StringComparison.OrdinalIgnoreCase))
                    dir = a.Substring(3).Trim('"');
                else if (a.Equals("/PORTABLE", StringComparison.OrdinalIgnoreCase))
                { portable = true; desktop = false; }
                else if (a.Equals("/NODESKTOP", StringComparison.OrdinalIgnoreCase))
                    desktop = false;
            }

            if (!silent) return false;

            if (string.IsNullOrEmpty(dir))
                dir = Path.Combine(Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Programs"), "CoursewareForge");

            try
            {
                dir = Path.GetFullPath(dir);
                if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);

                var asm = Assembly.GetExecutingAssembly();
                string staging = Path.Combine(Path.GetTempPath(),
                    "cf-setup-" + Guid.NewGuid().ToString("N"));
                try
                {
                    using (var s = asm.GetManifestResourceStream(AppPayloadResource))
                        Payload.Extract(s, staging, null);

                    using (var s = asm.GetManifestResourceStream(PayloadResource))
                        Payload.Extract(s, dir, null);

                    File.Copy(Path.Combine(staging, AppExe),
                              Path.Combine(dir, AppExe), true);
                    string un = Path.Combine(staging, UninstallExe);
                    if (File.Exists(un))
                        File.Copy(un, Path.Combine(dir, UninstallExe), true);
                }
                finally
                {
                    try { if (Directory.Exists(staging)) Directory.Delete(staging, true); }
                    catch { }
                }

                string exePath = Path.Combine(dir, AppExe);
                if (desktop)
                {
                    string desktopDir = portable
                        ? Path.GetPathRoot(dir)
                        : Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                    Shortcut.Create(Path.Combine(desktopDir, "课件离线放映包.lnk"),
                                    exePath, "", dir);
                }

                var sb = new StringBuilder();
                sb.AppendLine("exe=" + exePath);
                sb.AppendLine("dir=" + dir);
                sb.AppendLine("portable=" + (portable ? "1" : "0"));
                File.WriteAllText(Path.Combine(dir, "install-info.ini"),
                                  sb.ToString(), Encoding.UTF8);
                return true;
            }
            catch (Exception ex)
            {
                try
                {
                    File.WriteAllText(Path.Combine(Path.GetTempPath(), "cf-setup-error.txt"),
                                      ex.ToString(), Encoding.UTF8);
                }
                catch { }
                Environment.ExitCode = 1;
                return true;
            }
        }
    }
}
