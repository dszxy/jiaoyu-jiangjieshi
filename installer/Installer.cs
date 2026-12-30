// 教育讲解师 Windows x64 安装器（单个 EXE，.NET Framework 4.x，内嵌 payload.zip）
// 设计目标：像普通 Windows 软件一样双击安装；支持静默模式用于构建测试。
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace JiaoyuInstaller
{
    public class Options
    {
        public string InstallDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi");
        public string ProfileDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), @".dsh\profiles\desktop");
        public bool Register = true;
        public bool InstallDeps = true;
        public bool Silent = false;
    }

    public static class InstallerCore
    {
        public static string ExtractPayload(string installDir, StringBuilder log)
        {
            Directory.CreateDirectory(installDir);
            var asm = Assembly.GetExecutingAssembly();
            using (Stream stream = asm.GetManifestResourceStream("payload.zip"))
            {
                if (stream == null) throw new Exception("安装包缺少内嵌 payload.zip 资源");
                using (var archive = new ZipArchive(stream, ZipArchiveMode.Read))
                {
                    int count = 0;
                    foreach (var entry in archive.Entries)
                    {
                        string rel = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                        if (string.IsNullOrEmpty(rel)) continue;
                        string dest = Path.Combine(installDir, rel);
                        if (entry.FullName.EndsWith("/"))
                        {
                            Directory.CreateDirectory(dest);
                            continue;
                        }
                        Directory.CreateDirectory(Path.GetDirectoryName(dest));
                        entry.ExtractToFile(dest, true);
                        count++;
                    }
                    log.AppendLine("提取文件数: " + count);
                    return "已解压 " + count + " 个文件到安装目录";
                }
            }
        }

        public static string RegisterProfile(string installDir, string profileDir, StringBuilder log)
        {
            if (!Directory.Exists(profileDir))
            {
                log.AppendLine("未找到 DSH profile 目录: " + profileDir + "；跳过自动注册");
                return "未检测到 DSH Desktop profile，跳过自动注册";
            }
            string stamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");
            string pkgPath = Path.Combine(profileDir, "package.json");
            if (File.Exists(pkgPath))
            {
                File.Copy(pkgPath, pkgPath + ".bak-" + stamp, true);
                var ser = new JavaScriptSerializer();
                ser.MaxJsonLength = int.MaxValue;
                var root = ser.Deserialize<Dictionary<string, object>>(File.ReadAllText(pkgPath, Encoding.UTF8));
                if (root == null) throw new Exception("package.json 不是有效对象");
                Dictionary<string, object> deps;
                if (root.ContainsKey("dependencies") && root["dependencies"] is Dictionary<string, object>)
                    deps = (Dictionary<string, object>)root["dependencies"];
                else { deps = new Dictionary<string, object>(); root["dependencies"] = deps; }
                deps["dsh-jiangjieshi"] = "link:" + installDir.Replace("\\", "/");

                Dictionary<string, object> dsh;
                if (root.ContainsKey("dsh") && root["dsh"] is Dictionary<string, object>)
                    dsh = (Dictionary<string, object>)root["dsh"];
                else { dsh = new Dictionary<string, object>(); root["dsh"] = dsh; }
                Dictionary<string, object> profile;
                if (dsh.ContainsKey("profile") && dsh["profile"] is Dictionary<string, object>)
                    profile = (Dictionary<string, object>)dsh["profile"];
                else { profile = new Dictionary<string, object>(); dsh["profile"] = profile; }
                var bundles = new List<object>();
                IEnumerable existing = profile.ContainsKey("bundles") ? profile["bundles"] as IEnumerable : null;
                if (existing != null && !(existing is string))
                {
                    foreach (object b in existing) bundles.Add(b);
                }
                if (!bundles.Contains("dsh-jiangjieshi")) bundles.Add("dsh-jiangjieshi");
                profile["bundles"] = bundles.ToArray();
                File.WriteAllText(pkgPath, ser.Serialize(root), new UTF8Encoding(false));
                log.AppendLine("已更新 profile package.json（已备份 .bak-" + stamp + "）");
            }
            else
            {
                log.AppendLine("未找到 profile package.json: " + pkgPath + "；仅创建插件配置块");
            }

            string patchPath = Path.Combine(profileDir, "cordis.patch.yml");
            string patch = File.Exists(patchPath) ? File.ReadAllText(patchPath, Encoding.UTF8) : "";
            if (!patch.Contains("dsh-jiangjieshi"))
            {
                if (File.Exists(patchPath)) File.Copy(patchPath, patchPath + ".bak-" + stamp, true);
                string block = "\n# 教育讲解师 / Live instructor（安装器写入默认配置）\n" +
                    "- id: jiangjieshi\n  name: dsh-jiangjieshi\n  config:\n    autoStart: true\n    python: \"\"\n    voice: true\n    defaultHoldMs: 4800\n    questionTimeoutMs: 120000\n    checkpointDefault: true\n    defaultCodeEditor: vscode\n    language: auto\n  disabled: false\n";
                patch = patch + block;
                File.WriteAllText(patchPath, patch, new UTF8Encoding(false));
                log.AppendLine("已追加 cordis.patch.yml 的 jiangjieshi 配置块");
            }
            else
            {
                log.AppendLine("cordis.patch.yml 已有 dsh-jiangjieshi 配置，保留不动");
            }

            string nm = Path.Combine(profileDir, "node_modules");
            Directory.CreateDirectory(nm);
            string link = Path.Combine(nm, "dsh-jiangjieshi");
            if (Directory.Exists(link))
            {
                ProcessResult rm = RunProcess("cmd.exe", "/c rmdir \"" + link + "\"", 30);
                log.AppendLine("清理旧链接: " + rm.ExitCode);
            }
            ProcessResult mk = RunProcess("cmd.exe", "/c mklink /J \"" + link + "\" \"" + installDir + "\"", 30);
            if (mk.ExitCode != 0)
            {
                log.AppendLine("创建 node_modules 链接失败: " + mk.Output);
                return "已更新 profile 配置，但创建 node_modules 链接失败，请重启 DSH 或重新安装";
            }
            log.AppendLine("已创建 node_modules\\dsh-jiangjieshi 链接");
            return "已注册到 DSH Desktop profile（原配置已备份）";
        }

        public class ProcessResult { public int ExitCode; public string Output = ""; }

        public static ProcessResult RunProcess(string file, string args, int timeoutSeconds)
        {
            var result = new ProcessResult();
            try
            {
                var psi = new ProcessStartInfo(file, args);
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                psi.StandardOutputEncoding = Encoding.UTF8;
                psi.StandardErrorEncoding = Encoding.UTF8;
                using (var p = new Process())
                {
                    p.StartInfo = psi;
                    var sb = new StringBuilder();
                    p.OutputDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) sb.AppendLine(e.Data); };
                    p.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) sb.AppendLine(e.Data); };
                    p.Start();
                    p.BeginOutputReadLine();
                    p.BeginErrorReadLine();
                    if (!p.WaitForExit(timeoutSeconds * 1000))
                    {
                        try { p.Kill(); } catch { }
                        result.ExitCode = -1;
                        result.Output = sb.ToString() + "\n[超时]";
                        return result;
                    }
                    p.WaitForExit();
                    result.ExitCode = p.ExitCode;
                    result.Output = sb.ToString();
                    return result;
                }
            }
            catch (Exception ex)
            {
                result.ExitCode = -2;
                result.Output = ex.Message;
                return result;
            }
        }

        public static string Caption(string output)
        {
            if (string.IsNullOrEmpty(output)) return "";
            string s = output.Trim();
            return s.Length > 4000 ? s.Substring(s.Length - 4000) : s;
        }

        public static string SetupPython(string installDir, StringBuilder log)
        {
            string pyPrefix = null;
            ProcessResult probe = RunProcess("py.exe", "-3 -c \"import sys; print(sys.executable)\"", 20);
            if (probe.ExitCode == 0 && probe.Output.Trim().Length > 0) pyPrefix = "py -3";
            if (pyPrefix == null)
            {
                probe = RunProcess("python.exe", "-c \"import sys; print(sys.executable)\"", 20);
                if (probe.ExitCode == 0 && probe.Output.Trim().Length > 0) pyPrefix = "python";
            }
            if (pyPrefix == null)
            {
                log.AppendLine("未找到可用的 Python 3.10+（py/python 探测失败）；跳过 .venv 创建");
                return "未找到 Python，跳过创建 .venv；请安装 Python 3.10+ 后按 README 手动运行 pip";
            }
            string venvDir = Path.Combine(installDir, ".venv");
            string venvPy = Path.Combine(venvDir, @"Scripts\python.exe");
            if (!File.Exists(venvPy))
            {
                log.AppendLine("创建虚拟环境: " + pyPrefix + " -m venv .venv");
                ProcessResult v = RunProcess(pyPrefix.Split(' ')[0] + ".exe", (pyPrefix.Contains(" ") ? "-3 " : "") + "-m venv \"" + venvDir + "\"", 180);
                log.AppendLine(v.Output);
                if (v.ExitCode != 0 || !File.Exists(venvPy))
                {
                    log.AppendLine("创建 venv 失败，退出码 " + v.ExitCode);
                    return "创建 .venv 失败，请按 README 手动安装依赖";
                }
            }
            string req = Path.Combine(installDir, @"bridge\requirements.txt");
            log.AppendLine("安装 Python 依赖: pip install -r bridge\\requirements.txt");
            ProcessResult pip = RunProcess(venvPy, "-m pip install --disable-pip-version-check -r \"" + req + "\"", 900);
            log.AppendLine(Caption(pip.Output));
            if (pip.ExitCode != 0)
            {
                log.AppendLine("pip 安装失败，退出码 " + pip.ExitCode);
                return "Python 依赖安装失败，请查看 install.log 或按 README 手动安装";
            }
            return ".venv 与 Python 依赖安装成功";
        }
    }

    public class InstallerForm : Form
    {
        private readonly Options opt;
        private TextBox txtDir;
        private CheckBox chkRegister;
        private CheckBox chkDeps;
        private Button btnInstall;
        private TextBox txtLog;
        private Label lblStatus;

        public InstallerForm(Options options)
        {
            opt = options;
            Text = "教育讲解师 · 安装程序";
            Width = 760;
            Height = 620;
            StartPosition = FormStartPosition.CenterScreen;
            Font = new Font("Microsoft YaHei UI", 10F);
            BackColor = Color.FromArgb(247, 250, 252);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            var title = new Label();
            title.Text = "教育讲解师 · Live instructor";
            title.Font = new Font("Microsoft YaHei UI", 20F, FontStyle.Bold);
            title.ForeColor = Color.FromArgb(16, 54, 78);
            title.AutoSize = true;
            title.Location = new Point(28, 22);
            Controls.Add(title);

            var sub = new Label();
            sub.Text = "DSH教育插件 · 让 AI 像老师一样边操作电脑边讲解\n适用于 Windows x64 · DeepSeek Harness Desktop ^0.3.0-rc.4 · Python 3.10+";
            sub.Font = new Font("Microsoft YaHei UI", 10F);
            sub.ForeColor = Color.FromArgb(54, 85, 107);
            sub.AutoSize = true;
            sub.Location = new Point(32, 72);
            Controls.Add(sub);

            var lblDir = new Label();
            lblDir.Text = "安装目录（插件文件将解压到这里）：";
            lblDir.AutoSize = true;
            lblDir.Location = new Point(32, 132);
            Controls.Add(lblDir);

            txtDir = new TextBox();
            txtDir.Text = opt.InstallDir;
            txtDir.Location = new Point(32, 160);
            txtDir.Width = 680;
            Controls.Add(txtDir);

            chkRegister = new CheckBox();
            chkRegister.Text = "注册到当前用户的 DSH Desktop 配置（如果已安装 DSH；修改前自动备份）";
            chkRegister.Checked = opt.Register;
            chkRegister.AutoSize = true;
            chkRegister.Location = new Point(32, 200);
            Controls.Add(chkRegister);

            chkDeps = new CheckBox();
            chkDeps.Text = "创建 .venv 并安装 Python 依赖（需要本机有 Python 3.10+ 和网络，耗时数分钟）";
            chkDeps.Checked = opt.InstallDeps;
            chkDeps.AutoSize = true;
            chkDeps.Location = new Point(32, 232);
            Controls.Add(chkDeps);

            btnInstall = new Button();
            btnInstall.Text = "安装";
            btnInstall.Font = new Font("Microsoft YaHei UI", 11F, FontStyle.Bold);
            btnInstall.BackColor = Color.FromArgb(46, 160, 150);
            btnInstall.ForeColor = Color.White;
            btnInstall.FlatStyle = FlatStyle.Flat;
            btnInstall.Width = 150;
            btnInstall.Height = 44;
            btnInstall.Location = new Point(32, 276);
            btnInstall.Click += OnInstallClick;
            Controls.Add(btnInstall);

            var linkDocs = new LinkLabel();
            linkDocs.Text = "查看使用手册（GitHub）";
            linkDocs.AutoSize = true;
            linkDocs.Location = new Point(202, 290);
            linkDocs.LinkClicked += delegate(object s, LinkLabelLinkClickedEventArgs e) { Process.Start("https://github.com/dszxy/jiaoyu-jiangjieshi/blob/main/docs/USAGE.md"); };
            Controls.Add(linkDocs);

            lblStatus = new Label();
            lblStatus.Text = "点击“安装”开始：解压插件 → 注册 DSH 配置 → 准备 Python 依赖。";
            lblStatus.AutoSize = true;
            lblStatus.ForeColor = Color.FromArgb(54, 85, 107);
            lblStatus.Location = new Point(32, 336);
            Controls.Add(lblStatus);

            txtLog = new TextBox();
            txtLog.Multiline = true;
            txtLog.ReadOnly = true;
            txtLog.ScrollBars = ScrollBars.Vertical;
            txtLog.Location = new Point(32, 366);
            txtLog.Width = 680;
            txtLog.Height = 190;
            txtLog.Font = new Font("Consolas", 8.5F);
            txtLog.BackColor = Color.FromArgb(15, 25, 36);
            txtLog.ForeColor = Color.FromArgb(204, 230, 226);
            Controls.Add(txtLog);

            chkRegister.CheckedChanged += delegate { opt.Register = chkRegister.Checked; };
            chkDeps.CheckedChanged += delegate { opt.InstallDeps = chkDeps.Checked; };
        }

        private void OnInstallClick(object sender, EventArgs e)
        {
            btnInstall.Enabled = false;
            string target = txtDir.Text.Trim();
            if (target.Length == 0) { MessageBox.Show("请填写安装目录"); btnInstall.Enabled = true; return; }
            bool reg = chkRegister.Checked;
            bool deps = chkDeps.Checked;
            lblStatus.Text = "正在安装，请稍候...";
            Application.DoEvents();
            try
            {
                var log = new StringBuilder();
                log.AppendLine("=== 教育讲解师 安装日志 " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " ===");
                log.AppendLine("安装目录: " + target);
                string extractMsg = InstallerCore.ExtractPayload(target, log);
                txtLog.Text = log.ToString(); Application.DoEvents();
                string regMsg = "";
                if (reg)
                {
                    lblStatus.Text = "正在注册到 DSH Desktop 配置..."; Application.DoEvents();
                    regMsg = InstallerCore.RegisterProfile(target, opt.ProfileDir, log);
                    txtLog.Text = log.ToString(); Application.DoEvents();
                }
                else regMsg = "未请求自动注册";
                string depMsg = "";
                if (deps)
                {
                    lblStatus.Text = "正在创建 .venv 并安装 Python 依赖（首次可能需要几分钟）..."; Application.DoEvents();
                    depMsg = InstallerCore.SetupPython(target, log);
                    txtLog.Text = log.ToString(); Application.DoEvents();
                }
                else depMsg = "未请求安装 Python 依赖";
                log.AppendLine("完成: " + extractMsg + "；" + regMsg + "；" + depMsg);
                try { File.WriteAllText(Path.Combine(target, "install.log"), log.ToString(), new UTF8Encoding(false)); } catch { }
                txtLog.Text = log.ToString();
                lblStatus.Text = "安装完成";
                MessageBox.Show("安装完成！\n\n" + extractMsg + "\n" + regMsg + "\n" + depMsg + "\n\n接下来：\n1. 启动或重启 DeepSeek Harness\n2. 打开 插件 → 教育讲解师 确认启用\n3. 在 设置 → 模型/账户 中接入模型（详见使用手册）\n\n安装目录：" + target, "教育讲解师 · 安装完成", MessageBoxButtons.OK, MessageBoxIcon.Information);
            }
            catch (Exception ex)
            {
                txtLog.AppendText("\n[错误] " + ex.ToString());
                lblStatus.Text = "安装失败";
                MessageBox.Show("安装失败：" + ex.Message, "教育讲解师", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
            finally { btnInstall.Enabled = true; }
        }
    }

    static class Program
    {
        [STAThread]
        static int Main(string[] args)
        {
            var opt = new Options();
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i];
                if (a == "--silent") opt.Silent = true;
                else if (a == "--skip-venv" || a == "--no-deps") opt.InstallDeps = false;
                else if (a == "--no-register") opt.Register = false;
                else if (a == "--install-dir" && i + 1 < args.Length) opt.InstallDir = args[++i];
                else if (a == "--profile-dir" && i + 1 < args.Length) opt.ProfileDir = args[++i];
                else if (a == "--help" || a == "-h") { Console.WriteLine("Jiaoyu-Jiangjieshi installer: [--silent] [--install-dir DIR] [--profile-dir DIR] [--skip-venv] [--no-register]"); return 0; }
            }
            if (opt.Silent)
            {
                var sw = new StringBuilder();
                try
                {
                    sw.AppendLine(InstallerCore.ExtractPayload(opt.InstallDir, sw));
                    if (opt.Register) sw.AppendLine(InstallerCore.RegisterProfile(opt.InstallDir, opt.ProfileDir, sw));
                    if (opt.InstallDeps) sw.AppendLine(InstallerCore.SetupPython(opt.InstallDir, sw));
                    try { File.AppendAllText(Path.Combine(opt.InstallDir, "install.log"), sw.ToString(), new UTF8Encoding(false)); } catch { }
                    return 0;
                }
                catch (Exception ex)
                {
                    Console.Error.WriteLine(ex.ToString());
                    return 1;
                }
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new InstallerForm(opt));
            return 0;
        }
    }
}
