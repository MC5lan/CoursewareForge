using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Threading;
using System.Windows.Forms;

namespace CoursewareForge
{
    /// <summary>
    /// 首次运行时的解压进度窗口。
    /// 单文件版第一次启动要把内置 Python 解压到缓存目录（约 30MB，机械盘上几秒），
    /// 没有反馈的话用户会以为程序卡死。
    /// </summary>
    internal class SplashForm : Form
    {
        int _percent;
        string _text = "正在准备运行环境…";

        public SplashForm()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(Theme.S(420), Theme.S(132));
            BackColor = Color.White;
            ShowInTaskbar = true;
            DoubleBuffered = true;

            // 圆角窗口：Win7 上不做透明镂空（Region 锯齿明显），
            // 只把背景刷白、去掉边框，观感已经够干净。
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch { }
        }

        public void SetPercent(int p)
        {
            if (p < 0) p = 0;
            if (p > 100) p = 100;
            _percent = p;
            if (IsHandleCreated) BeginInvoke((MethodInvoker)Invalidate);
        }

        public void SetText(string t)
        {
            _text = t;
            if (IsHandleCreated) BeginInvoke((MethodInvoker)Invalidate);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Color.White);

            var frame = new Rectangle(0, 0, ClientSize.Width - 1, ClientSize.Height - 1);
            Theme.Stroke(g, frame, Theme.Line, Theme.S(14), 1);

            Image ic = null;
            try { ic = Icon != null ? Icon.ToBitmap() : null; } catch { }
            int isz = Theme.S(38);
            var ir = new Rectangle(Theme.S(24), Theme.S(24), isz, isz);
            if (ic != null)
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.DrawImage(ic, ir);
            }
            else Theme.Fill(g, ir, Theme.Ink, Theme.S(9));

            var tr = new Rectangle(ir.Right + Theme.S(12), Theme.S(24),
                                   ClientSize.Width - ir.Right - Theme.S(40), Theme.S(22));
            TextRenderer.DrawText(g, "首次启动，正在准备运行环境", Theme.F(14f, true), tr,
                                  Theme.Ink, Theme.TLeft);

            var sr = new Rectangle(ir.Right + Theme.S(12), Theme.S(45),
                                   ClientSize.Width - ir.Right - Theme.S(40), Theme.S(18));
            TextRenderer.DrawText(g, _text, Theme.F(11.5f, false), sr, Theme.Ink2, Theme.TLeft);

            int h = Theme.S(4);
            int by = ClientSize.Height - Theme.S(26);
            int bx = Theme.S(24);
            int bw = ClientSize.Width - Theme.S(48);
            Theme.Fill(g, new Rectangle(bx, by, bw, h), Color.FromArgb(236, 236, 240), h / 2);
            if (_percent > 0)
                Theme.Fill(g, new Rectangle(bx, by,
                    Math.Max(h, (int)Math.Round(bw * (_percent / 100.0))), h),
                    Theme.Ink, h / 2);

            var pr = new Rectangle(bx, by - Theme.S(16), bw, Theme.S(14));
            TextRenderer.DrawText(g, _percent + "%", Theme.F(10.5f, false), pr,
                                  Theme.Ink3, TextFormatFlags.Right | TextFormatFlags.VerticalCenter |
                                  TextFormatFlags.NoPadding);
        }
    }

    internal static class FirstRun
    {
        /// <summary>
        /// 单文件版解压内嵌运行时。已解压或文件夹版直接返回 true。
        /// interactive=false 时（命令行模式）不弹窗，静默完成。
        /// </summary>
        public static bool Ensure(bool interactive, out string error)
        {
            error = null;
            if (!Bundle.HasPayload() || Bundle.IsExtracted()) return true;

            SplashForm splash = null;
            if (interactive)
            {
                splash = new SplashForm();
                splash.Show();
                splash.Refresh();
                Application.DoEvents();
            }

            Exception failure = null;
            var worker = new Thread(delegate()
            {
                try
                {
                    Bundle.Extract(delegate(int pct)
                    {
                        if (splash != null) splash.SetPercent(pct);
                        if (interactive) Application.DoEvents();
                    });
                }
                catch (Exception ex) { failure = ex; }
            });
            worker.IsBackground = true;
            worker.Start();

            while (worker.IsAlive)
            {
                Application.DoEvents();
                Thread.Sleep(30);
            }

            if (splash != null) { splash.Close(); splash.Dispose(); }

            if (failure != null)
            {
                error = "准备运行环境失败：\r\n" + failure.Message +
                        "\r\n\r\n可以手动删除下面这个目录后重试：\r\n" + Bundle.CacheDir();
                return false;
            }

            Bundle.CleanupOldCache();
            return true;
        }
    }
}
