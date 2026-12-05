using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace CoursewareForge
{
    /// <summary>
    /// 命令行转换模式，供批处理 / 集成调用 / 自动化测试使用。
    ///   CoursewareForge.exe -i 课件.pptx [-o 输出目录] [--mode auto|pixel|structured] [--compress]
    ///   CoursewareForge.exe -i 目录 -r          递归转换整个目录
    ///   CoursewareForge.exe --check             仅检查运行时是否完整
    /// </summary>
    internal static class Cli
    {
        public static int Run(string[] args)
        {
            try
            {
                string input = null;
                string outDir = null;
                string mode = "auto";
                bool compress = false;
                bool recursive = false;
                bool check = false;
                bool quiet = false;

                for (int i = 0; i < args.Length; i++)
                {
                    string a = args[i];
                    switch (a)
                    {
                        case "-h":
                        case "--help":
                            Usage();
                            return 0;
                        case "--check":
                            check = true;
                            break;
                        case "-q":
                        case "--quiet":
                            quiet = true;
                            break;
                        case "-r":
                        case "--recursive":
                            recursive = true;
                            break;
                        case "--compress":
                            compress = true;
                            break;
                        case "-i":
                        case "--input":
                            if (++i >= args.Length) { Error("缺少 -i 的值"); return 2; }
                            input = args[i];
                            break;
                        case "-o":
                        case "--out":
                            if (++i >= args.Length) { Error("缺少 -o 的值"); return 2; }
                            outDir = args[i];
                            break;
                        case "--mode":
                            if (++i >= args.Length) { Error("缺少 --mode 的值"); return 2; }
                            mode = args[i].ToLowerInvariant();
                            if (mode != "auto" && mode != "pixel" && mode != "structured")
                            {
                                Error("--mode 只能是 auto / pixel / structured");
                                return 2;
                            }
                            break;
                        default:
                            if (a.StartsWith("-")) { Error("未知参数：" + a); return 2; }
                            if (input == null) input = a;
                            break;
                    }
                }

                if (check) return CheckRuntime();

                if (string.IsNullOrEmpty(input))
                {
                    Usage();
                    return 2;
                }

                if (!Engine.RuntimeReady())
                {
                    Error("缺少内置运行时：" + Engine.PythonPath());
                    Error("请确认软件目录完整（runtime\\python.exe 与 engine\\scripts 必须存在）。");
                    return 3;
                }

                var files = new List<string>();
                if (Directory.Exists(input))
                {
                    Collect(input, recursive, files);
                }
                else if (File.Exists(input))
                {
                    files.Add(input);
                }
                else
                {
                    Error("输入不存在：" + input);
                    return 2;
                }

                if (files.Count == 0)
                {
                    Error("没有找到 .pptx / .enbx / .ppt 文件");
                    return 2;
                }

                int mo = mode == "pixel" ? 1 : (mode == "structured" ? 2 : 0);
                int ok = 0, fail = 0;

                foreach (var f in files)
                {
                    if (!quiet) Console.WriteLine("[{0}/{1}] {2}", ok + fail + 1, files.Count, Path.GetFileName(f));
                    var res = Engine.Convert(f, mo, compress, outDir, null,
                        delegate(string stage, int pct)
                        {
                            if (!quiet && (pct % 25 == 0))
                                Console.WriteLine("    {0} {1}%", stage, pct);
                        });

                    if (res.Ok)
                    {
                        ok++;
                        if (!quiet) Console.WriteLine("    -> " + res.Html);
                    }
                    else
                    {
                        fail++;
                        Console.WriteLine("    [失败] " + f);
                        if (!string.IsNullOrEmpty(res.Error)) Console.WriteLine("    " + res.Error.Replace("\n", "\n    "));
                    }
                }

                Console.WriteLine();
                Console.WriteLine("完成：成功 {0} 份，失败 {1} 份", ok, fail);
                return fail == 0 ? 0 : 1;
            }
            catch (Exception ex)
            {
                Error("未处理的异常：" + ex.Message);
                return 9;
            }
        }

        private static void Collect(string dir, bool recursive, List<string> into)
        {
            try
            {
                foreach (var f in Directory.GetFiles(dir))
                    if (Engine.IsSupported(f)) into.Add(f);

                if (recursive)
                    foreach (var d in Directory.GetDirectories(dir))
                        Collect(d, true, into);
            }
            catch (Exception ex)
            {
                Error("扫描目录失败：" + ex.Message);
            }
        }

        private static int CheckRuntime()
        {
            Console.WriteLine("程序目录 : " + Engine.ExeDir());
            Console.WriteLine("引擎目录 : " + Engine.AppDir());
            Console.WriteLine("运行时   : " + Engine.PythonPath());
            Console.WriteLine("状态     : " + (Engine.RuntimeReady() ? "ok" : "缺失"));
            string[] need = { "parse_pptx.py", "parse_enbx.py", "build_html.py", "compress_media.py", "verify.py" };
            int miss = 0;
            foreach (var n in need)
            {
                bool has = File.Exists(Engine.Script(n));
                if (!has) miss++;
                Console.WriteLine("脚本 {0,-20} {1}", n, has ? "ok" : "缺失");
            }
            string assets = Path.Combine(Path.Combine(Path.Combine(Engine.AppDir(), "engine"), "assets"), "base.css");
            bool a = File.Exists(assets);
            if (!a) miss++;
            Console.WriteLine("资源 base.css        " + (a ? "ok" : "缺失"));
            bool ff = File.Exists(Path.Combine(Engine.AppDir(), @"runtime\ffmpeg.exe"));
            Console.WriteLine("ffmpeg（可选）       " + (ff ? "ok" : "未提供，压缩功能将跳过视频"));
            return (Engine.RuntimeReady() && miss == 0) ? 0 : 1;
        }

        private static void Usage()
        {
            Console.WriteLine("课件离线放映包 — 把 PPT / 希沃课件转成离线 HTML");
            Console.WriteLine();
            Console.WriteLine("用法:");
            Console.WriteLine("  CoursewareForge.exe                          打开图形界面");
            Console.WriteLine("  CoursewareForge.exe -i 课件.pptx              转换单个文件");
            Console.WriteLine("  CoursewareForge.exe -i 目录 -r                递归转换目录");
            Console.WriteLine("  CoursewareForge.exe -i 课件.pptx -o 输出目录   指定输出位置");
            Console.WriteLine("  CoursewareForge.exe -i 课件.pptx --mode pixel  指定解析模式");
            Console.WriteLine("  CoursewareForge.exe -i 课件.pptx --compress     压缩媒体");
            Console.WriteLine("  CoursewareForge.exe --check                   检查运行时完整性");
            Console.WriteLine();
            Console.WriteLine("模式: auto（默认）/ pixel（高保真）/ structured（可编辑）");
        }

        private static void Error(string msg)
        {
            Console.WriteLine("[错误] " + msg);
        }
    }
}
