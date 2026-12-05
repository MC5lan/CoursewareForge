using System;
using System.IO;
using System.Text;
using System.Windows.Forms;

namespace CoursewareForge
{
    /// <summary>
    /// 卸载程序。跟安装内容放在一起，读取 install-info.ini 确认安装位置后，
    /// 删除目录与快捷方式。为了能删掉自己所在的目录，它会先把自己复制到临时目录再重启执行。
    /// </summary>
    internal static class Uninstaller
    {
        const string AppName = "课件离线放映包";
        const string AppExe = "CoursewareForge.exe";
        const string InfoFile = "install-info.ini";

        [STAThread]
        static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            // 静默卸载：Uninstall.exe /S <安装目录>
            if (args != null && args.Length >= 2 &&
                args[0].Equals("/S", StringComparison.OrdinalIgnoreCase))
            {
                // 同样要先把自己搬走，否则删不掉所在目录
                if (!SelfCopyToTemp("--silent-run \"" + args[1] + "\""))
                    RunUninstall(args[1], true);
                return;
            }

            // 静默卸载（第二阶段，已在临时目录里）
            if (args != null && args.Length >= 2 &&
                args[0].Equals("--silent-run", StringComparison.OrdinalIgnoreCase))
            {
                RunUninstall(args[1], true);
                return;
            }

            string self = Application.ExecutablePath;
            string dir = Path.GetDirectoryName(self);

            // 重启到临时目录执行（自身被占用时无法删除所在目录）
            if (args.Length == 0 || args[0] != "--run")
            {
                if (!SelfCopyToTemp("--run \"" + dir + "\""))
                {
                    MessageBox.Show("无法启动卸载程序：不能复制到临时目录。", AppName,
                        MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
                return;
            }

            string target = args.Length > 1 ? args[1] : dir;
            RunUninstall(target, false);
        }

        /// <summary>
        /// 把自己复制到临时目录再启动。正在运行的 exe 无法被删除，
        /// 所以必须换个位置执行，才能把原目录整个删掉。
        /// </summary>
        static bool SelfCopyToTemp(string arguments)
        {
            try
            {
                string self = Application.ExecutablePath;
                string tempDir = Path.Combine(Path.GetTempPath(),
                    "cf-uninst-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(tempDir);
                string copy = Path.Combine(tempDir, "uninstall.exe");
                File.Copy(self, copy, true);
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(copy)
                {
                    Arguments = arguments,
                    UseShellExecute = true,
                    WorkingDirectory = tempDir
                });
                return true;
            }
            catch
            {
                return false;
            }
        }

        static void RunUninstall(string target, bool silent)
        {
            bool portable = false;
            try
            {
                string info = Path.Combine(target, InfoFile);
                if (File.Exists(info))
                    foreach (string ln in File.ReadAllLines(info, Encoding.UTF8))
                        if (ln.StartsWith("portable=", StringComparison.Ordinal))
                            portable = ln.Substring(9).Trim() == "1";
            }
            catch { }

            if (!silent)
            {
                var ans = MessageBox.Show(
                    "确定要卸载 " + AppName + " 吗？\r\n\r\n" + target +
                    (portable ? "\r\n\r\n这台机器上不会留下任何东西。" : ""),
                    "卸载 " + AppName,
                    MessageBoxButtons.OKCancel, MessageBoxIcon.Question);
                if (ans != DialogResult.OK) return;
            }

            int failed = 0;

            // 1) 快捷方式
            try
            {
                string lnk = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                    AppName + ".lnk");
                if (File.Exists(lnk)) File.Delete(lnk);
            }
            catch { failed++; }

            try
            {
                string menu = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.Programs), AppName);
                if (Directory.Exists(menu)) Directory.Delete(menu, true);
            }
            catch { failed++; }

            // 绿色版：U 盘根目录的那份快捷方式
            if (portable)
            {
                try
                {
                    string root = Path.GetPathRoot(target);
                    string lnk = Path.Combine(root, AppName + ".lnk");
                    if (File.Exists(lnk)) File.Delete(lnk);
                }
                catch { }
            }

            // 2) 安装目录（跳过正在运行的自己）
            try { DeleteDirectory(target); }
            catch { failed++; }

            // 3) 单文件版的运行时缓存（如果用户也用过单文件版）
            try
            {
                string cache = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "CoursewareForge");
                if (Directory.Exists(cache)) Directory.Delete(cache, true);
            }
            catch { }

            if (silent) return;

            if (failed == 0)
                MessageBox.Show("卸载完成。", AppName, MessageBoxButtons.OK,
                                MessageBoxIcon.Information);
            else
                MessageBox.Show("卸载完成，但有 " + failed + " 项没有删掉" +
                                "（可能正在使用中）。\r\n可以稍后手动删除：" + target,
                                AppName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }

        static void DeleteDirectory(string dir)
        {
            if (!Directory.Exists(dir)) return;

            // 逐项删，遇到被占用（比如自己刚启动）就跳过
            foreach (string f in Directory.GetFiles(dir))
            {
                try { File.Delete(f); } catch { }
            }
            foreach (string d in Directory.GetDirectories(dir))
            {
                try { DeleteDirectory(d); } catch { }
            }
            try { Directory.Delete(dir, false); } catch { }
        }
    }
}
