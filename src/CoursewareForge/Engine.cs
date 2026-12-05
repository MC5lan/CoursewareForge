using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;

namespace CoursewareForge
{
    /// <summary>
    /// 转换引擎：调用内置 Python 运行时跑 parse → compress → build_html → verify。
    /// 与界面无关，GUI 和命令行模式共用。
    /// </summary>
    internal static class Engine
    {
        public static readonly string[] ModeNames = { "auto", "pixel", "structured" };

        public static string AppDir()
        {
            // 单文件版：引擎与运行时在解压缓存里；文件夹版：就在 exe 旁边。
            return Bundle.Root();
        }

        public static string ExeDir()
        {
            return Bundle.ExeDir();
        }

        public static string PythonPath()
        {
            return Path.Combine(AppDir(), @"runtime\python.exe");
        }

        public static string Script(string name)
        {
            return Path.Combine(Path.Combine(Path.Combine(AppDir(), "engine"), "scripts"), name);
        }

        public static bool RuntimeReady()
        {
            return File.Exists(PythonPath());
        }

        /// <summary>
        /// 探测内置运行时能否真正启动。Python 3.8 依赖 UCRT，
        /// Windows 7 必须先装 KB2999226，否则进程会因缺少 DLL 直接失败。
        /// </summary>
        public static string ProbeRuntime()
        {
            if (!RuntimeReady()) return "缺少 runtime\\python.exe，请确认软件完整解压。";
            try
            {
                var psi = new ProcessStartInfo();
                psi.FileName = PythonPath();
                psi.Arguments = "-c \"import sys;sys.stdout.write(sys.version.split()[0])\"";
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                psi.CreateNoWindow = true;
                psi.StandardOutputEncoding = Encoding.UTF8;
                psi.StandardErrorEncoding = Encoding.UTF8;

                using (var p = Process.Start(psi))
                {
                    string output = p.StandardOutput.ReadToEnd().Trim();
                    string err = p.StandardError.ReadToEnd().Trim();
                    if (!p.WaitForExit(20000))
                    {
                        try { p.Kill(); } catch { }
                        return "内置运行时应答超时。";
                    }
                    if (p.ExitCode == 0 && output.Length > 0)
                        return null; // 正常
                    if (err.Length == 0) err = "退出码 " + p.ExitCode;
                    return "内置运行时无法启动：" + err;
                }
            }
            catch (Exception ex)
            {
                return "内置运行时无法启动：" + ex.Message +
                       "\r\n\r\n若系统是 Windows 7，请先安装 KB2999226（UCRT 通用 C 运行库更新）。";
            }
        }

        public static string RuntimeInfo()
        {
            string py = PythonPath();
            if (!File.Exists(py)) return "未找到内置运行时（runtime\\python.exe）";
            return "Python 3.8 / 内置，可离线运行";
        }

        public static bool IsSupported(string path)
        {
            string ext = Path.GetExtension(path).ToLowerInvariant();
            return ext == ".pptx" || ext == ".enbx" || ext == ".ppt";
        }

        /// <summary>输出 HTML 路径：默认与源文件同目录同名。</summary>
        public static string DefaultOutput(string input, string outDir)
        {
            string dir = string.IsNullOrEmpty(outDir) ? Path.GetDirectoryName(input) : outDir;
            if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir)) Directory.CreateDirectory(dir);
            string name = Path.GetFileNameWithoutExtension(input) + ".html";
            return Path.Combine(dir, name);
        }

        public class Result
        {
            public bool Ok;
            public string Html;
            public string Error;
            public string Log;
        }

        public delegate void ProgressHandler(string stage, int percent);

        public static Result Convert(string input, int mode, bool compress, string outDir,
                                    string ffmpegDir, ProgressHandler progress)
        {
            var res = new Result();
            var sb = new StringBuilder();

            if (progress == null) progress = delegate { };
            // 子进程的工作目录是临时目录，输入与输出都必须先变成绝对路径。
            try
            {
                input = Path.GetFullPath(input);
                if (!string.IsNullOrEmpty(outDir)) outDir = Path.GetFullPath(outDir);
            }
            catch (Exception ex)
            {
                res.Error = "路径无效：" + ex.Message;
                res.Log = res.Error;
                return res;
            }
            if (!File.Exists(input))
            {
                res.Error = "文件不存在";
                res.Log = res.Error;
                return res;
            }
            if (!RuntimeReady())
            {
                res.Error = "缺少内置运行时：" + PythonPath();
                res.Log = res.Error;
                return res;
            }

            string work = Path.Combine(Path.Combine(Path.GetTempPath(), "CoursewareForge"),
                                       Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(work);
            try
            {
                string ext = Path.GetExtension(input).ToLowerInvariant();
                string parser = ext == ".enbx" ? "parse_enbx.py" : "parse_pptx.py";

                string m;
                if (mode == 1) m = "pixel";
                else if (mode == 2) m = "structured";
                else m = ext == ".enbx" ? "structured" : "pixel";

                string irDir = Path.Combine(work, "deck");
                string irFile = Path.Combine(irDir, "ir.json");
                string outHtml = DefaultOutput(input, outDir);

                var env = BuildEnv(ffmpegDir);

                progress("解析课件", 5);
                int rc = RunPython(env, work, sb, progress, "解析课件", 5,
                    Script(parser), input, "-o", irDir, "--mode", m);
                if (rc != 0) throw new EngineFailure("解析课件失败（退出码 " + rc + "）");

                if (compress)
                {
                    progress("压缩媒体", 45);
                    RunPython(env, work, sb, progress, "压缩媒体", 45,
                        Script("compress_media.py"), irDir, "--crf", "28", "--height", "720");
                }

                progress("生成 HTML", 65);
                int rc2 = RunPython(env, work, sb, progress, "生成 HTML", 65,
                    Script("build_html.py"), irFile, "-o", outHtml);
                if (rc2 != 0) throw new EngineFailure("生成 HTML 失败（退出码 " + rc2 + "）");

                progress("自检", 88);
                RunPython(env, work, sb, progress, "自检", 88,
                    Script("verify.py"), irFile, outHtml);

                if (!File.Exists(outHtml)) throw new Exception("未生成 HTML 文件");

                res.Ok = true;
                res.Html = outHtml;
                progress("完成", 100);
            }
            catch (Exception ex)
            {
                res.Ok = false;
                var f = ex as EngineFailure;
                if (f != null)
                {
                    string reason = FriendlyError(sb.ToString());
                    res.Error = reason + "\r\n\r\n" + f.Message;
                }
                else
                {
                    res.Error = ex.Message;
                }
            }
            finally
            {
                res.Log = sb.ToString();
                try { Directory.Delete(work, true); } catch { }
            }
            return res;
        }

        /// <summary>标记“引擎子进程执行失败”，用于区分文件缺失这类前置错误。</summary>
        private class EngineFailure : Exception
        {
            public EngineFailure(string message) : base(message) { }
        }

        /// <summary>
        /// 把子进程的英文异常翻译成老师能看懂的一句话。
        /// 原始输出仍保留在末尾，便于排查。
        /// </summary>
        public static string FriendlyError(string raw)
        {
            if (string.IsNullOrEmpty(raw)) return "转换失败，原因未知。";
            string r = raw;

            if (r.Contains("PackageNotFoundError") || r.Contains("not a zip file") ||
                r.Contains("BadZipFile") || r.Contains("File is not a zip file"))
                return "这个文件不是有效的课件，可能已损坏、被改名，或者只是把扩展名改成了 .pptx。";

            if (r.Contains("KeyError") || r.Contains("no member") || r.Contains("Missing") &&
                r.Contains("enbx"))
                return "希沃课件结构无法识别，可能是较新的希沃白板版本导出的文件。";

            if (r.Contains("PermissionError") || r.Contains("Access is denied"))
                return "没有写入权限。请把课件换个位置，或确认它没有在别的程序里打开。";

            if (r.Contains("MemoryError"))
                return "课件太大，内存不足。可以先用「压缩视频与图片」选项重试。";

            if (r.Contains("FileNotFoundError") && r.Contains("ffmpeg"))
                return "缺少 ffmpeg，无法压缩视频。取消勾选「压缩视频与图片」再试。";

            if (r.Contains("FileNotFoundError"))
                return "找不到输入文件，它可能已被移动或删除。";

            if (r.Contains("UnicodeDecodeError") || r.Contains("UnicodeEncodeError"))
                return "课件里有无法识别的字符编码。";

            if (r.Contains("Timeout") || r.Contains("timed out"))
                return "处理超时。课件可能过大，建议先压缩媒体再转换。";

            // 兜底：取最后一行异常信息
            string[] lines = r.Split('\n');
            for (int i = lines.Length - 1; i >= 0; i--)
            {
                string ln = lines[i].Trim();
                if (ln.Length == 0) continue;
                if (ln.StartsWith("Exception") || ln.Contains("Error:"))
                    return ln.Length > 200 ? ln.Substring(0, 200) : ln;
            }
            return "转换失败，详见下方原始信息。";
        }

        private static System.Collections.Specialized.StringDictionary BuildEnv(string ffmpegDir)
        {
            var env = new System.Collections.Specialized.StringDictionary();
            env["PYTHONUTF8"] = "1";
            env["PYTHONIOENCODING"] = "utf-8";
            env["PYTHONPATH"] = Path.Combine(Path.Combine(AppDir(), "engine"), "scripts");
            env["PYTHONDONTWRITEBYTECODE"] = "1";

            // compress_media.py 用 shutil.which("ffmpeg") 定位可执行文件，没有命令行参数，
            // 只能靠 PATH。把随包 ffmpeg 目录插到最前面。
            var dirs = new List<string>();
            if (!string.IsNullOrEmpty(ffmpegDir)) dirs.Add(ffmpegDir);
            dirs.Add(Path.Combine(AppDir(), "runtime"));
            dirs.Add(Path.Combine(Path.Combine(AppDir(), "runtime"), "ffmpeg"));
            string path = Environment.GetEnvironmentVariable("PATH") ?? "";
            env["PATH"] = string.Join(";", dirs.ToArray()) + ";" + path;
            return env;
        }

        private static int RunPython(System.Collections.Specialized.StringDictionary env, string cwd,
                                     StringBuilder log, ProgressHandler progress,
                                     string stage, int percent, params string[] args)
        {
            var psi = new ProcessStartInfo();
            psi.FileName = PythonPath();
            psi.Arguments = JoinArgs(args);
            psi.UseShellExecute = false;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.CreateNoWindow = true;
            psi.WorkingDirectory = cwd;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;
            foreach (string k in env.Keys) psi.EnvironmentVariables[k] = env[k];

            if (progress != null) progress(stage, percent);

            using (var p = new Process())
            {
                p.StartInfo = psi;
                p.OutputDataReceived += delegate(object s, DataReceivedEventArgs a)
                {
                    if (a.Data != null) { lock (log) log.AppendLine(a.Data); }
                };
                p.ErrorDataReceived += delegate(object s, DataReceivedEventArgs a)
                {
                    if (a.Data != null) { lock (log) log.AppendLine(a.Data); }
                };
                p.Start();
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                p.WaitForExit();
                return p.ExitCode;
            }
        }

        private static string JoinArgs(string[] args)
        {
            var sb = new StringBuilder();
            foreach (var a in args)
            {
                if (a == null) continue;
                if (sb.Length > 0) sb.Append(' ');
                sb.Append('"').Append(a.Replace("\"", "\\\"")).Append('"');
            }
            return sb.ToString();
        }
    }
}
