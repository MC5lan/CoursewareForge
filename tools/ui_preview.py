# -*- coding: utf-8 -*-
"""生成带假数据的界面预览：直接渲染 CardList 与 DropZone，便于目视校对"""
import os
import subprocess
import sys

CS = r'''
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Reflection;
using System.Windows.Forms;

namespace CoursewareForge
{
    internal static class UiPreview
    {
        [STAThread]
        static void Main(string[] args)
        {
            Theme.Init();
            int scale = 2;
            int w = 704, h = 344;
            using (var bmp = new Bitmap(w * scale, h * scale))
            using (var g = Graphics.FromImage(bmp))
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.Clear(Color.White);

                var list = new CardList();
                list.Rows.Add(new CardList.Row {
                    Name = "\u53f0\u98ce\u767d\u6d77\u8c5a\u6539.enbx",
                    Sub = "\u5e0c\u6c83\u767d\u677f \u00b7 107.2 MB", State = 2 });
                list.Rows.Add(new CardList.Row {
                    Name = "\u7b2c\u4e8c\u7ae0 \u81ea\u7136\u707e\u5bb3.pptx",
                    Sub = "PowerPoint \u00b7 8.4 MB", State = 1 });
                list.Rows.Add(new CardList.Row {
                    Name = "\u671f\u4e2d\u590d\u4e60\u8bfe\u4ef6.pptx",
                    Sub = "PowerPoint \u00b7 12.1 MB", State = 0 });
                list.Rows.Add(new CardList.Row {
                    Name = "\u635f\u574f\u7684\u8bfe\u4ef6.enbx",
                    Sub = "", State = 3,
                    Error = "IR \u89e3\u6790\u5931\u8d25\uff1a\u6587\u4ef6\u5df2\u635f\u574f" });
                list.Width = w; list.Height = h;
                list.BackColor = Color.White;
                Draw(g, list, 0, 0, scale);

                bmp.Save(args[0], System.Drawing.Imaging.ImageFormat.Png);
            }
            Console.WriteLine("ok");
        }

        static void Draw(Graphics g, Control c, int x, int y, int scale)
        {
            using (var tmp = new Bitmap(c.Width, c.Height))
            using (var tg = Graphics.FromImage(tmp))
            {
                tg.Clear(Color.White);
                var pe = new PaintEventArgs(tg, new Rectangle(0, 0, c.Width, c.Height));
                c.GetType().GetMethod("OnPaint",
                    BindingFlags.Instance | BindingFlags.NonPublic)
                    .Invoke(c, new object[] { pe });
                g.DrawImage(tmp, x * scale, y * scale, c.Width * scale, c.Height * scale);
            }
        }
    }
}
'''

open("build/tools/UiPreview.cs", "w", encoding="utf-8").write(CS)

csc = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                   r"Microsoft.NET\Framework\v3.5\csc.exe")
cmd = [csc, "/nologo", "/target:exe", "/codepage:65001",
       "/out:" + os.path.abspath("build/tools/uiprev.exe"),
       os.path.abspath("build/tools/UiPreview.cs"),
       os.path.abspath("src/CoursewareForge/Theme.cs"),
       os.path.abspath("src/CoursewareForge/Controls.cs"),
       "/r:System.dll", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll"]
r = subprocess.run(cmd, capture_output=True, text=True)
print(r.stdout[-2000:])
print(r.stderr[-800:])
if r.returncode != 0:
    sys.exit(r.returncode)

out = sys.argv[1] if len(sys.argv) > 1 else "build/tools/ui_preview.png"
subprocess.run([os.path.abspath("build/tools/uiprev.exe"), out])
print("->", out)
