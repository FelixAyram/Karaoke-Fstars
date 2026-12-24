// "Karaoke Fstars.exe": abre la app sin consola, avisa que está cargando y evita abrirla dos veces.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Karaoke Fstars")]
[assembly: AssemblyProduct("Karaoke Fstars")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Lanzador
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string clase, string titulo);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int n);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    const string Titulo = "Karaoke Fstars";

    [STAThread]
    static int Main(string[] args)
    {
        SetProcessDPIAware();
        bool primero;
        using (new Mutex(true, "Local\\KaraokeFstars", out primero))
        {
            if (!primero)
            {
                IntPtr h = FindWindow(null, Titulo);
                if (h != IntPtr.Zero) { if (IsIconic(h)) ShowWindow(h, 9); SetForegroundWindow(h); }
                return 0;
            }
            Mutex inst;                                  // se está instalando una versión nueva: no estorbar
            if (Array.IndexOf(args, "--actualizado") < 0 && Mutex.TryOpenExisting("KaraokeFstarsInstala", out inst)) { inst.Dispose(); return 0; }
            string aca = AppDomain.CurrentDomain.BaseDirectory;
            string py = Path.Combine(aca, "python\\pythonw.exe");
            if (!File.Exists(py))
                py = File.Exists(Path.Combine(aca, ".venv\\listo")) ? Path.Combine(aca, ".venv\\Scripts\\pythonw.exe") : null;
            if (py == null || !File.Exists(Path.Combine(aca, "karaoke.py")))
            {
                string act = Path.Combine(aca, "datos\\actualizacion");      // una actualización quedó a medias: se completa
                string[] ins = Directory.Exists(act) ? Directory.GetFiles(act, "*.exe") : new string[0];
                if (ins.Length > 0)
                {
                    bool port = !File.Exists(Path.Combine(aca, "unins000.exe"));
                    Process.Start(new ProcessStartInfo(ins[ins.Length - 1], "/SILENT /SUPPRESSMSGBOXES /NORESTART /NOCANCEL /MERGETASKS=!escritorio /ABRIR=1 " + (port ? "/PORTABLE=1 " : "") + "\"/DIR=" + aca.TrimEnd('\\') + "\"") { UseShellExecute = false });
                    return 0;
                }
                string bat = Path.Combine(aca, "Karaoke.bat");
                if (File.Exists(bat)) { Process.Start(new ProcessStartInfo(bat) { WorkingDirectory = aca }); return 0; }
                MessageBox.Show("Faltan archivos. Si lo abriste desde el ZIP, primero descomprimilo: clic derecho, \"Extraer todo\".", Titulo);
                return 1;
            }
            var p = Process.Start(new ProcessStartInfo(py, "karaoke.py " + string.Join(" ", args)) { WorkingDirectory = aca, UseShellExecute = false });
            Application.EnableVisualStyles();
            Application.Run(new Espera(p));
            p.WaitForExit();
            return p.ExitCode;
        }
    }

    class Espera : Form
    {
        public Espera(Process p)
        {
            Text = "Abriendo el karaoke";
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(11, 16, 20);
            float k; using (var g = CreateGraphics()) k = g.DpiX / 96f;
            ClientSize = new Size((int)(340 * k), (int)(230 * k));
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            var img = new Icon(Icon, 256, 256);
            Controls.Add(new PictureBox { Image = img.ToBitmap(), SizeMode = PictureBoxSizeMode.Zoom, Bounds = new Rectangle((int)(122 * k), (int)(28 * k), (int)(96 * k), (int)(96 * k)) });
            Controls.Add(new Label { Text = "Karaoke Fstars", ForeColor = Color.White, Font = new Font("Segoe UI", 15, FontStyle.Bold), TextAlign = ContentAlignment.MiddleCenter, Bounds = new Rectangle(0, (int)(134 * k), ClientSize.Width, (int)(34 * k)) });
            Controls.Add(new Label { Text = "Abriendo…", ForeColor = Color.FromArgb(150, 165, 175), Font = new Font("Segoe UI", 10), TextAlign = ContentAlignment.MiddleCenter, Bounds = new Rectangle(0, (int)(170 * k), ClientSize.Width, (int)(26 * k)) });
            var t = new System.Windows.Forms.Timer { Interval = 150 };
            t.Tick += delegate
            {
                IntPtr h = FindWindow(null, Titulo);
                if (h != IntPtr.Zero) { t.Stop(); SetForegroundWindow(h); Close(); }
                else if (p.HasExited) { t.Stop(); Close(); }
            };
            t.Start();
        }
    }
}
