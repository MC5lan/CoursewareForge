using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;

namespace CoursewareForge
{
    /// <summary>
    /// 内嵌运行时归档（CFPK1）的读取与解包。
    ///
    /// 被两处复用：单文件版启动时解压到缓存目录，安装器展开到用户选定的安装位置。
    /// 归档格式与生成端 tools/make_single.py 严格对应，改一边必须同步改另一边。
    ///
    /// 为什么不用 zip：.NET 3.5 没有 ZipArchive（4.5 才加），而 Win7 只保证 3.5.1。
    /// GZipStream + DeflateStream 从 2.0 就有。
    /// </summary>
    internal static class Payload
    {
        public static readonly byte[] Magic = { (byte)'C', (byte)'F', (byte)'P', (byte)'K', (byte)'1' };

        /// <summary>归档解出来的文件数（读头部，不展开数据）。</summary>
        public static int CountFiles(Stream raw)
        {
            using (var gz = new GZipStream(raw, CompressionMode.Decompress, true))
            using (var br = new BinaryReader(gz))
            {
                int files;
                long total;
                ReadHeader(br, out files, out total);
                return files;
            }
        }

        /// <summary>归档解压后的总字节数（读头部）。</summary>
        public static long UncompressedSize(Stream raw)
        {
            using (var gz = new GZipStream(raw, CompressionMode.Decompress, true))
            using (var br = new BinaryReader(gz))
            {
                int files;
                long total;
                ReadHeader(br, out files, out total);
                return total;
            }
        }

        /// <summary>
        /// 解包到 target 目录。先解到 target.tmp，全部成功后再改名为 target，
        /// 中途失败不会留下半成品目录。progress(0..100) 可为 null。
        /// </summary>
        public static void Extract(Stream raw, string target, Action<int> progress)
        {
            string tmp = target + ".tmp";

            if (Directory.Exists(tmp))
            {
                try { Directory.Delete(tmp, true); } catch { }
            }
            Directory.CreateDirectory(tmp);

            long totalBytes;
            long doneBytes = 0;
            int files = 0;

            try
            {
                using (var gz = new GZipStream(raw, CompressionMode.Decompress, true))
                using (var br = new BinaryReader(gz))
                {
                    ReadHeader(br, out files, out totalBytes);

                    for (int i = 0; i < files; i++)
                    {
                        int nameLen = br.ReadUInt16();
                        long dataLen = (long)ReadUInt64(br);
                        string name = Encoding.UTF8.GetString(br.ReadBytes(nameLen));
                        string rel = name.Replace('/', '\\');

                        // 防目录穿越：归档里只允许相对路径
                        if (rel.IndexOf("..", StringComparison.Ordinal) >= 0 ||
                            Path.IsPathRooted(rel))
                            throw new InvalidDataException("归档内路径非法：" + name);

                        string dest = Path.Combine(tmp, rel);
                        string dir = Path.GetDirectoryName(dest);
                        if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
                            Directory.CreateDirectory(dir);

                        WriteFile(br, dest, dataLen);
                        doneBytes += dataLen;

                        if (progress != null && totalBytes > 0)
                            progress((int)Math.Min(99, doneBytes * 100 / totalBytes));
                    }
                }

                File.WriteAllText(Path.Combine(tmp, ".ok"),
                                  files.ToString(CultureInfo.InvariantCulture),
                                  Encoding.ASCII);

                if (Directory.Exists(target))
                {
                    try { Directory.Delete(target, true); } catch { }
                }
                string parent = Path.GetDirectoryName(target);
                if (!string.IsNullOrEmpty(parent) && !Directory.Exists(parent))
                    Directory.CreateDirectory(parent);
                Directory.Move(tmp, target);
            }
            catch
            {
                try { if (Directory.Exists(tmp)) Directory.Delete(tmp, true); } catch { }
                throw;
            }

            if (progress != null) progress(100);
        }

        public static void Extract(Assembly asm, string resourceName, string target,
                                    Action<int> progress)
        {
            using (var s = asm.GetManifestResourceStream(resourceName))
            {
                if (s == null)
                    throw new InvalidDataException("内嵌归档缺失：" + resourceName);
                Extract(s, target, progress);
            }
        }

        // ---------- 头读取 ----------

        static void ReadHeader(BinaryReader br, out int files, out long total)
        {
            byte[] magic = br.ReadBytes(Magic.Length);
            if (magic.Length != Magic.Length)
                throw new InvalidDataException("归档头不完整");
            for (int i = 0; i < Magic.Length; i++)
                if (magic[i] != Magic[i])
                    throw new InvalidDataException("归档头不正确（不是 CFPK1）");

            files = (int)ReadUInt32(br);
            total = (long)ReadUInt64(br);
        }

        static uint ReadUInt32(BinaryReader br)
        {
            return br.ReadUInt32();
        }

        static ulong ReadUInt64(BinaryReader br)
        {
            return br.ReadUInt64();
        }

        static void WriteFile(BinaryReader br, string dest, long length)
        {
            const int BUF = 64 * 1024;
            byte[] buf = new byte[BUF];
            using (var fs = new FileStream(dest, FileMode.Create, FileAccess.Write,
                                           FileShare.None, BUF))
            {
                long left = length;
                while (left > 0)
                {
                    int want = (int)Math.Min(BUF, left);
                    int got = br.Read(buf, 0, want);
                    if (got <= 0) throw new EndOfStreamException("归档数据不完整");
                    fs.Write(buf, 0, got);
                    left -= got;
                }
            }
        }
    }
}
