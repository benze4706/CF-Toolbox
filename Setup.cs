using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;
[assembly:AssemblyVersion("1.0.0.0")]
class Setup {
 [STAThread] static int Main(string[] args){
  bool test=Array.IndexOf(args,"--extract-test")>=0;
  const string name="CF-Toolbox-v1.0";
  string dir=Path.Combine(test?Environment.CurrentDirectory:Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs"),name);
  try {
   if(!test && MessageBox.Show("安装到 "+dir+" 并创建桌面快捷方式？\n仅当前用户可用。","CF Toolbox v1.0",MessageBoxButtons.OKCancel)!=DialogResult.OK)return 2;
   if(Directory.Exists(dir)) throw new IOException("安装目录已存在，请先备份并移走旧目录。\n"+dir);
   using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
   using(var zip=new ZipArchive(stream,ZipArchiveMode.Read)){
    foreach(var e in zip.Entries){
     if(!e.FullName.StartsWith(name+"/",StringComparison.Ordinal))throw new InvalidDataException();
     var path=Path.GetFullPath(Path.Combine(dir,e.FullName.Substring(name.Length+1)));
     if(!path.StartsWith(dir+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException();
     Directory.CreateDirectory(Path.GetDirectoryName(path));
     e.ExtractToFile(path,false);
    }
   }
   if(!test){
    string file=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"CF Toolbox v1.0.lnk");
    if(!File.Exists(file)){
     dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
     dynamic shortcut=shell.CreateShortcut(file);
     shortcut.TargetPath=Path.Combine(dir,"CF-Toolbox.exe");shortcut.WorkingDirectory=dir;shortcut.Save();
    }
    MessageBox.Show("安装完成。可从桌面启动，或打开\n"+dir+@"\CF-Toolbox.exe","CF Toolbox");
   }
   return 0;
  }catch(Exception e){if(!test)MessageBox.Show(e.Message,"安装未完成");return 1;}
 }
}
