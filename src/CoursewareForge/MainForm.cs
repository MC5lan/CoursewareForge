using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Text;
using System.Windows.Forms;

namespace CoursewareForge
{
    public class MainForm : Form
    {
        private const string AppTitle = "课件离线放映包";

        private CardList _list;
        private DropZone _drop;
        private ThinBar _bar;
        private Label _status;
        private PillButton _btnAdd;
        private PillButton _btnStart;
        private PillButton _btnClear;
        private PillButton _btnOutput;
        private Check _chkOpen;
        private Check _chkCompress;
        private Segment _segMode;
        private BackgroundWorker _worker;
        private Panel _card;      // 素材卡 / 选项卡
        private Panel _dropHost;
        private Panel _head;
        private Panel _footer;

        private string _lastOutputDir = "";
        private string[] _pending;

        /// <summary>启动时预载的文件（把课件拖到 exe 图标上时由 Program 传入）。</summary>
        public string[] PendingFiles
        {
            get { return _pending; }
            set { _pending = value; }
        }

        public MainForm()
        {
            Theme.Init();
            InitializeUi();
            Load += delegate
            {
                CheckRuntimeOnStart();
                if (_pending != null && _pending.Length > 0)
                {
                    AddPaths(_pending);
                    _pending = null;
                }
            };
        }

        // ---------- 布局 ----------

        private void InitializeUi()
        {
            Text = AppTitle;
            // 所有尺寸都由 Theme.S() 按 DPI 算好，必须关掉 WinForms 的字体自动缩放，
            // 否则它会把已经算准的 Location/Size 再缩一次（实测 17px 的方框被缩成 11px）。
            AutoScaleMode = AutoScaleMode.None;
            ClientSize = new Size(Theme.S(760), Theme.S(620));
            MinimumSize = new Size(Theme.S(660), Theme.S(560));
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Theme.Bg;
            Font = Theme.F(13f, false);
            AllowDrop = true;
            DoubleBuffered = true;
            Icon = LoadAppIcon();

            _head = new Panel();
            _head.Dock = DockStyle.Top;
            _head.Height = Theme.S(104);
            _head.Paint += PaintHeader;

            _footer = new Panel();
            _footer.Dock = DockStyle.Bottom;
            _footer.Height = Theme.S(96);
            _footer.Paint += PaintFooterLine;

            var body = new Panel();
            body.Dock = DockStyle.Fill;
            body.Padding = new Padding(Theme.S(28), 0, Theme.S(28), 0);
            body.BackColor = Theme.Bg;

            // --- 列表卡 ---
            _card = new Panel();
            _card.Dock = DockStyle.Fill;
            _card.BackColor = Theme.Bg;
            _card.Paint += PaintCardFrame;
            _card.Padding = new Padding(Theme.S(1));

            _list = new CardList();
            _list.Dock = DockStyle.Fill;
            _list.BackColor = Color.White;
            _list.Changed += delegate { UpdateButtons(); };

            _drop = new DropZone();
            _drop.Dock = DockStyle.Fill;
            _drop.BackColor = Color.White;
            _drop.Cursor = Cursors.Hand;
            _drop.Click += delegate { AddFilesDialog(); };

            // Dock 填充的控件会忽略 Margin，用一层内边距容器让虚线框与卡片边框拉开距离
            _dropHost = new Panel();
            _dropHost.Dock = DockStyle.Fill;
            _dropHost.BackColor = Color.White;
            _dropHost.Padding = new Padding(Theme.S(10));
            _dropHost.Controls.Add(_drop);

            _card.Controls.Add(_dropHost);
            _card.Controls.Add(_list);

            // --- 选项区 ---
            var opts = new Panel();
            opts.Dock = DockStyle.Bottom;
            opts.Height = Theme.S(76);
            opts.BackColor = Theme.Bg;
            opts.Paint += PaintOptionsBg;

            _segMode = new Segment();
            _segMode.Items = new string[] { "自动", "高保真", "可编辑" };
            _segMode.SelectedIndex = 0;
            _segMode.Location = new Point(Theme.S(1), Theme.S(26));
            _segMode.Size = new Size(Theme.S(252), Theme.S(34));

            _chkCompress = new Check();
            _chkCompress.Text = "压缩媒体";
            _chkCompress.Checked = false;
            _chkCompress.Location = new Point(Theme.S(276), Theme.S(32));
            _chkCompress.Size = new Size(Theme.S(108), Theme.S(22));

            _chkOpen = new Check();
            _chkOpen.Text = "完成后打开";
            _chkOpen.Checked = true;
            // 相邻 Check 不能有重叠：后者一旦被前者覆盖，复选框会被裁成半截。
            // 压缩媒体从 276 起、宽 108，止于 384，这里从 400 开始留 16px 间隙。
            _chkOpen.Location = new Point(Theme.S(400), Theme.S(32));
            _chkOpen.Size = new Size(Theme.S(176), Theme.S(22));

            opts.Controls.Add(_segMode);
            opts.Controls.Add(_chkCompress);
            opts.Controls.Add(_chkOpen);

            var optLabel = new Label();
            optLabel.Text = "解析模式";
            optLabel.AutoSize = false;
            optLabel.Font = Theme.F(11.5f, false);
            optLabel.ForeColor = Theme.Ink3;
            optLabel.Location = new Point(Theme.S(1), Theme.S(8));
            optLabel.Size = new Size(Theme.S(120), Theme.S(16));
            opts.Controls.Add(optLabel);

            body.Controls.Add(_card);
            body.Controls.Add(opts);

            Controls.Add(body);
            Controls.Add(_footer);
            Controls.Add(_head);

            BuildFooter();

            DragEnter += OnDragEnter;
            DragLeave += delegate { SetDropActive(false); };
            DragDrop += OnDragDrop;
            _list.DragEnter += OnDragEnter;
            _list.DragLeave += delegate { SetDropActive(false); };
            _list.DragDrop += OnDragDrop;
            _drop.AllowDrop = true;
            _drop.DragEnter += OnDragEnter;
            _drop.DragLeave += delegate { SetDropActive(false); };
            _drop.DragDrop += OnDragDrop;
            _dropHost.AllowDrop = true;
            _dropHost.DragEnter += OnDragEnter;
            _dropHost.DragLeave += delegate { SetDropActive(false); };
            _dropHost.DragDrop += OnDragDrop;

            _worker = new BackgroundWorker();
            _worker.WorkerReportsProgress = true;
            _worker.DoWork += WorkerDoWork;
            _worker.ProgressChanged += WorkerProgress;
            _worker.RunWorkerCompleted += WorkerCompleted;

            UpdateButtons();
        }

        private void BuildFooter()
        {
            _footer.BackColor = Theme.Bg;

            _status = new Label();
            _status.Text = "就绪";
            _status.AutoSize = false;
            _status.Font = Theme.F(11.5f, false);
            _status.ForeColor = Theme.Ink2;
            _status.TextAlign = ContentAlignment.MiddleLeft;
            _status.AutoEllipsis = true;
            _status.Location = new Point(Theme.S(28), Theme.S(10));
            _status.Size = new Size(Theme.S(400), Theme.S(18));
            _footer.Controls.Add(_status);

            _bar = new ThinBar();
            _bar.Location = new Point(Theme.S(28), Theme.S(34));
            _bar.Size = new Size(Theme.S(704), Theme.S(6));
            _footer.Controls.Add(_bar);

            // 按钮：右下角，主按钮最右
            int y = Theme.S(52);
            _btnStart = new PillButton();
            _btnStart.Text = "开始转换";
            _btnStart.Primary = true;
            _btnStart.Size = new Size(Theme.S(126), Theme.S(38));
            _btnStart.Click += delegate { StartConvert(); };
            _footer.Controls.Add(_btnStart);

            _btnClear = new PillButton();
            _btnClear.Text = "清空";
            _btnClear.Size = new Size(Theme.S(78), Theme.S(38));
            _btnClear.Click += delegate
            {
                _list.ClearAll();
                UpdateButtons();
            };
            _footer.Controls.Add(_btnClear);

            _btnAdd = new PillButton();
            _btnAdd.Text = "添加文件";
            _btnAdd.Size = new Size(Theme.S(96), Theme.S(38));
            _btnAdd.Click += delegate { AddFilesDialog(); };
            _footer.Controls.Add(_btnAdd);

            _btnOutput = new PillButton();
            _btnOutput.Text = "输出目录";
            _btnOutput.Size = new Size(Theme.S(96), Theme.S(38));
            _btnOutput.Enabled = false;
            _btnOutput.Click += delegate { OpenOutputDir(); };
            _footer.Controls.Add(_btnOutput);

            LayoutFooterButtons();
        }

        private void LayoutFooterButtons()
        {
            if (_footer == null || _btnStart == null) return;
            int y = Theme.S(52);
            int right = _footer.ClientSize.Width - Theme.S(28);
            int gap = Theme.S(8);

            _btnStart.Left = right - _btnStart.Width;
            _btnStart.Top = y;
            _btnClear.Left = _btnStart.Left - gap - _btnClear.Width;
            _btnClear.Top = y;
            _btnAdd.Left = _btnClear.Left - gap - _btnAdd.Width;
            _btnAdd.Top = y;
            _btnOutput.Left = _btnAdd.Left - gap - _btnOutput.Width;
            _btnOutput.Top = y;

            _status.Width = Math.Max(Theme.S(160), _btnOutput.Left - Theme.S(28) - Theme.S(12));
            _bar.Width = Math.Max(Theme.S(120), right - Theme.S(28));
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            LayoutFooterButtons();
        }

        // ---------- 绘制 ----------

        private void PaintHeader(object sender, PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;

            // 图标
            Image ic = this.Icon != null ? Icon.ToBitmap() : null;
            int isz = Theme.S(44);
            var ir = new Rectangle(Theme.S(28), Theme.S(28), isz, isz);
            if (ic != null)
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.DrawImage(ic, ir);
            }
            else
            {
                Theme.Fill(g, ir, Theme.Ink, Theme.S(10));
            }

            // 标题
            var tr = new Rectangle(ir.Right + Theme.S(14), Theme.S(24),
                                   _head.Width - ir.Right - Theme.S(60), Theme.S(28));
            TextRenderer.DrawText(g, AppTitle, Theme.F(19f, true), tr,
                                  Theme.Ink, Theme.TLeft);

            // 副标题
            var sr = new Rectangle(ir.Right + Theme.S(14), Theme.S(52),
                                   _head.Width - ir.Right - Theme.S(60), Theme.S(20));
            TextRenderer.DrawText(g, "把 PPT / 希沃课件变成可双击放映的离线网页",
                                  Theme.F(12f, false), sr, Theme.Ink2, Theme.TLeft);
        }

        private void PaintFooterLine(object sender, PaintEventArgs e)
        {
            using (var pen = new Pen(Theme.Line))
                e.Graphics.DrawLine(pen, Theme.S(28), 0, _footer.Width - Theme.S(28), 0);
        }

        private void PaintOptionsBg(object sender, PaintEventArgs e)
        {
            using (var pen = new Pen(Theme.Line))
                e.Graphics.DrawLine(pen, Theme.S(1), 0, ((Control)sender).Width - Theme.S(1), 0);
        }

        private void PaintCardFrame(object sender, PaintEventArgs e)
        {
            // 卡片外框：1px 细线 + 14 圆角。子控件已按 12px 内缩，边框不会被压住。
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            var r = new Rectangle(0, 0, _card.Width - 1, _card.Height - 1);
            Theme.Fill(g, r, Color.White, Theme.S(14));
            Theme.Stroke(g, r, Theme.Line, Theme.S(14), 1);
        }

        private Icon LoadAppIcon()
        {
            // 优先取程序自身资源里编进去的图标（build_app.bat 用 /win32icon 塞进去），
            // 这样 exe 复制到哪里、改没改名，界面图标都和文件图标一致。
            try
            {
                var ic = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
                if (ic != null) return ic;
            }
            catch { }
            // 回退：程序目录或引擎资源目录里的 app.ico
            foreach (var p in new string[] {
                Path.Combine(Engine.AppDir(), "app.ico"),
                Path.Combine(Engine.AppDir(), @"engine\assets\app.ico") })
            {
                try { if (File.Exists(p)) return new Icon(p); }
                catch { }
            }
            return null;
        }

        private void SetDropActive(bool on)
        {
            if (_drop == null) return;
            _drop.Active = on;
            _drop.Invalidate();
        }

        private void CheckRuntimeOnStart()
        {
            _status.Text = "正在检查内置运行时…";
            Cursor = Cursors.WaitCursor;
            try
            {
                string err = Engine.ProbeRuntime();
                if (err == null)
                {
                    _status.Text = "就绪 · " + Engine.RuntimeInfo();
                }
                else
                {
                    _status.Text = "内置运行时不可用";
                    _btnStart.Enabled = false;
                    MessageBox.Show(this, err, "无法启动转换引擎",
                        MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
            }
            finally { Cursor = Cursors.Default; }
            SyncListViews();
        }

        private void SyncListViews()
        {
            bool has = _list.Rows.Count > 0;
            _dropHost.Visible = !has;
            _list.Visible = has;
        }

        // ---------- 文件 ----------

        private void OnDragEnter(object sender, DragEventArgs e)
        {
            if (!e.Data.GetDataPresent(DataFormats.FileDrop)) { e.Effect = DragDropEffects.None; return; }
            var files = (string[])e.Data.GetData(DataFormats.FileDrop);
            foreach (var f in files)
            {
                if (Directory.Exists(f) || Engine.IsSupported(f))
                {
                    e.Effect = DragDropEffects.Copy;
                    SetDropActive(true);
                    return;
                }
            }
            e.Effect = DragDropEffects.None;
        }

        private void OnDragDrop(object sender, DragEventArgs e)
        {
            SetDropActive(false);
            if (!e.Data.GetDataPresent(DataFormats.FileDrop)) return;
            AddPaths((string[])e.Data.GetData(DataFormats.FileDrop));
        }

        private void AddFilesDialog()
        {
            using (var dlg = new OpenFileDialog())
            {
                dlg.Title = "选择课件";
                dlg.Filter = "课件文件|*.pptx;*.enbx;*.ppt|PowerPoint|*.pptx;*.ppt|希沃白板|*.enbx|所有文件|*.*";
                dlg.Multiselect = true;
                if (dlg.ShowDialog(this) == DialogResult.OK) AddPaths(dlg.FileNames);
            }
        }

        private void AddPaths(string[] paths)
        {
            int skipped = 0;
            Cursor = Cursors.WaitCursor;
            try
            {
                foreach (var p in paths)
                {
                    if (Directory.Exists(p))
                    {
                        foreach (var pat in new string[] { "*.pptx", "*.enbx", "*.ppt" })
                            foreach (var f in SafeFiles(p, pat)) AddOne(f);
                    }
                    else if (Engine.IsSupported(p)) AddOne(p);
                    else skipped++;
                }
            }
            finally { Cursor = Cursors.Default; }

            if (skipped > 0)
                _status.Text = "已跳过 " + skipped + " 个不支持的文件（只支持 .pptx / .enbx / .ppt）";
            else
                _status.Text = "共 " + _list.Rows.Count + " 份待转换";
            SyncListViews();
            UpdateButtons();
        }

        private static string[] SafeFiles(string dir, string pattern)
        {
            try { return Directory.GetFiles(dir, pattern, SearchOption.TopDirectoryOnly); }
            catch { return new string[0]; }
        }

        private void AddOne(string path)
        {
            string full = path;
            foreach (var r in _list.Rows)
                if (string.Equals(r.Path, full, StringComparison.OrdinalIgnoreCase)) return;

            string ext = Path.GetExtension(path).ToLowerInvariant();
            string tag = ext == ".enbx" ? "希沃白板" : "PowerPoint";
            string size = "";
            try
            {
                long n = new FileInfo(path).Length;
                size = n >= 1048576
                    ? (n / 1048576.0).ToString("0.#") + " MB"
                    : Math.Max(1, n / 1024) + " KB";
            }
            catch { }
            _list.Add(Path.GetFileName(path), full, tag + (size.Length > 0 ? " · " + size : ""));
        }

        private void UpdateButtons()
        {
            bool has = _list.Rows.Count > 0;
            bool busy = _worker != null && _worker.IsBusy;
            _btnStart.Enabled = has && !busy;
            _btnClear.Enabled = has && !busy;
            _btnAdd.Enabled = !busy;
            _btnOutput.Enabled = !busy && !string.IsNullOrEmpty(_lastOutputDir)
                                 && Directory.Exists(_lastOutputDir);
            if (_segMode != null) _segMode.Enabled = !busy;
            if (_chkCompress != null) _chkCompress.Enabled = !busy;
            if (_chkOpen != null) _chkOpen.Enabled = !busy;
            SyncListViews();
        }

        // ---------- 转换 ----------

        private void StartConvert()
        {
            if (_worker.IsBusy) return;
            if (!Engine.RuntimeReady())
            {
                MessageBox.Show(this,
                    "缺少内置运行时：\r\n" + Engine.PythonPath() +
                    "\r\n\r\n请确认软件是完整解压的，不要只复制 exe。",
                    "无法转换", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
            string probe = Engine.ProbeRuntime();
            if (probe != null)
            {
                MessageBox.Show(this, probe, "无法启动转换引擎",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }

            var job = new Job();
            job.Rows = new List<CardList.Row>(_list.Rows);
            job.Mode = _segMode.SelectedIndex;
            job.Compress = _chkCompress.Checked;
            job.OpenWhenDone = _chkOpen.Checked;

            foreach (var r in job.Rows) { r.State = 0; r.Error = null; }
            _bar.Value = 0;
            _list.Invalidate();
            _worker.RunWorkerAsync(job);
            UpdateButtons();
        }

        private void WorkerDoWork(object sender, DoWorkEventArgs e)
        {
            var job = (Job)e.Argument;
            var w = (BackgroundWorker)sender;
            int n = job.Rows.Count;
            for (int i = 0; i < n; i++)
            {
                var row = job.Rows[i];
                if (row == null) continue;

                int lo = (int)(i * 100.0 / n);
                int span = (int)(100.0 / n);

                w.ReportProgress(lo, new UiMsg(row, "准备"));
                row.State = 1;

                var done = row;
                var res = Engine.Convert(row.Path, job.Mode, job.Compress, null, null,
                    delegate(string stage, int pct)
                    {
                        int v = lo + span * pct / 100;
                        w.ReportProgress(Math.Min(99, v), new UiMsg(done, stage));
                    });

                if (res.Ok)
                {
                    row.State = 2;
                    row.Sub = Path.GetFileName(res.Html);
                    row.Error = null;
                }
                else
                {
                    row.State = 3;
                    row.Error = res.Error;
                }
                w.ReportProgress(Math.Min(99, lo + span),
                                 new UiMsg(row, res.Ok ? "完成" : "失败"));
            }
            e.Result = job;
        }

        private void WorkerProgress(object sender, ProgressChangedEventArgs e)
        {
            _bar.Value = Math.Max(0, Math.Min(100, e.ProgressPercentage));
            var msg = e.UserState as UiMsg;
            if (msg != null && msg.Row != null)
                _status.Text = msg.Row.Name + " — " + msg.Text;
            _list.Invalidate();
        }

        private void WorkerCompleted(object sender, RunWorkerCompletedEventArgs e)
        {
            _bar.Value = 100;
            var job = e.Result as Job;
            if (job != null)
            {
                int ok = 0, bad = 0;
                string firstHtml = null;
                foreach (var it in job.Rows)
                {
                    if (it == null) continue;
                    if (it.State == 2)
                    {
                        ok++;
                        string outPath = Path.Combine(
                            Path.GetDirectoryName(it.Path),
                            Path.GetFileNameWithoutExtension(it.Path) + ".html");
                        if (firstHtml == null) firstHtml = outPath;
                        _lastOutputDir = Path.GetDirectoryName(outPath);
                    }
                    else if (it.State == 3) bad++;
                }
                _status.Text = string.Format("完成：成功 {0} 份，失败 {1} 份", ok, bad);

                if (bad > 0)
                {
                    var sb = new StringBuilder();
                    int shown = 0;
                    foreach (var it in job.Rows)
                    {
                        if (it == null || it.State != 3) continue;
                        if (shown++ >= 3) { sb.AppendLine("……"); break; }
                        sb.AppendLine("· " + it.Name);
                        string err = it.Error ?? "未知错误";
                        foreach (var ln in err.Split('\n'))
                            if (ln.Trim().Length > 0) sb.AppendLine("    " + ln.Trim());
                        sb.AppendLine();
                    }
                    MessageBox.Show(this, sb.ToString(), "部分课件转换失败",
                        MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
                else if (ok > 0)
                {
                    _bar.Value = 100;
                }
                if (job.OpenWhenDone && firstHtml != null) OpenHtml(firstHtml);
            }
            UpdateButtons();
        }

        private void OpenHtml(string path)
        {
            try { Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); }
            catch (Exception ex) { MessageBox.Show(this, ex.Message, "打开失败"); }
        }

        private void OpenOutputDir()
        {
            if (!Directory.Exists(_lastOutputDir)) return;
            try { Process.Start("explorer.exe", "\"" + _lastOutputDir + "\""); }
            catch { }
        }

        private class Job
        {
            public List<CardList.Row> Rows;
            public int Mode;
            public bool Compress;
            public bool OpenWhenDone;
        }

        private class UiMsg
        {
            public CardList.Row Row;
            public string Text;
            public UiMsg(CardList.Row r, string t) { Row = r; Text = t; }
        }
    }

    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            // 隐藏的自检开关：--ui-shot <输出png> [预载文件...]
            // 把真实窗口离屏渲染成 PNG，用于开发期核对像素，不参与正常使用流程。
            if (args != null && args.Length >= 2 && args[0] == "--ui-shot")
            {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                string outPath = args[1];
                var f = new MainForm();
                if (args.Length > 2) f.PendingFiles = Slice(args, 2);
                f.Show();
                Application.DoEvents();
                for (int i = 0; i < 40; i++)
                    { System.Threading.Thread.Sleep(50); Application.DoEvents(); }
                using (var bmp = new Bitmap(f.Width, f.Height))
                {
                    f.DrawToBitmap(bmp, new Rectangle(0, 0, f.Width, f.Height));
                    bmp.Save(outPath, System.Drawing.Imaging.ImageFormat.Png);
                }
                f.Close();
                return;
            }

            // 带 - 开头的走命令行；否则如果参数是文件路径，就当「把课件拖到 exe 图标上」，
            // 打开界面并预载这些文件。
            if (args != null && args.Length > 0 && args[0].StartsWith("-"))
            {
                string prepErr;
                if (!FirstRun.Ensure(false, out prepErr))
                {
                    Console.Error.WriteLine(prepErr);
                    Environment.ExitCode = 3;
                    return;
                }
                Environment.ExitCode = Cli.Run(args);
                return;
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            // 单文件版首次启动：先把内嵌的运行时解压出来（带进度窗口）
            string err;
            if (!FirstRun.Ensure(true, out err))
            {
                MessageBox.Show(err, "无法启动", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }

            var form = new MainForm();
            if (args != null && args.Length > 0)
                form.PendingFiles = args;
            Application.Run(form);
        }

        static string[] Slice(string[] a, int from)
        {
            var r = new string[a.Length - from];
            Array.Copy(a, from, r, 0, r.Length);
            return r;
        }
    }
}
