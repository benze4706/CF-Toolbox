using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
[assembly:System.Reflection.AssemblyVersion("1.0.0.0")]
class Launcher {
 [STAThread] static int Main(string[] args) {
  bool test=Array.IndexOf(args,"--self-test")>=0;
  try {
   string dir=AppDomain.CurrentDomain.BaseDirectory;
   var p=new ProcessStartInfo(Path.Combine(dir,@"runtime\python.exe"),"-E -s -B cf_check.py"+(test?" --self-test":""));
   p.WorkingDirectory=dir; p.UseShellExecute=false; p.CreateNoWindow=true;
   foreach(string k in new[]{"TCL_LIBRARY","TK_LIBRARY","PYTHONHOME","PYTHONPATH"})p.EnvironmentVariables.Remove(k);
   using(var child=Process.Start(p)){
    child.WaitForExit();
    if(child.ExitCode!=0 && !test) MessageBox.Show("启动异常，请运行 start.bat 查看错误。","CF Toolbox");
    return child.ExitCode;
   }
  }catch(Exception e){if(!test)MessageBox.Show(e.Message,"CF Toolbox");return 1;}
 }
}
