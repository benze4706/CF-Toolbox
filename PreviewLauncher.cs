using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
[assembly:System.Reflection.AssemblyVersion("1.1.0.3")]
[assembly:System.Reflection.AssemblyProduct("CF Toolbox")]
[assembly:System.Reflection.AssemblyTitle("CF Toolbox 1.1 Preview")]
class Launcher {
 [STAThread] static int Main(string[] args) {
  bool test=Array.IndexOf(args,"--self-test")>=0;
  try {
   string dir=AppDomain.CurrentDomain.BaseDirectory;
   var p=new ProcessStartInfo(Path.Combine(dir,@"runtime\python.exe"),"-E -s -B desktop.py"+(test?" --self-test":""));
   p.WorkingDirectory=dir; p.UseShellExecute=false; p.CreateNoWindow=true;
   var env=p.EnvironmentVariables;
   env["QT_PLUGIN_PATH"]=Path.Combine(dir,@"PySide6\plugins");
   env["QT_QPA_PLATFORM_PLUGIN_PATH"]=Path.Combine(dir,@"PySide6\plugins\platforms");
   env["QT_QPA_PLATFORM"]="windows";
   env["PATH"]=Path.Combine(dir,"PySide6")+";"+Path.Combine(dir,"shiboken6")+";"+env["PATH"];
   foreach(string k in new[]{"TCL_LIBRARY","TK_LIBRARY","PYTHONHOME","PYTHONPATH"})env.Remove(k);
   using(var session=new System.Threading.Mutex(false,"CF.Toolbox.Preview.Session"))
   using(var child=Process.Start(p)){
    child.WaitForExit();
    if(child.ExitCode!=0 && !test)MessageBox.Show("启动失败，请在安装目录运行 Start-CF.bat 查看详细信息。","CF Toolbox");
    return child.ExitCode;
   }
  } catch(Exception e){if(!test)MessageBox.Show(e.Message,"CF Toolbox");return 1;}
 }
}
