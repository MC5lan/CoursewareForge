using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Windows.Forms;

namespace CoursewareForge
{
    /// <summary>界面主题：白底墨字，一套尺寸/颜色/画法都从这里取。</summary>
    internal static class Theme
    {
        /// <summary>
        /// DPI 缩放系数。全部布局与字号都乘这个值，因此在 125% / 150% 的教室大屏上
        /// 既不会糊也不会挤。WinForms 自带的 AutoScaleMode 在 .NET 3.5 上表现不稳，
        /// 这里全部自绘、自己算比例，可控得多。
        /// </summary>
        public static float Scale = 1f;

        static string _family = "Microsoft YaHei UI";
        static readonly Dictionary<string, Font> _cache = new Dictionary<string, Font>();

        // ---------- 颜色 ----------
        public static readonly Color Bg = Color.FromArgb(255, 255, 255);
        public static readonly Color Card = Color.FromArgb(249, 249, 250);
        public static readonly Color CardHi = Color.FromArgb(242, 242, 245);
        public static readonly Color Line = Color.FromArgb(232, 232, 237);
        public static readonly Color LineStrong = Color.FromArgb(214, 214, 220);
        public static readonly Color Ink = Color.FromArgb(17, 17, 20);
        public static readonly Color Ink2 = Color.FromArgb(108, 108, 116);
        public static readonly Color Ink3 = Color.FromArgb(158, 158, 166);
        public static readonly Color Amber = Color.FromArgb(233, 165, 60);
        public static readonly Color Green = Color.FromArgb(52, 168, 96);
        public static readonly Color Red = Color.FromArgb(214, 69, 69);

        public static void Init()
        {
            try
            {
                using (Graphics g = Graphics.FromHwnd(IntPtr.Zero))
                    Scale = g.DpiX / 96f;
            }
            catch { Scale = 1f; }
            if (Scale < 1f) Scale = 1f;
            if (Scale > 2.5f) Scale = 2.5f;
            _family = PickFamily(new string[] {
                "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI" });
        }

        static string PickFamily(string[] candidates)
        {
            try
            {
                using (var col = new InstalledFontCollection())
                {
                    foreach (var c in candidates)
                        foreach (var f in col.Families)
                            if (string.Equals(f.Name, c, StringComparison.OrdinalIgnoreCase))
                                return c;
                }
            }
            catch { }
            return candidates[candidates.Length - 1];
        }

        public static int S(float px)
        {
            return (int)Math.Round(px * Scale);
        }

        public static Font F(float px, bool bold)
        {
            string key = px.ToString("0.##") + (bold ? "b" : "r");
            Font f;
            if (_cache.TryGetValue(key, out f)) return f;
            f = new Font(_family, px * Scale, bold ? FontStyle.Bold : FontStyle.Regular,
                         GraphicsUnit.Pixel);
            _cache[key] = f;
            return f;
        }

        public static GraphicsPath Round(Rectangle r, int rad)
        {
            var p = new GraphicsPath();
            if (rad <= 0 || r.Width <= 0 || r.Height <= 0)
            {
                if (r.Width > 0 && r.Height > 0) p.AddRectangle(r);
                return p;
            }
            int d = Math.Min(rad * 2, Math.Min(r.Width, r.Height));
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        public static void Fill(Graphics g, Rectangle r, Color c, int rad)
        {
            using (var p = Round(r, rad))
            using (var b = new SolidBrush(c))
                g.FillPath(b, p);
        }

        public static void Stroke(Graphics g, Rectangle r, Color c, int rad, int w)
        {
            using (var p = Round(r, rad))
            using (var pen = new Pen(c, w))
            {
                pen.Alignment = PenAlignment.Inset;
                g.DrawPath(pen, p);
            }
        }

        public const TextFormatFlags TLeft =
            TextFormatFlags.Left | TextFormatFlags.VerticalCenter |
            TextFormatFlags.NoPadding | TextFormatFlags.EndEllipsis;

        public const TextFormatFlags TCenter =
            TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter |
            TextFormatFlags.NoPadding;

        public static Size Measure(string s, Font f)
        {
            return TextRenderer.MeasureText(s, f, new Size(int.MaxValue, int.MaxValue),
                                            TextFormatFlags.NoPadding);
        }

        /// <summary>把任意图标画成圆角矩形内的白色/墨色 glyph，用于标题栏与投放区。</summary>
        public static void Arrow(Graphics g, Rectangle r, Color c, bool down)
        {
            var old = g.SmoothingMode;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var pen = new Pen(c, Math.Max(1.6f, 1.8f * Scale)))
            {
                pen.StartCap = LineCap.Round;
                pen.EndCap = LineCap.Round;
                int cx = r.X + r.Width / 2;
                int cy = r.Y + r.Height / 2;
                int k = r.Width / 5;
                int dir = down ? 1 : -1;
                g.DrawLine(pen, cx - k, cy - dir * k / 2, cx, cy + dir * k / 2);
                g.DrawLine(pen, cx, cy + dir * k / 2, cx + k, cy - dir * k / 2);
            }
            g.SmoothingMode = old;
        }
    }
}
