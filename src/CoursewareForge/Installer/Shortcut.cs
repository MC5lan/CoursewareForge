using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace CoursewareForge
{
    /// <summary>
    /// 创建 .lnk 快捷方式。
    /// 不引 COM 互操作程序集（分发时少带一个依赖），直接用 WScript.Shell 晚期绑定。
    /// </summary>
    internal static class Shortcut
    {
        public static bool Create(string lnkPath, string targetExe,
                                  string arguments, string workingDir)
        {
            object shell = null;
            object link = null;
            try
            {
                Type t = Type.GetTypeFromProgID("WScript.Shell");
                if (t == null) return false;
                shell = Activator.CreateInstance(t);
                link = t.InvokeMember("CreateShortcut", System.Reflection.BindingFlags.InvokeMethod,
                                      null, shell, new object[] { lnkPath });

                Type lt = link.GetType();
                lt.InvokeMember("TargetPath", System.Reflection.BindingFlags.SetProperty,
                                null, link, new object[] { targetExe });
                if (!string.IsNullOrEmpty(arguments))
                    lt.InvokeMember("Arguments", System.Reflection.BindingFlags.SetProperty,
                                    null, link, new object[] { arguments });
                if (!string.IsNullOrEmpty(workingDir))
                    lt.InvokeMember("WorkingDirectory", System.Reflection.BindingFlags.SetProperty,
                                    null, link, new object[] { workingDir });
                lt.InvokeMember("Description", System.Reflection.BindingFlags.SetProperty,
                                null, link, new object[] { "课件离线放映包" });
                lt.InvokeMember("IconLocation", System.Reflection.BindingFlags.SetProperty,
                                null, link, new object[] { targetExe + ",0" });
                lt.InvokeMember("Save", System.Reflection.BindingFlags.InvokeMethod,
                                null, link, new object[] { });
                return true;
            }
            catch
            {
                return false;
            }
            finally
            {
                if (link != null) { try { Marshal.ReleaseComObject(link); } catch { } }
                if (shell != null) { try { Marshal.ReleaseComObject(shell); } catch { } }
            }
        }
    }
}
