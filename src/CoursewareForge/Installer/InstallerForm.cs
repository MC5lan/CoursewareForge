using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace CoursewareForge
{
    /// <summary>
    /// 安装器主窗体。
    ///
    /// 两种目标：
    ///   · 本机安装 —— 默认 %LOCALAPPDATA%\Programs\CoursewareForge，不写 Program Files、
    ///     不需要管理员权限，教室里没有管理员账号的机器也能装。
    ///   · U 盘安装 —— 选任意可写盘符，装成绿色版：程序与运行时都在 U 盘里，
    ///     换机器插上就能用，不留痕迹。
    ///
    /// 安装内容就是单文件版 exe 内嵌的那份归档（runtime + engine + 图标 + 说明），
    /// 展开到目标目录后再写入程序本体与卸载信息。
    /// </summary>
    internal class InstallerForm : Form
    {
        const string AppName = "课件离线放映包";
        const string AppExe = "CoursewareForge.exe";
        const string UninstallExe = "Uninstall.exe";
        const string PayloadResource = "CoursewareForge.installer.payload";
        const string AppPayloadResource = "CoursewareForge.installer.app";

        // ---------- 状态 ----------
        bool _portable;                       // false=本机安装, true=U 盘/绿色
        string _target;                       // 实际安装目录
        bool _busy;
        int _progress;
        string _stage = "";
        Exception _error;
        bool _done;

        // ---------- 控件 ----------
        Segment _segScope;
        TextBox _txtPath;
        PillButton _btnBrowse;
        Check _chkDesktop;
        Check _chkLaunch;
        PillButton _btnInstall;
        PillButton _btnExit;
        Label _lblHint;
        Label _lblFree;
        List<string> _drives = new List<string>();

        public InstallerForm()
        {
            Theme.Init();
            BuildUi();
            ApplyMode(false);
        }

        // ---------- 界面 ----------

        void BuildUi()
        {
            Text = AppName + " 安装";
            AutoScaleMode = AutoScaleMode.None;
            ClientSize = new Size(Theme.S(640), Theme.S(536));
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Theme.Bg;
            Font = Theme.F(13f, false);
            DoubleBuffered = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch { }

            var head = new Panel();
            head.Dock = DockStyle.Top;
            head.Height = Theme.S(104);
            head.Paint += PaintHead;

            var bodyOuter = new Panel();
            bodyOuter.Dock = DockStyle.Fill;
            bodyOuter.BackColor = Theme.Bg;
            bodyOuter.Padding = new Padding(Theme.S(32), 0, Theme.S(32), 0);

            // Panel.Padding 只作用于 Dock/Anchor 的子控件；这里的控件是绝对定位的，
            // 必须再套一层 Dock=Fill 的容器承接内边距，否则内容会贴着窗口左边缘。
            var body = new Panel();
            body.Dock = DockStyle.Fill;
            body.BackColor = Theme.Bg;
            bodyOuter.Controls.Add(body);

            var footOuter = new Panel();
            footOuter.Dock = DockStyle.Bottom;
            footOuter.Height = Theme.S(88);
            footOuter.Padding = new Padding(Theme.S(32), 0, Theme.S(32), 0);
            footOuter.Paint += delegate(object s, PaintEventArgs e)
            {
                using (var pen = new Pen(Theme.Line))
                    e.Graphics.DrawLine(pen, 0, 0, ((Control)s).Width, 0);
            };

            var foot = new Panel();
            foot.Dock = DockStyle.Fill;
            footOuter.Controls.Add(foot);

            // --- 安装位置 ---
            var lbl1 = MakeLabel("安装位置");
            lbl1.Location = new Point(0, Theme.S(4));
            body.Controls.Add(lbl1);

            _segScope = new Segment();
            _segScope.Items = new string[] { "安装到本机", "安装到 U 盘" };
            _segScope.SelectedIndex = 0;
            _segScope.Location = new Point(0, Theme.S(28));
            _segScope.Size = new Size(Theme.S(300), Theme.S(34));
            _segScope.SelectedChanged += delegate { ApplyMode(_segScope.SelectedIndex == 1); };
            body.Controls.Add(_segScope);

            // --- 目录 ---
            var lbl2 = MakeLabel("目标文件夹");
            lbl2.Location = new Point(0, Theme.S(78));
            body.Controls.Add(lbl2);

            _txtPath = new TextBox();
            _txtPath.Location = new Point(0, Theme.S(102));
            _txtPath.Size = new Size(Theme.S(444), Theme.S(28));
            _txtPath.Font = Theme.F(12.5f, false);
            _txtPath.BorderStyle = BorderStyle.FixedSingle;
            _txtPath.TextChanged += delegate { OnPathChanged(); };
            body.Controls.Add(_txtPath);

            _btnBrowse = new PillButton();
            _btnBrowse.Text = "浏览…";
            _btnBrowse.Size = new Size(Theme.S(92), Theme.S(28));
            _btnBrowse.Location = new Point(Theme.S(452), Theme.S(102));
            _btnBrowse.Click += delegate { BrowseTarget(); };
            body.Controls.Add(_btnBrowse);

            _lblFree = new Label();
            _lblFree.AutoSize = false;
            _lblFree.Font = Theme.F(11f, false);
            _lblFree.ForeColor = Theme.Ink3;
            _lblFree.Location = new Point(0, Theme.S(134));
            _lblFree.Size = new Size(Theme.S(576), Theme.S(18));
            body.Controls.Add(_lblFree);

            // --- 选项 ---
            _chkDesktop = new Check();
            _chkDesktop.Text = "在桌面创建快捷方式";
            _chkDesktop.Checked = true;
            _chkDesktop.Location = new Point(0, Theme.S(168));
            _chkDesktop.Size = new Size(Theme.S(240), Theme.S(22));
            body.Controls.Add(_chkDesktop);

            _chkLaunch = new Check();
            _chkLaunch.Text = "安装完成后启动程序";
            _chkLaunch.Checked = true;
            _chkLaunch.Location = new Point(0, Theme.S(196));
            _chkLaunch.Size = new Size(Theme.S(240), Theme.S(22));
            body.Controls.Add(_chkLaunch);

            // --- 说明 ---
            _lblHint = new Label();
            _lblHint.AutoSize = false;
            _lblHint.Font = Theme.F(11.5f, false);
            _lblHint.ForeColor = Theme.Ink2;
            _lblHint.Location = new Point(0, Theme.S(232));
            _lblHint.Size = new Size(Theme.S(576), Theme.S(96));
            body.Controls.Add(_lblHint);

            // --- 底部按钮 ---
            _btnInstall = new PillButton();
            _btnInstall.Text = "开始安装";
            _btnInstall.Primary = true;
            _btnInstall.Size = new Size(Theme.S(126), Theme.S(38));
            _btnInstall.Click += delegate { StartInstall(); };
            foot.Controls.Add(_btnInstall);

            _btnExit = new PillButton();
            _btnExit.Text = "取消";
            _btnExit.Size = new Size(Theme.S(84), Theme.S(38));
            _btnExit.Click += delegate { Close(); };
            foot.Controls.Add(_btnExit);

            Controls.Add(bodyOuter);
            Controls.Add(footOuter);
            Controls.Add(head);

            LayoutButtons();
            body.Resize += delegate { LayoutButtons(); };
        }

        void LayoutButtons()
        {
            if (_btnInstall == null) return;

            // 按钮放在 foot 里，foot 已被外层容器内缩 32px，所以这里按 foot 宽度算
            var foot = _btnInstall.Parent;
            int right = (foot != null ? foot.ClientSize.Width : Width);
            int y = Theme.S(28);
            _btnInstall.Location = new Point(right - _btnInstall.Width, y);
            _btnExit.Location = new Point(_btnInstall.Left - Theme.S(8) - _btnExit.Width, y);

            if (_btnBrowse != null && _btnBrowse.Parent != null)
            {
                int w = _btnBrowse.Parent.ClientSize.Width;
                _txtPath.Width = w - _btnBrowse.Width - Theme.S(8);
                _btnBrowse.Left = _txtPath.Right + Theme.S(8);
                _lblFree.Width = w;
                _lblHint.Width = w;
            }
        }

        Label MakeLabel(string text)
        {
            var l = new Label();
            l.Text = text;
            l.AutoSize = false;
            l.Font = Theme.F(11.5f, false);
            l.ForeColor = Theme.Ink3;
            l.Size = new Size(Theme.S(200), Theme.S(16));
            return l;
        }

        void PaintHead(object sender, PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;

            Image ic = null;
            try { ic = Icon != null ? Icon.ToBitmap() : null; } catch { }
            int isz = Theme.S(44);
            var ir = new Rectangle(Theme.S(32), Theme.S(26), isz, isz);
            if (ic != null)
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.DrawImage(ic, ir);
            }
            else Theme.Fill(g, ir, Theme.Ink, Theme.S(10));

            var tr = new Rectangle(ir.Right + Theme.S(14), Theme.S(22),
                                   ClientSize.Width - ir.Right - Theme.S(60), Theme.S(26));
            TextRenderer.DrawText(g, "安装 " + AppName, Theme.F(18f, true), tr,
                                  Theme.Ink, Theme.TLeft);

            var sr = new Rectangle(ir.Right + Theme.S(14), Theme.S(48),
                                   ClientSize.Width - ir.Right - Theme.S(60), Theme.S(20));
            TextRenderer.DrawText(g, "把 PPT / 希沃课件变成可双击放映的离线网页",
                                  Theme.F(11.5f, false), sr, Theme.Ink2, Theme.TLeft);
        }

        // ---------- 模式切换 ----------

        /// <summary>供离屏截图使用：切到 U 盘模式。</summary>
        public void SelectPortable()
        {
            _segScope.SelectedIndex = 1;
            ApplyMode(true);
        }

        void ApplyMode(bool portable)
        {
            _portable = portable;
            _drives.Clear();

            if (!portable)
            {
                string def = Path.Combine(Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Programs"), "CoursewareForge");
                _txtPath.Text = def;
                _lblHint.Text =
                    "装到当前用户目录，不需要管理员权限，教室里没有管理员账号也能装。\r\n" +
                    "程序与内置运行时会一起装到上面这个文件夹，卸载时删掉即可。";
            }
            else
            {
                // 列出所有可写盘符，优先选可移动盘（U 盘），没有才退回固定盘
                string best = null;
                string bestKind = "";
                var fixedDrives = new List<string>();

                try
                {
                    foreach (var d in DriveInfo.GetDrives())
                    {
                        if (!d.IsReady) continue;
                        if (d.DriveType != DriveType.Removable &&
                            d.DriveType != DriveType.Fixed) continue;
                        if (d.Name.StartsWith("A:", StringComparison.OrdinalIgnoreCase) ||
                            d.Name.StartsWith("B:", StringComparison.OrdinalIgnoreCase)) continue;

                        _drives.Add(d.Name);

                        // 根目录要可写才算候选
                        try
                        {
                            string probe = Path.Combine(d.Name, ".cf-write-test");
                            File.WriteAllText(probe, "1");
                            File.Delete(probe);
                        }
                        catch { continue; }

                        if (d.DriveType == DriveType.Removable)
                        {
                            if (best == null) { best = d.Name; bestKind = "U 盘"; }
                        }
                        else
                        {
                            fixedDrives.Add(d.Name);
                        }
                    }
                }
                catch { }

                if (best == null && fixedDrives.Count > 0)
                {
                    best = fixedDrives[fixedDrives.Count - 1];
                    bestKind = "本地磁盘";
                }
                if (best == null) { best = "D:\\"; bestKind = ""; }

                _txtPath.Text = Path.Combine(best, "CoursewareForge");
                _lblHint.Text = (bestKind == "U 盘"
                        ? "已选中可移动磁盘 " + best.TrimEnd('\\') + "。\r\n"
                        : "没有检测到可移动磁盘，先选中本地磁盘 " + best.TrimEnd('\\') + "。\r\n"
                          + "如果要装进 U 盘，请插好 U 盘后点「浏览…」选择它的盘符。\r\n")
                    + "装到 U 盘后是可随身带的绿色版：程序与运行时都在 U 盘里，\r\n"
                    + "换台机器插上就能用，不在本机留任何东西（不写注册表、不装服务）。\r\n"
                    + "建议预留 60 MB 以上空间。";
            }

            _chkDesktop.Text = portable ? "在 U 盘根目录创建快捷方式" : "在桌面创建快捷方式";
            _chkDesktop.Checked = !portable;
            UpdateFreeSpace();
        }

        void OnPathChanged()
        {
            _target = (_txtPath.Text ?? "").Trim();
            UpdateFreeSpace();
        }

        void UpdateFreeSpace()
        {
            if (_lblFree == null) return;
            string p = _txtPath.Text;
            if (string.IsNullOrEmpty(p))
            {
                _lblFree.Text = "";
                return;
            }
            try
            {
                string root = Path.GetPathRoot(p);
                if (string.IsNullOrEmpty(root)) { _lblFree.Text = ""; return; }
                var di = new DriveInfo(root);
                if (!di.IsReady) { _lblFree.Text = "目标盘不可用"; return; }
                double freeMB = di.AvailableFreeSpace / 1048576.0;
                string need = _portable ? "绿色版约需 35 MB" : "约需 35 MB";
                _lblFree.Text = string.Format("{0} 可用 {1:N0} MB · {2}",
                                              root.TrimEnd('\\'), freeMB, need);
                _lblFree.ForeColor = freeMB < 60 ? Theme.Red : Theme.Ink3;
            }
            catch { _lblFree.Text = ""; }
        }

        void BrowseTarget()
        {
            using (var dlg = new FolderBrowserDialog())
            {
                dlg.Description = _portable
                    ? "选择 U 盘或任意可移动磁盘上的文件夹"
                    : "选择安装文件夹";
                dlg.ShowNewFolderButton = true;
                try
                {
                    string cur = _txtPath.Text;
                    if (!string.IsNullOrEmpty(cur))
                    {
                        string parent = Path.GetDirectoryName(cur);
                        if (Directory.Exists(parent)) dlg.SelectedPath = parent;
                    }
                }
                catch { }
                if (dlg.ShowDialog(this) == DialogResult.OK)
                    _txtPath.Text = Path.Combine(dlg.SelectedPath, "CoursewareForge");
            }
        }

        // ---------- 安装 ----------

        void StartInstall()
        {
            if (_busy) return;

            string target = (_txtPath.Text ?? "").Trim().TrimEnd('\\');
            if (target.Length == 0)
            {
                MessageBox.Show(this, "请先选择安装位置。", "安装位置未填写",
                                MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            if (!Path.IsPathRooted(target))
            {
                MessageBox.Show(this, "请填写完整路径，例如 D:\\CoursewareForge。",
                                "路径不完整", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            target = Path.GetFullPath(target);

            // 不许装到系统目录或盘符根目录
            string root = Path.GetPathRoot(target);
            if (string.Equals(target.TrimEnd('\\'), root.TrimEnd('\\'),
                              StringComparison.OrdinalIgnoreCase))
            {
                MessageBox.Show(this, "不能直接装到磁盘根目录，请选一个子文件夹。",
                                "安装位置不合适", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            string win = Environment.GetFolderPath(Environment.SpecialFolder.System);
            win = Path.GetDirectoryName(win);
            if (target.StartsWith(win, StringComparison.OrdinalIgnoreCase))
            {
                MessageBox.Show(this, "不能装到 Windows 目录。", "安装位置不合适",
                                MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            // 已有安装：确认覆盖
            if (File.Exists(Path.Combine(target, AppExe)))
            {
                var r = MessageBox.Show(this,
                    "这个位置已经装过一份：\r\n" + target + "\r\n\r\n继续安装会覆盖原有程序（你自己放的课件不受影响）。",
                    "确认覆盖", MessageBoxButtons.OKCancel, MessageBoxIcon.Question);
                if (r != DialogResult.OK) return;
            }

            // 可写性检查
            try
            {
                if (!Directory.Exists(target)) Directory.CreateDirectory(target);
                string probe = Path.Combine(target, ".cf-write-test");
                File.WriteAllText(probe, "1");
                File.Delete(probe);
            }
            catch (Exception ex)
            {
                MessageBox.Show(this,
                    "这个位置无法写入，请换一个文件夹（或确认 U 盘没有写保护）。\r\n\r\n" + ex.Message,
                    "无法安装", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }

            _target = target;
            _busy = true;
            _done = false;
            _progress = 0;
            _stage = "准备中…";
            _error = null;

            _btnInstall.Enabled = false;
            _btnExit.Enabled = false;
            _segScope.Enabled = false;
            _txtPath.Enabled = false;
            _btnBrowse.Enabled = false;
            _chkDesktop.Enabled = false;
            _chkLaunch.Enabled = false;
            _btnInstall.Text = "安装中…";

            var t = new Thread(RunInstall);
            t.IsBackground = true;
            t.Start();
            StartPump();
        }

        /// <summary>用计时器把后台进度刷到界面（.NET 3.5 下跨线程更新控件要走这个）。</summary>
        void StartPump()
        {
            var timer = new System.Windows.Forms.Timer();
            timer.Interval = 120;
            timer.Tick += delegate
            {
                if (!_busy)
                {
                    timer.Stop();
                    timer.Dispose();
                    OnInstallFinished();
                    return;
                }
                _btnInstall.Text = _stage + "  " + _progress + "%";
                _lblFree.Text = _stage;
                if (_progress > 0) _btnInstall.Invalidate();
            };
            timer.Start();
        }

        void RunInstall()
        {
            try
            {
                _stage = "校验安装包";
                Report(2);

                var asm = Assembly.GetExecutingAssembly();
                using (var s = asm.GetManifestResourceStream(PayloadResource))
                {
                    if (s == null) throw new InvalidDataException("安装包内容缺失");
                }
                using (var s = asm.GetManifestResourceStream(AppPayloadResource))
                {
                    if (s == null) throw new InvalidDataException("程序文件缺失");
                }

                _stage = "展开程序文件";
                Report(5);

                // 1) 先把程序本体（主 exe 与卸载程序）解出来，放到临时目录
                string staging = Path.Combine(Path.GetTempPath(),
                    "cf-setup-" + Guid.NewGuid().ToString("N"));
                try
                {
                    using (var s = asm.GetManifestResourceStream(AppPayloadResource))
                        Payload.Extract(s, staging, delegate(int p)
                        {
                            Report(5 + p * 5 / 100);
                        });

                    _stage = "创建安装目录";
                    Report(10);

                    if (!Directory.Exists(_target)) Directory.CreateDirectory(_target);

                    _stage = "展开运行时（约 30 MB）";
                    Report(12);

                    // 2) 运行时 + 引擎
                    using (var s = asm.GetManifestResourceStream(PayloadResource))
                        Payload.Extract(s, _target, delegate(int p)
                        {
                            Report(12 + p * 80 / 100);
                        });

                    _stage = "写入程序";
                    Report(93);

                    // 3) 把程序本体拷进去（覆盖旧版本）
                    string mainSrc = Path.Combine(staging, AppExe);
                    if (!File.Exists(mainSrc))
                        throw new FileNotFoundException("安装包内缺少 " + AppExe);
                    File.Copy(mainSrc, Path.Combine(_target, AppExe), true);

                    string unSrc = Path.Combine(staging, UninstallExe);
                    if (File.Exists(unSrc))
                        File.Copy(unSrc, Path.Combine(_target, UninstallExe), true);

                    _stage = "创建快捷方式";
                    Report(96);

                    // 4) 快捷方式
                    string exePath = Path.Combine(_target, AppExe);
                    if (_chkDesktop.Checked)
                    {
                        string lnkDir;
                        if (_portable)
                        {
                            string rootPath = Path.GetPathRoot(_target);
                            lnkDir = rootPath;
                        }
                        else
                        {
                            lnkDir = Environment.GetFolderPath(
                                Environment.SpecialFolder.DesktopDirectory);
                        }
                        string lnk = Path.Combine(lnkDir, "课件离线放映包.lnk");
                        Shortcut.Create(lnk, exePath, "", _target);

                        // 本机安装额外放进开始菜单
                        if (!_portable)
                        {
                            try
                            {
                                var psi = new ProcessStartInfo();
                                psi.FileName = "powershell.exe";
                                psi.UseShellExecute = false;
                                psi.CreateNoWindow = true;
                                PackageShortcut(exePath);
                            }
                            catch { }
                        }
                    }

                    // 5) 记录安装位置，供卸载程序读取
                    WriteInstallInfo(_target, exePath);

                    Report(100);
                    _stage = "完成";
                }
                finally
                {
                    try { if (Directory.Exists(staging)) Directory.Delete(staging, true); }
                    catch { }
                }
            }
            catch (Exception ex)
            {
                _error = ex;
            }
            finally
            {
                _busy = false;
            }
        }

        void PackageShortcut(string exePath)
        {
            try
            {
                string dir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.Programs),
                    "课件离线放映包");
                if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);
                Shortcut.Create(Path.Combine(dir, "课件离线放映包.lnk"), exePath, "", _target);
                Shortcut.Create(Path.Combine(dir, "卸载.lnk"),
                                Path.Combine(_target, UninstallExe), "", _target);
            }
            catch { }
        }

        void WriteInstallInfo(string target, string exePath)
        {
            try
            {
                var sb = new StringBuilder();
                sb.AppendLine("exe=" + exePath);
                sb.AppendLine("dir=" + target);
                sb.AppendLine("portable=" + (_portable ? "1" : "0"));
                sb.AppendLine("version=" + Application.ProductVersion);
                File.WriteAllText(Path.Combine(target, "install-info.ini"),
                                  sb.ToString(), Encoding.UTF8);
            }
            catch { }
        }

        void Report(int pct)
        {
            if (pct < 0) pct = 0;
            if (pct > 100) pct = 100;
            _progress = pct;
        }

        void OnInstallFinished()
        {
            _btnInstall.Enabled = true;
            _btnExit.Enabled = true;
            _segScope.Enabled = true;
            _txtPath.Enabled = true;
            _btnBrowse.Enabled = true;
            _chkDesktop.Enabled = true;
            _chkLaunch.Enabled = true;

            if (_error != null)
            {
                _btnInstall.Text = "开始安装";
                _lblFree.Text = "安装失败";
                MessageBox.Show(this,
                    "安装失败：\r\n" + _error.Message +
                    "\r\n\r\n可以换一个安装位置后重试。",
                    "安装失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }

            _done = true;
            _btnInstall.Text = "已完成";
            _lblFree.Text = "安装完成：" + _target;

            string exePath = Path.Combine(_target, AppExe);
            if (_chkLaunch.Checked)
            {
                try
                {
                    Process.Start(new ProcessStartInfo(exePath) { UseShellExecute = true,
                        WorkingDirectory = _target });
                }
                catch { }
            }

            MessageBox.Show(this,
                "已安装到：\r\n" + _target + "\r\n\r\n" +
                (_portable
                    ? "这是绿色版：把 U 盘带走，插到别的电脑上直接运行该目录里的 "
                      + AppExe + " 即可。"
                    : "可以在桌面快捷方式或开始菜单里找到它。"),
                "安装完成", MessageBoxButtons.OK, MessageBoxIcon.Information);
            Close();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (_busy && !_done)
            {
                var r = MessageBox.Show(this, "正在安装，确定要中止吗？",
                    "确认中止", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning);
                if (r != DialogResult.OK) e.Cancel = true;
            }
            base.OnFormClosing(e);
        }
    }
}
