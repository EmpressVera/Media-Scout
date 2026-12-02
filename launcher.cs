using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class Launcher
{
    [STAThread]
    private static void Main()
    {
        try
        {
            var executable = System.Reflection.Assembly.GetExecutingAssembly().Location;
            var application = Path.GetDirectoryName(Path.GetDirectoryName(executable));
            var powershell = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe");
            var script = Path.Combine(application, "launch.ps1");
            Process.Start(new ProcessStartInfo(powershell,
                "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"" + script + "\"")
            {
                WorkingDirectory = application,
                UseShellExecute = false,
                CreateNoWindow = true,
            });
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Media Scout", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
