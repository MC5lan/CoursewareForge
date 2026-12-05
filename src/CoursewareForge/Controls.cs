using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace CoursewareForge
{
    /// <summary>胶囊按钮：主按钮墨底白字，次按钮浅灰底墨字。</summary>
    internal class PillButton : Control
    {
        public bool Primary;
        bool _hover, _down;

        public PillButton()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
            Font = Theme.F(14f, true);
        }

        protected override void OnMouseEnter(EventArgs e) { _hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _hover = false; _down = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { _down = true; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { _down = false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Parent != null ? Parent.BackColor : Theme.Bg);

            Color fill, text;
            if (Primary)
            {
                // 禁用态也保留墨色，只降一点饱和度：整块变灰会让人以为按钮坏了。
                if (!Enabled) { fill = Color.FromArgb(178, 178, 186); text = Color.White; }
                else if (_down) { fill = Color.FromArgb(44, 44, 50); text = Color.White; }
                else if (_hover) { fill = Color.FromArgb(36, 36, 42); text = Color.White; }
                else { fill = Theme.Ink; text = Color.White; }
            }
            else
            {
                if (!Enabled) { fill = Color.FromArgb(246, 246, 248); text = Color.FromArgb(180, 180, 188); }
                else if (_down) { fill = Color.FromArgb(226, 226, 231); text = Theme.Ink; }
                else if (_hover) { fill = Color.FromArgb(234, 234, 239); text = Theme.Ink; }
                else { fill = Color.FromArgb(242, 242, 245); text = Theme.Ink; }
            }

            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            Theme.Fill(g, r, fill, Theme.S(11));
            TextRenderer.DrawText(g, Text, Font, ClientRectangle, text,
                                  TextFormatFlags.HorizontalCenter |
                                  TextFormatFlags.VerticalCenter |
                                  TextFormatFlags.NoPadding);
        }
    }

    /// <summary>macOS 风格分段控件：浅灰轨道，白色滑块，滑块带细边与落影。</summary>
    internal class Segment : Control
    {
        public string[] Items = new string[0];
        public int SelectedIndex;
        public event EventHandler SelectedChanged;

        int _hover = -1;

        public Segment()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
            Font = Theme.F(13f, false);
        }

        int IndexAt(int x)
        {
            if (Items.Length == 0) return -1;
            float w = (Width - 4f) / Items.Length;
            int i = (int)((x - 2f) / w);
            return Math.Max(0, Math.Min(Items.Length - 1, i));
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            int i = IndexAt(e.X);
            if (i != _hover) { _hover = i; Invalidate(); }
            base.OnMouseMove(e);
        }

        protected override void OnMouseLeave(EventArgs e) { _hover = -1; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            int i = IndexAt(e.X);
            if (i >= 0 && i != SelectedIndex)
            {
                SelectedIndex = i;
                Invalidate();
                if (SelectedChanged != null) SelectedChanged(this, EventArgs.Empty);
            }
            base.OnMouseDown(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Parent != null ? Parent.BackColor : Theme.Bg);
            if (Items.Length == 0) return;

            var track = new Rectangle(0, 0, Width - 1, Height - 1);
            int rad = Height / 2;
            Theme.Fill(g, track, Color.FromArgb(240, 240, 243), rad);

            float segW = (Width - 4f) / Items.Length;
            int sel = Math.Max(0, Math.Min(Items.Length - 1, SelectedIndex));
            var knob = new Rectangle(
                (int)Math.Round(2f + segW * sel), 2,
                (int)Math.Round(segW) - 1, Height - 4);

            using (var p = Theme.Round(knob, knob.Height / 2))
            using (var b = new SolidBrush(Color.White))
            {
                // 滑块落影：先画一层淡影再画白块，避免平贴
                using (var sh = new SolidBrush(Color.FromArgb(18, 0, 0, 0)))
                {
                    var sr = knob; sr.Offset(0, 1);
                    using (var sp = Theme.Round(sr, sr.Height / 2)) g.FillPath(sh, sp);
                }
                g.FillPath(b, p);
                using (var pen = new Pen(Color.FromArgb(224, 224, 230)))
                {
                    pen.Alignment = PenAlignment.Inset;
                    g.DrawPath(pen, p);
                }
            }

            for (int i = 0; i < Items.Length; i++)
            {
                var rect = new Rectangle((int)Math.Round(2f + segW * i), 0,
                                         (int)Math.Round(segW), Height);
                bool on = i == sel;
                Color c = on ? Theme.Ink : (i == _hover ? Theme.Ink2 : Theme.Ink3);
                TextRenderer.DrawText(g, Items[i], Theme.F(13f, on), rect, c,
                                      TextFormatFlags.HorizontalCenter |
                                      TextFormatFlags.VerticalCenter |
                                      TextFormatFlags.NoPadding |
                                      TextFormatFlags.EndEllipsis);
            }
        }
    }

    /// <summary>自绘复选框：圆角方框 + 勾，勾选时墨底白勾。</summary>
    internal class Check : Control
    {
        /// <summary>把一条线段画成有厚度的平行四边形（勾臂）。</summary>
        static void Arm(Graphics g, Brush brush, PointF p, PointF q, float half)
        {
            float dx = q.X - p.X, dy = q.Y - p.Y;
            float len = (float)Math.Sqrt(dx * dx + dy * dy);
            if (len < 0.01f) return;
            float nx = -dy / len * half, ny = dx / len * half;
            var pts = new PointF[] {
                new PointF(p.X + nx, p.Y + ny),
                new PointF(q.X + nx, q.Y + ny),
                new PointF(q.X - nx, q.Y - ny),
                new PointF(p.X - nx, p.Y - ny)
            };
            g.FillPolygon(brush, pts);
        }

        bool _checked = true, _hover;
        public event EventHandler CheckedChanged;

        public bool Checked
        {
            get { return _checked; }
            set { if (_checked != value) { _checked = value; Invalidate(); } }
        }

        public Check()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
            Font = Theme.F(13f, false);
            Height = Theme.S(22);
        }

        protected override void OnMouseEnter(EventArgs e) { _hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _hover = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                _checked = !_checked;
                Invalidate();
                if (CheckedChanged != null) CheckedChanged(this, EventArgs.Empty);
            }
            base.OnMouseDown(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Parent != null ? Parent.BackColor : Theme.Bg);

            int box = Theme.S(17);
            int top = (Height - box) / 2;
            var r = new Rectangle(1, top, box, box);

            if (_checked) Theme.Fill(g, r, Theme.Ink, Theme.S(5));
            else
            {
                Theme.Fill(g, r, Color.White, Theme.S(5));
                Theme.Stroke(g, r, _hover ? Theme.LineStrong : Color.FromArgb(205, 205, 212), Theme.S(5), 1);
            }

            if (_checked)
            {
                // 勾用「两个独立平行四边形 + 转折处补圆」拼成。
                // 早先把整个 V 形当成一个多边形填充，两段勾臂的法线方向相反，
                // 多边形在转折处自交，Alternate 填充规则会把短臂整段挖空，
                // 结果只剩一根斜线。分开画就没有这个问题。
                float u = box / 18f;
                float th = 1.45f * u;
                var a = new PointF(r.X + 4.0f * u, r.Y + 9.4f * u);
                var b = new PointF(r.X + 7.4f * u, r.Y + 12.8f * u);
                var c = new PointF(r.X + 13.8f * u, r.Y + 5.0f * u);

                using (var brush = new SolidBrush(Color.White))
                {
                    Arm(g, brush, a, b, th);
                    Arm(g, brush, b, c, th);
                    // 转折处补一个与臂等宽的圆，避免接缝出现缺口
                    g.FillEllipse(brush, b.X - th, b.Y - th, th * 2, th * 2);
                }
            }

            var tr = new Rectangle(r.Right + Theme.S(9), 0,
                                   Width - r.Right - Theme.S(9), Height);
            TextRenderer.DrawText(g, Text, Font, tr,
                                  Enabled ? Theme.Ink2 : Theme.Ink3, Theme.TLeft);
        }
    }

    /// <summary>细圆角进度条。</summary>
    internal class ThinBar : Control
    {        int _value;
        public int Value
        {
            get { return _value; }
            set
            {
                int v = Math.Max(0, Math.Min(100, value));
                if (v != _value) { _value = v; Invalidate(); }
            }
        }

        public ThinBar()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Parent != null ? Parent.BackColor : Theme.Bg);
            int h = Theme.S(4);
            int y = (Height - h) / 2;
            var track = new Rectangle(0, y, Width, h);
            Theme.Fill(g, track, Color.FromArgb(236, 236, 240), h / 2);
            if (_value > 0)
            {
                int w = Math.Max(h, (int)Math.Round(Width * (_value / 100.0)));
                Theme.Fill(g, new Rectangle(0, y, Math.Min(w, Width), h), Theme.Ink, h / 2);
            }
        }
    }

    /// <summary>文件卡片列表：自绘卡片 + 悬停删除 + 滚轮滚动。</summary>
    internal class CardList : Control
    {
        public class Row
        {
            public string Name;
            public string Sub;
            public string Path;
            public int State;       // 0 待处理 1 进行中 2 成功 3 失败
            public string Error;
        }

        public readonly List<Row> Rows = new List<Row>();
        public event EventHandler Changed;

        int _scroll;
        int _hover = -1;
        int _pressX = -1;
        bool _scrolling;

        int RowH { get { return Theme.S(66); } }
        int Gap { get { return Theme.S(8); } }
        int Pad { get { return Theme.S(12); } }
        int ContentH
        {
            get { return Rows.Count * (RowH + Gap) + Gap; }
        }

        public CardList()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            Font = Theme.F(13f, false);
        }

        public void Add(string name, string path, string sub)
        {
            var r = new Row();
            r.Name = name; r.Path = path; r.Sub = sub; r.State = 0;
            Rows.Add(r);
            EnsureVisible(Rows.Count - 1);
            Invalidate();
        }

        public void Remove(int i)
        {
            if (i < 0 || i >= Rows.Count) return;
            Rows.RemoveAt(i);
            ClampScroll();
            Invalidate();
            if (Changed != null) Changed(this, EventArgs.Empty);
        }

        public void ClearAll()
        {
            Rows.Clear();
            _scroll = 0;
            Invalidate();
            if (Changed != null) Changed(this, EventArgs.Empty);
        }

        void ClampScroll()
        {
            int max = Math.Max(0, ContentH - Height);
            if (_scroll > max) _scroll = max;
            if (_scroll < 0) _scroll = 0;
        }

        void EnsureVisible(int index)
        {
            ClampScroll();
            int top = Pad + index * (RowH + Gap);
            int bottom = top + RowH;
            if (bottom > _scroll + Height) _scroll = bottom - Height;
            if (top < _scroll) _scroll = top;
            ClampScroll();
        }

        Rectangle RowRect(int i)
        {
            int left = Theme.S(10), right = Theme.S(10) + (Width - Theme.S(20));
            return new Rectangle(left, Pad + i * (RowH + Gap) - _scroll,
                                 Math.Max(0, right - left), RowH);
        }

        int HitTest(Point pt)
        {
            for (int i = 0; i < Rows.Count; i++)
                if (RowRect(i).Contains(pt)) return i;
            return -1;
        }

        Rectangle CloseRect(int i)
        {
            var r = RowRect(i);
            int s = Theme.S(22);
            return new Rectangle(r.Right - Theme.S(14) - s, r.Y + (r.Height - s) / 2, s, s);
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            int i = HitTest(e.Location);
            if (i != _hover) { _hover = i; Invalidate(); }
            Cursor = (i >= 0 && CloseRect(i).Contains(e.Location)) ? Cursors.Hand : Cursors.Default;
            if (_scrolling)
            {
                _scroll -= e.Y - _pressX;
                _pressX = e.Y;
                ClampScroll();
                Invalidate();
            }
            base.OnMouseMove(e);
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            _hover = -1; _scrolling = false; Invalidate(); base.OnMouseLeave(e);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            int i = HitTest(e.Location);
            if (i >= 0 && CloseRect(i).Contains(e.Location))
            {
                Remove(i);
                _hover = -1;
                return;
            }
            if (e.Button == MouseButtons.Left) { _scrolling = true; _pressX = e.Y; }
            base.OnMouseDown(e);
        }

        protected override void OnMouseUp(MouseEventArgs e) { _scrolling = false; base.OnMouseUp(e); }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            _scroll -= e.Delta / 120 * Theme.S(52);
            ClampScroll();
            Invalidate();
            base.OnMouseWheel(e);
        }

        protected override void OnResize(EventArgs e) { ClampScroll(); base.OnResize(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Parent != null ? Parent.BackColor : Theme.Bg);

            if (Rows.Count == 0) return;

            int rad = Theme.S(14);
            for (int i = 0; i < Rows.Count; i++)
            {
                var r = RowRect(i);
                if (r.Bottom < -RowH || r.Y > Height + RowH) continue;

                bool hov = i == _hover;
                Color bg = hov ? Theme.CardHi : Theme.Card;
                Theme.Fill(g, r, bg, rad);
                Theme.Stroke(g, r, hov ? Color.FromArgb(222, 222, 228) : Theme.Line, rad, 1);

                // 状态圆点
                var row = Rows[i];
                Color dot;
                switch (row.State)
                {
                    case 1: dot = Theme.Amber; break;
                    case 2: dot = Theme.Green; break;
                    case 3: dot = Theme.Red; break;
                    default: dot = Theme.Ink3; break;
                }
                int ds = Theme.S(8);
                int dx = r.X + Theme.S(18);
                int dy = r.Y + Theme.S(20);
                using (var b = new SolidBrush(dot))
                    g.FillEllipse(b, dx, dy, ds, ds);

                // 状态环：进行中画一个空心圆
                if (row.State == 1)
                {
                    using (var pen = new Pen(Color.FromArgb(90, dot), Math.Max(1.4f, 1.5f * Theme.Scale)))
                        g.DrawEllipse(pen, dx - 3, dy - 3, ds + 6, ds + 6);
                }

                int tx = dx + ds + Theme.S(12);
                int tw = r.Right - tx - Theme.S(44);
                if (tw < Theme.S(40)) tw = Theme.S(40);

                var nameRect = new Rectangle(tx, r.Y + Theme.S(13), tw, Theme.S(20));
                TextRenderer.DrawText(g, row.Name, Theme.F(13.5f, true), nameRect,
                                      Theme.Ink, Theme.TLeft);

                var subRect = new Rectangle(tx, r.Y + Theme.S(34), tw, Theme.S(18));
                Color subColor = row.State == 3 ? Theme.Red : Theme.Ink2;
                string sub = row.State == 3
                    ? ("失败 · " + FirstLine(row.Error))
                    : (row.State == 2 ? "已生成 · " + row.Sub : row.Sub);
                TextRenderer.DrawText(g, sub, Theme.F(11.5f, false), subRect,
                                      subColor, Theme.TLeft);

                // 悬停删除
                if (hov)
                {
                    var cr = CloseRect(i);
                    bool overClose = false;
                    var mp = PointToClient(Cursor.Position);
                    overClose = CloseRect(i).Contains(mp);
                    if (overClose) Theme.Fill(g, cr, Color.FromArgb(233, 233, 238), cr.Width / 2);
                    using (var pen = new Pen(overClose ? Theme.Ink : Theme.Ink3,
                                             Math.Max(1.5f, 1.6f * Theme.Scale)))
                    {
                        pen.StartCap = LineCap.Round;
                        pen.EndCap = LineCap.Round;
                        int m = Theme.S(7);
                        g.DrawLine(pen, cr.X + m, cr.Y + m, cr.Right - m, cr.Bottom - m);
                        g.DrawLine(pen, cr.Right - m, cr.Y + m, cr.X + m, cr.Bottom - m);
                    }
                }
            }
        }

        static string FirstLine(string s)
        {
            if (string.IsNullOrEmpty(s)) return "未知错误";
            int i = s.IndexOf('\n');
            string t = i > 0 ? s.Substring(0, i) : s;
            t = t.Trim();
            return t.Length > 46 ? t.Substring(0, 46) + "…" : t;
        }
    }

    /// <summary>空列表时的投放区：虚线圆角框 + 图标 + 说明。</summary>
    internal class DropZone : Control
    {
        public bool Active;

        public DropZone()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            Font = Theme.F(13f, false);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Parent != null ? Parent.BackColor : Theme.Bg);

            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            int rad = Theme.S(18);
            Theme.Fill(g, r, Active ? Color.FromArgb(250, 248, 243) : Color.FromArgb(250, 250, 251), rad);

            using (var p = Theme.Round(r, rad))
            using (var pen = new Pen(Active ? Theme.Amber : Color.FromArgb(212, 212, 219),
                                     Math.Max(1.4f, 1.5f * Theme.Scale)))
            {
                pen.DashStyle = DashStyle.Custom;
                pen.DashPattern = new float[] { 5f, 4f };
                pen.Alignment = PenAlignment.Inset;
                g.DrawPath(pen, p);
            }

            // 上传 glyph：一个圆角方框 + 向上箭头
            int bs = Theme.S(46);
            var box = new Rectangle((Width - bs) / 2, r.Y + Theme.S(24), bs, bs);
            Theme.Fill(g, box, Active ? Color.FromArgb(245, 233, 214) : Color.FromArgb(240, 240, 244), Theme.S(13));

            Color glyph = Active ? Color.FromArgb(196, 132, 32) : Theme.Ink2;
            using (var pen = new Pen(glyph, Math.Max(1.9f, 2.0f * Theme.Scale)))
            {
                pen.StartCap = LineCap.Round;
                pen.EndCap = LineCap.Round;
                int cx = box.X + box.Width / 2;
                int cy = box.Y + box.Height / 2;
                int k = Theme.S(9);
                g.DrawLine(pen, cx, cy + k, cx, cy - k);
                g.DrawLine(pen, cx - Theme.S(5), cy - Theme.S(4), cx, cy - k);
                g.DrawLine(pen, cx + Theme.S(5), cy - Theme.S(4), cx, cy - k);
            }

            var t1 = new Rectangle(r.X, box.Bottom + Theme.S(14), r.Width, Theme.S(24));
            TextRenderer.DrawText(g, "把课件拖到这里", Theme.F(15f, true), t1,
                                  Theme.Ink, Theme.TCenter);

            var t2 = new Rectangle(r.X, t1.Bottom + Theme.S(4), r.Width, Theme.S(20));
            TextRenderer.DrawText(g, "支持 .pptx / .ppt / .enbx，也可以点“添加文件”",
                                  Theme.F(12f, false), t2, Theme.Ink2, Theme.TCenter);
        }
    }
}
