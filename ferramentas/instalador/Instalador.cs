// Instalador do PipeRFriM para Windows (um .exe pequeno: PipeRFriM-Instalador.exe, nos releases do GitHub).
// Baixa o PipeRFriM do último release do GitHub (confere o SHA-256 publicado junto) — o programa já traz o MOTOR DE
// FLEXIBILIDADE próprio (tubulação: B31.3, apoios não lineares, casos SUS/OPE/EXP) — e, se o usuário marcar, o motor de
// verificação OpenSees 3.8.0 (site oficial da UC Berkeley, SHA-256 fixo abaixo). Instala na pasta escolhida (padrão: a do
// usuário, sem administrador) e cria os atalhos. Na pasta escolhida só mexe nos itens do programa (Cfg.Itens).
// O OpenSees NÃO é redistribuído aqui: vem do site de origem; a licença dele é mostrada antes.
// Opções: /atualizar (chamado pelo programa: espera ele fechar, troca os arquivos e abre de novo),
//         /silencioso (sem janela), /pasta:<pasta>, /semopensees, /desinstalar (com /comopensees remove o OpenSees).
// Compilado com TESTE (gerar_instalador.py --teste=<url>,<pasta>): baixa de <url> e não toca no registro nem nos
// atalhos de verdade.
// Compilar: python -P ferramentas/gerar_instalador.py  (C# 5, csc do .NET Framework que já vem no Windows).
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Instalador do PipeRFriM")]
[assembly: AssemblyProduct("PipeRFriM")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Cfg
{
    public const string Repo = "https://github.com/matheusmerlim1/PipeRFriM";
#if TESTE
    public const string UrlApp = Teste.Url;
    public const string Chave = @"Software\PipeRFriM-teste-instalador";
    static string Pasta(Environment.SpecialFolder p) { string d = Path.Combine(Teste.Pasta, p.ToString()); Directory.CreateDirectory(d); return d; }
#else
    public const string UrlApp = Repo + "/releases/latest/download/PipeRFriM-windows.zip";
    public const string Chave = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\PipeRFriM";
    static string Pasta(Environment.SpecialFolder p) { return Environment.GetFolderPath(p); }
#endif
    public const string UrlOps = "https://opensees.berkeley.edu/OpenSees/code/OpenSees3.8.0-x64.exe.zip";
    public const string ShaOps = "5e37a5a95c645e31c7700ce6ec5b08c178baedc83241f7cbe10ef10cf6a4fb41";
    // a variável LOCALAPPDATA é a mesma que o PipeRFriM usa para achar o OpenSees (piperan/motor_opensees.py)
    public static string Local = Environment.GetEnvironmentVariable("LOCALAPPDATA")
        ?? Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    public static string Programas = Path.Combine(Local, "Programs");
    public static string Padrao = Path.Combine(Programas, "PipeRFriM");
    public static string Dados = Path.Combine(Local, "PipeRFriM");
    public static string Anotacao = Path.Combine(Dados, "pasta.txt");      // onde está instalado (lido por nucleo/atualizacao.py)
    public static string Destino = Instalado() ?? Padrao;
    public static string Exe { get { return Path.Combine(Destino, "PipeRFriM.exe"); } }
    // o que é do programa dentro da pasta dele (ferramentas/gerar_exe.py); nada mais é apagado
    public static readonly string[] Itens = { "PipeRFriM.exe", "_internal", "versao.json", "PipeRFriM-Instalador.exe" };
    public static string PastaOps = Path.Combine(Programas, "OpenSees3.8.0");
    public static string ExeOps = Path.Combine(PastaOps, "bin", "OpenSees.exe");

    // escolha feita na página: vem no nome do arquivo baixado (null = nome sem "+", sem escolha)
    public static string[] Escolha()
    {
        string n = Path.GetFileNameWithoutExtension(Assembly.GetExecutingAssembly().Location).ToLowerInvariant();
        int i = n.IndexOf('+');
        if (i < 0) return null;
        return n.Substring(i).Split('+', ' ', '(', ')').Where(x => x.Length > 0).ToArray();
    }
    public static string Copia = Path.Combine(Dados, "PipeRFriM-Instalador.exe");
    public static string AtalhoMenu = Path.Combine(Pasta(Environment.SpecialFolder.Programs), "PipeRFriM.lnk");
    public static string AtalhoTirar = Path.Combine(Pasta(Environment.SpecialFolder.Programs), "Desinstalar PipeRFriM.lnk");
    public static string AtalhoMesa = Path.Combine(Pasta(Environment.SpecialFolder.DesktopDirectory), "PipeRFriM.lnk");

    public static bool EhPipeRFriM(string pasta)
    {
        return File.Exists(Path.Combine(pasta, "PipeRFriM.exe")) && File.Exists(Path.Combine(pasta, "versao.json"));
    }

    // pasta da instalação atual (null = não instalado); a 0.4.0 não anotava: estava sempre na pasta padrão
    public static string Instalado()
    {
        try
        {
            string p = File.ReadAllText(Anotacao).Trim();
            if (p.Length > 0 && Path.IsPathRooted(p) && EhPipeRFriM(p)) return p;
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        catch (ArgumentException) { }
        return EhPipeRFriM(Padrao) ? Padrao : null;
    }

    // a pasta final sempre termina em PipeRFriM: escolher "D:\\Programas" instala em "D:\\Programas\\PipeRFriM"
    public static string Normalizar(string p)
    {
        p = Environment.ExpandEnvironmentVariables((p ?? "").Trim().Trim('"'));
        if (p.Length < 3 || !(p[1] == ':' && p[2] == '\\' || p.StartsWith(@"\\")))
            throw new ArgumentException("escreva a pasta completa, por exemplo D:\\Programas.");
        try { p = Path.GetFullPath(p); }
        catch (Exception e) { throw new ArgumentException("essa pasta não é válida: " + e.Message); }
        if (p.Length > 3) p = p.TrimEnd('\\');
        return string.Equals(Path.GetFileName(p), "PipeRFriM", StringComparison.OrdinalIgnoreCase) ? p : Path.Combine(p, "PipeRFriM");
    }
}

class Instalacao
{
    readonly Action<string, int> avisar;          // (texto, % ou -1)
    // motor que não deu certo não desfaz o PipeRFriM: fica anotado aqui e o resto segue
    public readonly List<string> Falhas = new List<string>();

    void Motor(string nome, Action instalar)
    {
        try { instalar(); }
        catch (Exception e) { Falhas.Add(nome + ": " + e.Message); }
    }
    public Instalacao(Action<string, int> a) { avisar = a; }

    void Baixar(string url, string arq, string nome)
    {
        var req = (HttpWebRequest)WebRequest.Create(url);
        req.UserAgent = "PipeRFriM-Instalador";
        req.ReadWriteTimeout = 60000;
        using (var r = req.GetResponse())
        using (var e = r.GetResponseStream())
        using (var s = File.Create(arq))
        {
            long total = r.ContentLength, feito = 0;
            var buf = new byte[1 << 17];
            int n, ult = -1;
            while ((n = e.Read(buf, 0, buf.Length)) > 0)
            {
                s.Write(buf, 0, n);
                feito += n;
                int p = total > 0 ? (int)(100 * feito / total) : -1;
                if (p != ult) { ult = p; avisar("Baixando " + nome + ": " + feito / 1048576 + (total > 0 ? " de " + total / 1048576 : "") + " MB", p); }
            }
            if (total > 0 && feito != total) throw new IOException("download de " + nome + " interrompido");
        }
    }

    static string Sha(string arq)
    {
        using (var h = SHA256.Create())
        using (var f = File.OpenRead(arq))
            return BitConverter.ToString(h.ComputeHash(f)).Replace("-", "").ToLowerInvariant();
    }

    static void Conferir(string arq, string esperado, string nome)
    {
        if (Sha(arq) != esperado)
            throw new InvalidDataException("o arquivo baixado de " + nome + " não confere com o publicado (SHA-256). Nada foi instalado; tente de novo.");
    }

    // a árvore do Code_Aster tem junções (post_install) e caminhos > 260 caracteres, que o Directory.Delete recursivo
    // não apaga (falhava na desinstalação): aí vai o rmdir /s do cmd, que não entra nas junções
    static void Apagar(string pasta)
    {
        if (!Directory.Exists(pasta)) return;
        try { Directory.Delete(pasta, true); return; }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        var i = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"), "/d /c rmdir /s /q \"" + pasta + "\"")
            { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Path.GetTempPath() };
        using (var p = Process.Start(i)) p.WaitForExit();
        if (Directory.Exists(pasta)) throw new IOException("não consegui apagar " + pasta);
    }

    static void Mover(string de, string para)
    {
        if (Directory.Exists(de)) Directory.Move(de, para); else File.Move(de, para);
    }

    // extrai numa subpasta do destino (mesmo disco) e troca item a item por renomeação: se algo falhar no meio, volta
    // tudo como estava; o que não é do pacote fica na pasta
    static void Trocar(string zip, string raizNoZip, string destino)
    {
        string novo = Path.Combine(destino, ".novo"), velho = Path.Combine(destino, ".velho");
        Directory.CreateDirectory(destino);
        Apagar(novo);
        Apagar(velho);
        var saiu = new List<string>();
        var entrou = new List<string>();
        try
        {
            ZipFile.ExtractToDirectory(zip, novo);
            string origem = Path.Combine(novo, raizNoZip);
            if (!Directory.Exists(origem)) throw new InvalidDataException("pacote sem a pasta " + raizNoZip);
            Directory.CreateDirectory(velho);
            foreach (string item in Directory.GetFileSystemEntries(origem).Select(Path.GetFileName))
            {
                string alvo = Path.Combine(destino, item);
                if (File.Exists(alvo) || Directory.Exists(alvo)) { Mover(alvo, Path.Combine(velho, item)); saiu.Add(item); }
                Mover(Path.Combine(origem, item), alvo);
                entrou.Add(item);
            }
        }
        catch
        {
            foreach (string item in entrou) Mover(Path.Combine(destino, item), Path.Combine(novo, raizNoZip, item));
            foreach (string item in saiu) Mover(Path.Combine(velho, item), Path.Combine(destino, item));
            try { Apagar(novo); Apagar(velho); } catch (IOException) { } catch (UnauthorizedAccessException) { }
            throw;
        }
        try { Apagar(novo); Apagar(velho); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }

    static bool Vazia(string pasta) { return !Directory.EnumerateFileSystemEntries(pasta).Any(); }

    // confere a pasta escolhida antes de baixar 200 MB
    static void Preparar(string destino)
    {
        if (File.Exists(destino)) throw new IOException("já existe um arquivo com o nome " + destino + ".");
        if (Directory.Exists(destino) && !Vazia(destino) && !Cfg.EhPipeRFriM(destino))
            throw new IOException("a pasta " + destino + " já tem outros arquivos. Escolha outra pasta.");
        try
        {
            Directory.CreateDirectory(destino);
            string t = Path.Combine(destino, ".teste-" + Guid.NewGuid().ToString("N"));
            File.WriteAllText(t, "");
            File.Delete(t);
        }
        catch (UnauthorizedAccessException)
        {
            throw new IOException("sem permissão para gravar em " + destino + ". Pastas como Arquivos de Programas pedem administrador; escolha outra.");
        }
        long livre = -1;
        try { livre = new DriveInfo(Path.GetPathRoot(destino)).AvailableFreeSpace; } catch (ArgumentException) { } catch (IOException) { }
        if (livre >= 0 && livre < 800L << 20)
            throw new IOException("falta espaço no disco de " + destino + ": o programa precisa de 800 MB livres.");
    }

    // tira da pasta só o que é do programa; a pasta some se ficar vazia
    static void Remover(string pasta)
    {
        if (!Cfg.EhPipeRFriM(pasta)) return;
        foreach (string item in Cfg.Itens.Concat(new[] { ".novo", ".velho" }))
        {
            string p = Path.Combine(pasta, item);
            if (Directory.Exists(p)) Directory.Delete(p, true); else if (File.Exists(p)) File.Delete(p);
        }
        if (Vazia(pasta)) Directory.Delete(pasta);
    }

    public static bool Aberto(string pasta)
    {
        string exe = Path.Combine(pasta, "PipeRFriM.exe");
        if (!File.Exists(exe)) return false;
        try { using (File.Open(exe, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) return false; }
        catch (IOException) { return true; }
        catch (UnauthorizedAccessException) { return true; }
    }

    // SHA-256 fixo; null (só no instalador de teste) = o publicado junto em <url>.sha256
    void BaixarConferido(string url, string sha, string arq, string nome)
    {
        if (sha == null)
        {
            Baixar(url + ".sha256", arq + ".sha256", "a conferência");
            sha = File.ReadAllText(arq + ".sha256").Trim().Split(' ')[0].ToLowerInvariant();
        }
        string local = JaBaixado(url, sha);
        if (local != null)
        {
            avisar("Usando " + nome + " já baixado (" + Path.GetFileName(local) + ")…", -1);
            File.Copy(local, arq, true);
            return;
        }
        Baixar(url, arq, nome);
        avisar("Conferindo " + nome + "…", -1);
        Conferir(arq, sha, nome);
    }

    // a página baixa os pacotes junto com o instalador (pedido de 14/dez): procura na pasta dele o arquivo com o nome do
    // link, também com o " (1)" que o navegador acrescenta; só vale se o SHA-256 bater com o publicado
    static string JaBaixado(string url, string sha)
    {
        string pasta = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        string nome = Path.GetFileName(new Uri(url).AbsolutePath), ext = Path.GetExtension(nome);
        string raiz = nome.Substring(0, nome.Length - ext.Length);
        if (pasta == null || !Directory.Exists(pasta)) return null;
        foreach (var f in Directory.GetFiles(pasta, raiz + "*" + ext).OrderByDescending(File.GetLastWriteTimeUtc))
        {
            string resto = Path.GetFileNameWithoutExtension(f).Substring(raiz.Length).Trim();
            if (resto.Length > 0 && !(resto.StartsWith("(") && resto.EndsWith(")"))) continue;
            try { if (Sha(f) == sha) return f; } catch (IOException) { }
        }
        return null;
    }

    public void Instalar(bool comOps, bool esperar)
    {
        string antes = Cfg.Instalado(), destino = Cfg.Destino;
        if (esperar)
            for (int k = 0; k < 120 && Aberto(destino); k++) { avisar("Esperando o PipeRFriM fechar…", -1); Thread.Sleep(500); }
        if (Aberto(destino) || antes != null && Aberto(antes)) throw new IOException("o PipeRFriM está aberto. Feche o programa e tente de novo.");
        bool existia = Directory.Exists(destino);
        Preparar(destino);
        string tmp = Path.Combine(Path.GetTempPath(), "PipeRFriM-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(tmp);
        Directory.CreateDirectory(Cfg.Programas);
        try
        {
            string zip = Path.Combine(tmp, "app.zip"), sha = Path.Combine(tmp, "app.sha256");
            Baixar(Cfg.UrlApp + ".sha256", sha, "a conferência");
            string shaApp = File.ReadAllText(sha).Trim().Split(' ')[0].ToLowerInvariant();
            // o mesmo pacote já instalado nesta pasta não é baixado nem trocado de novo (pedido de 14/dez)
            bool mesmo = antes != null && string.Equals(antes, destino, StringComparison.OrdinalIgnoreCase)
                         && Cfg.EhPipeRFriM(destino) && shaApp == PacoteInstalado();
            if (!mesmo) BaixarConferido(Cfg.UrlApp, shaApp, zip, "o PipeRFriM");
            string ops = Path.Combine(tmp, "ops.zip");
            bool baixarOps = comOps && !File.Exists(Cfg.ExeOps);
            if (baixarOps) BaixarConferido(Cfg.UrlOps, Cfg.ShaOps, ops, "o OpenSees (site oficial)");
            if (mesmo) avisar("O PipeRFriM desta versão já está instalado.", -1);
            else
            {
                avisar("Instalando o PipeRFriM…", -1);
                Trocar(zip, "PipeRFriM", destino);
            }
            if (baixarOps)
            {
                avisar("Instalando o OpenSees…", -1);
                Trocar(ops, "OpenSees3.8.0", Cfg.PastaOps);
            }
            if (comOps) RuntimeVC();
            Registrar();
            using (var k = Registry.CurrentUser.CreateSubKey(Cfg.Chave)) k.SetValue("PacoteSha256", shaApp);
            // mudou de pasta: a instalação antiga sai, sem levar arquivo do usuário que esteja nela
            if (antes != null && !string.Equals(antes, destino, StringComparison.OrdinalIgnoreCase))
                try { Remover(antes); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
        catch
        {
            if (!existia && Directory.Exists(destino) && Vazia(destino)) Directory.Delete(destino);
            throw;
        }
        finally { try { Apagar(tmp); } catch (IOException) { } }
        avisar("Pronto.", 100);
    }

    // o OpenSees.exe precisa do runtime do Visual C++; o pacote oficial traz o instalador da Microsoft
    void RuntimeVC()
    {
        string sis = Environment.SystemDirectory, vc = Path.Combine(Cfg.PastaOps, "bin", "vc_redist.x64.exe");
        bool tem = new[] { "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll" }.All(d => File.Exists(Path.Combine(sis, d)));
        if (tem || !File.Exists(vc)) return;
        avisar("Instalando o runtime do Visual C++ (o Windows vai pedir permissão)…", -1);
        try { using (var p = Process.Start(vc, "/install /passive /norestart")) p.WaitForExit(); }
        catch (Win32Exception) { }                  // permissão negada: o PipeRFriM abre e usa o motor próprio
    }

    static void Atalho(string arq, string alvo, string args, string descricao)
    {
        dynamic sh = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic a = sh.CreateShortcut(arq);
        a.TargetPath = alvo;
        a.Arguments = args;
        a.WorkingDirectory = Path.GetDirectoryName(alvo);
        a.Description = descricao;
        a.Save();
    }

    // SHA-256 do pacote do PipeRFriM instalado (gravado na chave de desinstalação; some junto com ela)
    static string PacoteInstalado()
    {
        using (var k = Registry.CurrentUser.OpenSubKey(Cfg.Chave)) return k == null ? null : k.GetValue("PacoteSha256") as string;
    }

    static void Registrar()
    {
        string eu = Assembly.GetExecutingAssembly().Location;
        Directory.CreateDirectory(Cfg.Dados);
        File.WriteAllText(Cfg.Anotacao, Cfg.Destino);
        if (!string.Equals(eu, Cfg.Copia, StringComparison.OrdinalIgnoreCase)) File.Copy(eu, Cfg.Copia, true);
        Atalho(Cfg.AtalhoMenu, Cfg.Exe, "", "PipeRFriM: análise de flexibilidade de tubulação");
        Atalho(Cfg.AtalhoMesa, Cfg.Exe, "", "PipeRFriM: análise de flexibilidade de tubulação");
        Atalho(Cfg.AtalhoTirar, Cfg.Copia, "/desinstalar", "Remover o PipeRFriM deste computador");
        using (var k = Registry.CurrentUser.CreateSubKey(Cfg.Chave))
        {
            k.SetValue("DisplayName", "PipeRFriM");
            k.SetValue("DisplayIcon", Cfg.Exe);
            k.SetValue("Publisher", "Matheus Pinheiro Raposo");
            k.SetValue("URLInfoAbout", "https://matheusmerlim1.github.io/PipeRFriM/");
            k.SetValue("InstallLocation", Cfg.Destino);
            k.SetValue("UninstallString", "\"" + Cfg.Copia + "\" /desinstalar");
            k.SetValue("NoModify", 1);
            k.SetValue("NoRepair", 1);
        }
    }

    // o programa, os atalhos, o registro do Windows e esta cópia do instalador. Modelos, configurações e arquivos do
    // usuário na pasta ficam; o OpenSees só sai se pedirem (outros programas podem usar)
    public static void Desinstalar(bool comOps)
    {
        string pasta = Cfg.Instalado();
        if (pasta != null && Aberto(pasta)) throw new IOException("o PipeRFriM está aberto. Feche o programa e tente de novo.");
        if (comOps) Apagar(Cfg.PastaOps);
        if (pasta != null) Remover(pasta);
        foreach (var a in new[] { Cfg.AtalhoMenu, Cfg.AtalhoMesa, Cfg.AtalhoTirar, Cfg.Anotacao }) if (File.Exists(a)) File.Delete(a);
        Registry.CurrentUser.DeleteSubKeyTree(Cfg.Chave, false);
        ApagarCopia();
    }

    // um .exe aberto não se apaga: um cmd espera este processo sair, apaga a cópia e a pasta dela (se ficou vazia; o
    // registro de erros do programa mora ali)
    static void ApagarCopia()
    {
        if (!File.Exists(Cfg.Copia)) return;
        var i = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"),
            "/d /c \"(for /L %i in (1,1,60) do @if exist \"%OFM_EXE%\" (del /f /q \"%OFM_EXE%\" 2>nul & if exist \"%OFM_EXE%\" ping -n 2 127.0.0.1 >nul)) & rmdir \"%OFM_DIR%\" 2>nul\"")
        { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Path.GetTempPath() };
        i.EnvironmentVariables["OFM_EXE"] = Cfg.Copia;
        i.EnvironmentVariables["OFM_DIR"] = Cfg.Dados;
        using (Process.Start(i)) { }
    }
}

class JanelaRemover : Form
{
    public JanelaRemover()
    {
        Text = "Desinstalar o PipeRFriM";
        Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location);
        Font = new Font("Segoe UI", 9.5f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(540, 300);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = MinimizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        var t = new Label { Text = "Remover o PipeRFriM deste computador?", Font = new Font("Segoe UI", 13f, FontStyle.Bold), Location = new Point(18, 14), AutoSize = true };
        var s = new Label
        {
            Text = "Pasta:\n" + (Cfg.Instalado() ?? "o programa já não está na pasta; saem os atalhos e o registro"),
            Location = new Point(20, 52), Size = new Size(500, 42), AutoEllipsis = true
        };
        var f = new Label
        {
            Text = "Seus modelos, as configurações e outros arquivos que estiverem na pasta ficam.",
            Location = new Point(20, 98), Size = new Size(500, 42)
        };
        var ops = new CheckBox { Text = "Remover também o OpenSees 3.8.0 (outros programas podem usar)", Enabled = Directory.Exists(Cfg.PastaOps) };
        ops.SetBounds(20, 142, 500, 26);
        var sim = new Button { Text = "Desinstalar" };
        sim.SetBounds(308, 250, 104, 32);
        var nao = new Button { Text = "Cancelar", DialogResult = DialogResult.Cancel };
        nao.SetBounds(420, 250, 100, 32);
        Controls.AddRange(new Control[] { t, s, f, ops, sim, nao });
        CancelButton = nao;
        Shown += delegate { nao.Focus(); };
        nao.Click += delegate { Close(); };
        sim.Click += delegate
        {
            sim.Enabled = nao.Enabled = false;
            UseWaitCursor = true;
            Update();
            try { Instalacao.Desinstalar(ops.Checked); }
            catch (Exception e)
            {
                UseWaitCursor = false;
                sim.Enabled = nao.Enabled = true;
                MessageBox.Show(this, "Não deu certo: " + e.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
            UseWaitCursor = false;
            MessageBox.Show(this, "PipeRFriM removido.", Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
            Close();
        };
    }
}

class Janela : Form
{
    readonly CheckBox cbOps = new CheckBox(), cbLic = new CheckBox();
    readonly Button bt = new Button(), btFechar = new Button(), btPasta = new Button();
    readonly TextBox ePasta = new TextBox();
    readonly ProgressBar barra = new ProgressBar();
    readonly Label estado = new Label();
    readonly bool atualizar;
    bool instalando, pronto;

    public Janela(bool atualizar)
    {
        this.atualizar = atualizar;
        Text = atualizar ? "Atualizar o PipeRFriM" : "Instalar o PipeRFriM";
        Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location);
        Font = new Font("Segoe UI", 9.5f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(600, 572);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        var t = new Label { Text = Text, Font = new Font("Segoe UI", 16f, FontStyle.Bold), Location = new Point(20, 14), AutoSize = true };
        var s = new Label
        {
            Text = atualizar ? "Pasta do programa:" : "Pasta de instalação (a sugerida não pede administrador):",
            Location = new Point(22, 54), Size = new Size(556, 22)
        };
        ePasta.SetBounds(22, 78, 446, 26);
        ePasta.Text = Cfg.Destino;
        ePasta.AccessibleName = "Pasta de instalação";
        ePasta.ReadOnly = atualizar;
        btPasta.Text = "Procurar…";
        btPasta.SetBounds(478, 76, 100, 29);
        btPasta.Enabled = !atualizar;
        btPasta.Click += delegate
        {
            using (var d = new FolderBrowserDialog { Description = "Onde instalar? O programa fica numa subpasta PipeRFriM.", ShowNewFolderButton = true })
                if (d.ShowDialog(this) == DialogResult.OK) ePasta.Text = Cfg.Normalizar(d.SelectedPath);
        };
        cbOps.Text = "Instalar o OpenSees 3.8.0 — verificação independente (site oficial, 36 MB)";
        cbOps.SetBounds(22, 116, 556, 26);
        cbOps.Checked = true;
        var flex = new Label { Text = "Sempre instalado: motor de flexibilidade próprio (tubulação — B31.3, apoios com folga e atrito, casos SUS/OPE/EXP).", ForeColor = SystemColors.GrayText };
        flex.SetBounds(40, 144, 538, 48);
        string[] esc = Cfg.Escolha();                    // marcado na página: vem no nome do arquivo
        if (esc != null) cbOps.Checked = esc.Contains("opensees");
        var lic = new TextBox { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Text = Licenca(), AccessibleName = "Licença do OpenSees" };
        lic.SetBounds(22, 200, 556, 190);
        cbLic.Text = "Li e aceito a licença do OpenSees (ensino, pesquisa e uso interno)";
        cbLic.SetBounds(22, 396, 556, 26);
        estado.SetBounds(22, 442, 556, 46);
        barra.SetBounds(22, 492, 556, 16);
        bt.Text = atualizar ? "Atualizar" : "Instalar";
        bt.SetBounds(368, 524, 100, 32);
        btFechar.Text = "Cancelar";
        btFechar.SetBounds(478, 524, 100, 32);
        Controls.AddRange(new Control[] { t, s, ePasta, btPasta, cbOps, flex, lic, cbLic, estado, barra, bt, btFechar });
        AcceptButton = bt;
        if (File.Exists(Cfg.ExeOps))
        {
            cbOps.Text = "O OpenSees 3.8.0 já está instalado";
            cbOps.Enabled = false;
        }
        else if (atualizar) cbOps.Checked = false;
        // quem não quis o OpenSees não é perguntado a cada atualização; atualizar não instala motor novo
        // o aceite é sempre do usuário: a caixa abre desmarcada e só libera com a licença rolada até o fim. Atualizar não
        // instala o OpenSees de novo: nem mostra a licença
        bool pedir = !(atualizar && File.Exists(Cfg.ExeOps));
        cbLic.Checked = cbLic.Enabled = false;
        var dica = new Label { Text = "Role a licença até o fim para poder aceitar.", ForeColor = SystemColors.GrayText };
        dica.SetBounds(40, 420, 538, 20);
        Controls.Add(dica);
        var fim = new System.Windows.Forms.Timer { Interval = 150 };
        fim.Tick += delegate
        {
            if (!lic.Visible || lic.GetCharIndexFromPosition(new Point(lic.ClientSize.Width - 4, lic.ClientSize.Height - 4)) < lic.Text.TrimEnd().Length - 1) return;
            fim.Stop();
            cbLic.Enabled = true;
            dica.Visible = false;
        };
        fim.Start();
        FormClosed += delegate { fim.Dispose(); };
        EventHandler liga = delegate { 
            bool mostra = pedir && cbOps.Checked;
            cbLic.Visible = lic.Visible = mostra;
            dica.Visible = mostra && !cbLic.Enabled;
            bt.Enabled = !mostra || cbLic.Checked;
        };
        cbOps.CheckedChanged += liga;
        cbLic.CheckedChanged += liga;
        liga(null, null);
        bt.Click += delegate { if (pronto) Abrir(); else Iniciar(); };
        btFechar.Click += delegate { Close(); };
        FormClosing += (o, e) => { if (instalando) e.Cancel = true; };
        Shown += delegate { lic.Select(0, 0); (lic.Visible ? (Control)lic : bt).Focus(); };
        if (atualizar && bt.Enabled) Shown += delegate { Iniciar(); };
    }

    public static string Licenca()
    {
        using (var r = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("licenca.txt")))
            return r.ReadToEnd().Replace("\r\n", "\n").Replace("\n", "\r\n");
    }

    void Abrir()
    {
        Process.Start(new ProcessStartInfo(Cfg.Exe) { WorkingDirectory = Cfg.Destino });
        Close();
    }

    void Iniciar()
    {
        try { Cfg.Destino = ePasta.Text = Cfg.Normalizar(ePasta.Text); }
        catch (ArgumentException e) { estado.Text = "Confira a pasta: " + e.Message; ePasta.Focus(); return; }
        instalando = true;
        bt.Enabled = btFechar.Enabled = btPasta.Enabled = cbOps.Enabled = cbLic.Enabled = false;
        ePasta.ReadOnly = true;
        bool ops = cbOps.Checked;
        var w = new BackgroundWorker { WorkerReportsProgress = true };
        List<string> falhas = null;
        w.DoWork += delegate
        {
            var ins = new Instalacao((txt, p) => w.ReportProgress(Math.Max(p, 0), Tuple.Create(txt, p)));
            falhas = ins.Falhas;
            ins.Instalar(ops, atualizar);
        };
        w.ProgressChanged += (o, e) =>
        {
            var x = (Tuple<string, int>)e.UserState;
            estado.Text = x.Item1;
            barra.Style = x.Item2 < 0 ? ProgressBarStyle.Marquee : ProgressBarStyle.Continuous;
            if (x.Item2 >= 0) barra.Value = Math.Min(x.Item2, 100);
        };
        w.RunWorkerCompleted += (o, e) =>
        {
            instalando = false;
            btFechar.Enabled = bt.Enabled = true;
            btFechar.Text = "Fechar";
            barra.Style = ProgressBarStyle.Continuous;
            if (e.Error != null)
            {
                barra.Value = 0;
                estado.Text = "Não deu certo: " + e.Error.Message;
                bt.Text = "Tentar de novo";
                btPasta.Enabled = !atualizar;
                ePasta.ReadOnly = atualizar;
                return;
            }
            pronto = true;
            var m = new List<string>();
            if (File.Exists(Cfg.ExeOps)) m.Add("OpenSees");
            estado.Text = "PipeRFriM instalado. Motores: flexibilidade (próprio)" + (m.Count > 0 ? ", " + string.Join(", ", m) : "") + "."
                + (falhas != null && falhas.Count > 0 ? " Não deu certo — " + string.Join("; ", falhas) + " (rode o instalador de novo para tentar)." : "");
            bt.Text = "Abrir";
            if (atualizar) Abrir();
        };
        w.RunWorkerAsync();
    }
}

static class Programa
{
    [STAThread]
    static int Main(string[] args)
    {
        ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
        Func<string, bool> tem = o => args.Contains(o, StringComparer.OrdinalIgnoreCase);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (tem("/silencioso"))
        {
            try
            {
                string p = args.FirstOrDefault(a => a.StartsWith("/pasta:", StringComparison.OrdinalIgnoreCase));
                if (p != null) Cfg.Destino = Cfg.Normalizar(p.Substring(7));
                if (tem("/desinstalar")) { Instalacao.Desinstalar(tem("/comopensees")); return 0; }
                string[] esc = Cfg.Escolha();                // nome do arquivo com a escolha da página vale também aqui
                bool ops = esc != null ? esc.Contains("opensees") : !tem("/semopensees");
                var ins = new Instalacao(delegate { });
                ins.Instalar(ops, tem("/atualizar"));
                if (ins.Falhas.Count > 0)
                    File.WriteAllText(Path.Combine(Path.GetTempPath(), "PipeRFriM-Instalador.log"), string.Join(Environment.NewLine, ins.Falhas));
                return 0;
            }
            catch (Exception e)
            {
                File.WriteAllText(Path.Combine(Path.GetTempPath(), "PipeRFriM-Instalador.log"), e.ToString());
                return 1;
            }
        }
        if (tem("/desinstalar"))
        {
            Application.Run(new JanelaRemover());
            return 0;
        }
        Application.Run(new Janela(tem("/atualizar")));
        return 0;
    }
}
