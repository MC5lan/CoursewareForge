using System;
using System.Windows.Forms;

namespace CoursewareForge
{
    static class InstallerProgram
    {
        [STAThread]
        static void Main(string[] args)
        {
            // 开发期自检：--ui-shot out.png [portable]
            // 把安装界面离屏渲染成 PNG，用于核对像素，不参与正常安装流程。
            if (args != null && args.Length >= 2 && args[0] == "--ui-shot")
            {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                var f = new InstallerForm();
                if (args.Length > 2 && args[2] == "portable")
                    f.SelectPortable();
                f.Show();
                Application.DoEvents();
                for (int i = 0; i < 20; i++)
                {
                    System.Threading.Thread.Sleep(50);
                    Application.DoEvents();
                }
                using (var bmp = new System.Drawing.Bitmap(f.Width, f.Height))
                {
                    f.DrawToBitmap(bmp, new System.Drawing.Rectangle(0, 0, f.Width, f.Height));
                    bmp.Save(args[1], System.Drawing.Imaging.ImageFormat.Png);
                }
                f.Close();
                return;
            }

            // 静默安装：Setup.exe /S /D=D:\CoursewareForge
            if (args != null && args.Length > 0)
            {
                if (Silent.TryRun(args)) return;
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new InstallerForm());
        }
    }
}
