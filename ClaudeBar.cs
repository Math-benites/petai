using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;

// ClaudeBar: barra pequena always-on-top com consumo da janela de 5h do Claude Code.
// Le logs locais ~/.claude/projects/**/*.jsonl. Sem rede, sem dependencias.
class ClaudeBar : Form
{
    static readonly TimeSpan Window = TimeSpan.FromHours(5);
    static readonly string CfgDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "ClaudeBar");
    static readonly string CfgFile = Path.Combine(CfgDir, "config.ini");
    static readonly string ProjDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".claude", "projects");

    static readonly Regex RxTs = new Regex("\"timestamp\":\"([^\"]+)\"", RegexOptions.Compiled);
    static readonly Regex RxId = new Regex("\"id\":\"(msg_[^\"]+)\"", RegexOptions.Compiled);
    static readonly Regex RxReq = new Regex("\"requestId\":\"([^\"]+)\"", RegexOptions.Compiled);
    static readonly Regex RxIn = new Regex("\"input_tokens\":(\\d+)", RegexOptions.Compiled);
    static readonly Regex RxOut = new Regex("\"output_tokens\":(\\d+)", RegexOptions.Compiled);
    static readonly Regex RxCc = new Regex("\"cache_creation_input_tokens\":(\\d+)", RegexOptions.Compiled);

    long limitTokens = 0;          // 0 = automatico (maior bloco historico)
    bool topMost = true;
    long used, effLimit;
    DateTime? resetAt;
    bool active;
    string err = "";
    Point dragFrom;
    Timer timer = new Timer();
    ToolTip tip = new ToolTip();

    struct Ev { public DateTime T; public long Tok; }

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        Application.Run(new ClaudeBar());
    }

    ClaudeBar()
    {
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        Size = new Size(290, 38);
        BackColor = Color.FromArgb(24, 24, 27);
        Opacity = 0.92;
        DoubleBuffered = true;
        LoadCfg();
        TopMost = topMost;

        var menu = new ContextMenuStrip();
        menu.Items.Add("Atualizar agora", null, (s, e) => Refresh2());
        menu.Items.Add("Definir limite de tokens...", null, (s, e) => AskLimit());
        menu.Items.Add("Limite automatico", null, (s, e) => { limitTokens = 0; SaveCfg(); Refresh2(); });
        var top = new ToolStripMenuItem("Sempre no topo") { Checked = topMost, CheckOnClick = true };
        top.CheckedChanged += (s, e) => { topMost = top.Checked; TopMost = topMost; SaveCfg(); };
        menu.Items.Add(top);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Sair", null, (s, e) => Close());
        ContextMenuStrip = menu;

        MouseDown += (s, e) => { if (e.Button == MouseButtons.Left) dragFrom = e.Location; };
        MouseMove += (s, e) =>
        {
            if (e.Button == MouseButtons.Left)
                Location = new Point(Location.X + e.X - dragFrom.X, Location.Y + e.Y - dragFrom.Y);
        };
        MouseUp += (s, e) => { if (e.Button == MouseButtons.Left) SaveCfg(); };

        timer.Interval = 30000;
        timer.Tick += (s, e) => Refresh2();
        timer.Start();
        Refresh2();
    }

    // ---- endpoint de uso real (api.anthropic.com/api/oauth/usage) ----
    static readonly string CredFile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".claude", ".credentials.json");
    static readonly Regex RxTok = new Regex("\"accessToken\"\\s*:\\s*\"([^\"]+)\"", RegexOptions.Compiled);
    static readonly Regex RxExp = new Regex("\"expiresAt\"\\s*:\\s*(\\d+)", RegexOptions.Compiled);
    static readonly Regex RxFive = new Regex("\"five_hour\"\\s*:\\s*\\{[^}]*?\"utilization\"\\s*:\\s*([0-9.]+)[^}]*?\"resets_at\"\\s*:\\s*\"([^\"]+)\"", RegexOptions.Compiled);
    static readonly Regex RxSeven = new Regex("\"seven_day\"\\s*:\\s*\\{[^}]*?\"utilization\"\\s*:\\s*([0-9.]+)", RegexOptions.Compiled);

    double? apiPct5, apiPct7;
    DateTime? apiReset;
    string apiStatus = "";
    DateTime lastApi = DateTime.MinValue;
    volatile bool busy;

    void FetchApi()
    {
        if ((DateTime.UtcNow - lastApi).TotalSeconds < 60) return;
        lastApi = DateTime.UtcNow;
        try
        {
            if (!File.Exists(CredFile)) { apiStatus = "sem credenciais"; apiPct5 = null; return; }
            string json = File.ReadAllText(CredFile);
            var mt = RxTok.Match(json); var me = RxExp.Match(json);
            if (!mt.Success) { apiStatus = "sem token"; apiPct5 = null; return; }
            if (me.Success && DateTime.UtcNow >= new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddMilliseconds(double.Parse(me.Groups[1].Value)))
            { apiStatus = "token expirado (use o Claude Code)"; apiPct5 = null; return; }

            System.Net.ServicePointManager.SecurityProtocol = (System.Net.SecurityProtocolType)3072; // TLS 1.2
            var req = (System.Net.HttpWebRequest)System.Net.WebRequest.Create("https://api.anthropic.com/api/oauth/usage");
            req.Headers["Authorization"] = "Bearer " + mt.Groups[1].Value;
            req.Headers["anthropic-beta"] = "oauth-2025-04-20";
            req.UserAgent = "ClaudeBar/1.0";
            req.Timeout = 10000;
            string body;
            using (var resp = (System.Net.HttpWebResponse)req.GetResponse())
            using (var sr = new StreamReader(resp.GetResponseStream()))
                body = sr.ReadToEnd();

            var m5 = RxFive.Match(body);
            if (!m5.Success) { apiStatus = "resposta inesperada"; apiPct5 = null; return; }
            apiPct5 = double.Parse(m5.Groups[1].Value, CultureInfo.InvariantCulture);
            DateTime r;
            apiReset = DateTime.TryParse(m5.Groups[2].Value, CultureInfo.InvariantCulture,
                DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal, out r) ? (DateTime?)r : null;
            var m7 = RxSeven.Match(body);
            apiPct7 = m7.Success ? (double?)double.Parse(m7.Groups[1].Value, CultureInfo.InvariantCulture) : null;
            apiStatus = "";
        }
        catch (System.Net.WebException wex)
        {
            var hr = wex.Response as System.Net.HttpWebResponse;
            apiStatus = hr != null ? "API " + (int)hr.StatusCode : "sem rede";
            apiPct5 = null;
        }
        catch (Exception ex) { apiStatus = ex.Message; apiPct5 = null; }
    }

    void Refresh2()
    {
        if (busy) return;
        busy = true;
        System.Threading.ThreadPool.QueueUserWorkItem(_ =>
        {
            try { Compute(); err = ""; }
            catch (Exception ex) { err = ex.Message; }
            FetchApi();
            busy = false;
            try { BeginInvoke((Action)Invalidate); } catch { }
        });
    }

    void Compute()
    {
        var now = DateTime.UtcNow;
        var since = now.AddDays(-30);
        var seen = new HashSet<string>();
        var evs = new List<Ev>();

        if (!Directory.Exists(ProjDir)) throw new Exception("sem ~/.claude/projects");
        foreach (var f in Directory.EnumerateFiles(ProjDir, "*.jsonl", SearchOption.AllDirectories))
        {
            try { if (File.GetLastWriteTimeUtc(f) < since) continue; } catch { continue; }
            try
            {
                using (var fs = new FileStream(f, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                using (var sr = new StreamReader(fs))
                {
                    string line;
                    while ((line = sr.ReadLine()) != null)
                    {
                        if (line.IndexOf("\"usage\"", StringComparison.Ordinal) < 0) continue;
                        var mt = RxTs.Match(line); if (!mt.Success) continue;
                        DateTime t;
                        if (!DateTime.TryParse(mt.Groups[1].Value, CultureInfo.InvariantCulture,
                            DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal, out t)) continue;
                        if (t < since) continue;
                        var mi = RxId.Match(line); var mr = RxReq.Match(line);
                        if (mi.Success && mr.Success && !seen.Add(mi.Groups[1].Value + ":" + mr.Groups[1].Value)) continue;
                        // usage do assistant: pega o primeiro bloco de tokens apos "usage"
                        int u = line.IndexOf("\"usage\"", StringComparison.Ordinal);
                        string tail = line.Substring(u);
                        long tok = Num(RxIn, tail) + Num(RxOut, tail) + Num(RxCc, tail);
                        if (tok > 0) evs.Add(new Ev { T = t, Tok = tok });
                    }
                }
            }
            catch { }
        }

        evs.Sort((a, b) => a.T.CompareTo(b.T));
        // blocos de 5h (estilo ccusage): inicio = hora cheia do 1o evento
        var blocks = new List<KeyValuePair<DateTime, long>>();
        DateTime bs = DateTime.MinValue; long sum = 0; bool open = false;
        foreach (var e in evs)
        {
            if (!open || e.T >= bs + Window)
            {
                if (open) blocks.Add(new KeyValuePair<DateTime, long>(bs, sum));
                bs = new DateTime(e.T.Year, e.T.Month, e.T.Day, e.T.Hour, 0, 0, DateTimeKind.Utc);
                sum = 0; open = true;
            }
            sum += e.Tok;
        }
        active = open && now < bs + Window;
        used = active ? sum : 0;
        resetAt = active ? (DateTime?)(bs + Window) : null;
        if (open && !active) blocks.Add(new KeyValuePair<DateTime, long>(bs, sum));
        else if (open && active) { /* bloco atual fora do calculo do max, a menos que seja o unico */ }

        long max = blocks.Count > 0 ? blocks.Max(b => b.Value) : 0;
        if (active && sum > max) max = sum;
        effLimit = limitTokens > 0 ? limitTokens : Math.Max(max, 1);
    }

    static long Num(Regex r, string s)
    {
        var m = r.Match(s);
        return m.Success ? long.Parse(m.Groups[1].Value) : 0;
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
        bool real = apiPct5.HasValue;
        double pct = real ? Math.Min(1.0, apiPct5.Value / 100.0)
                          : (effLimit > 0 ? Math.Min(1.0, (double)used / effLimit) : 0);
        DateTime? rst = real ? apiReset : resetAt;
        bool act = real ? (apiReset.HasValue && apiReset.Value > DateTime.UtcNow) : active;
        Color c = pct < 0.6 ? Color.FromArgb(74, 190, 120) : pct < 0.85 ? Color.FromArgb(240, 180, 50) : Color.FromArgb(235, 85, 75);

        var bar = new Rectangle(8, 22, Width - 16, 8);
        using (var b = new SolidBrush(Color.FromArgb(55, 55, 60))) g.FillRectangle(b, bar);
        if (pct > 0)
            using (var b = new SolidBrush(c)) g.FillRectangle(b, bar.X, bar.Y, (int)(bar.Width * pct), bar.Height);

        string left, right;
        if (err != "") { left = "erro"; right = err; }
        else
        {
            left = string.Format("{0:0}%{1}", pct * 100, real ? "" : "~");
            if (act && rst.HasValue)
            {
                var rem = rst.Value - DateTime.UtcNow; if (rem < TimeSpan.Zero) rem = TimeSpan.Zero;
                right = string.Format("reset {0}h{1:00}m ({2:HH:mm})", (int)rem.TotalHours, rem.Minutes, rst.Value.ToLocalTime());
                if (real && apiPct7.HasValue) right += string.Format("  7d {0:0}%", apiPct7.Value);
            }
            else right = real ? "sem sessao ativa" : "sem sessao ativa";
            tip.SetToolTip(this, real ? "Uso real (API)" : "Estimativa local (~). API: " + (apiStatus == "" ? "aguardando" : apiStatus));
        }
        using (var f = new Font("Segoe UI Semibold", 9f))
        using (var fb = new SolidBrush(Color.White))
        using (var fg = new SolidBrush(Color.FromArgb(180, 180, 185)))
        {
            g.DrawString(left, f, fb, 6, 2);
            var sz = g.MeasureString(right, f);
            g.DrawString(right, f, fg, Width - sz.Width - 4, 2);
        }
        using (var p = new Pen(Color.FromArgb(70, 70, 75))) g.DrawRectangle(p, 0, 0, Width - 1, Height - 1);
    }

    protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(BackColor); }

    protected override void OnFormClosing(FormClosingEventArgs e) { SaveCfg(); base.OnFormClosing(e); }

    void AskLimit()
    {
        using (var d = new Form())
        {
            d.Text = "Limite de tokens (janela 5h)";
            d.FormBorderStyle = FormBorderStyle.FixedDialog; d.StartPosition = FormStartPosition.CenterScreen;
            d.MaximizeBox = false; d.MinimizeBox = false; d.TopMost = true; d.ClientSize = new Size(300, 90);
            var l = new Label { Text = "Tokens (0 = automatico):", Left = 10, Top = 10, Width = 280 };
            var t = new TextBox { Left = 10, Top = 32, Width = 280, Text = limitTokens.ToString() };
            var ok = new Button { Text = "OK", Left = 215, Top = 58, Width = 75, DialogResult = DialogResult.OK };
            d.Controls.AddRange(new Control[] { l, t, ok }); d.AcceptButton = ok;
            if (d.ShowDialog() == DialogResult.OK)
            {
                long v; if (long.TryParse(t.Text.Trim(), out v) && v >= 0) { limitTokens = v; SaveCfg(); Refresh2(); }
            }
        }
    }

    void LoadCfg()
    {
        int x = -1, y = -1;
        try
        {
            if (File.Exists(CfgFile))
                foreach (var ln in File.ReadAllLines(CfgFile))
                {
                    var p = ln.Split('='); if (p.Length != 2) continue;
                    switch (p[0].Trim())
                    {
                        case "limit": long.TryParse(p[1], out limitTokens); break;
                        case "x": int.TryParse(p[1], out x); break;
                        case "y": int.TryParse(p[1], out y); break;
                        case "topmost": topMost = p[1].Trim() != "0"; break;
                    }
                }
        }
        catch { }
        var wa = Screen.PrimaryScreen.WorkingArea;
        if (x < 0 || y < 0 || !SystemInformation.VirtualScreen.Contains(x, y)) { x = wa.Right - Width - 12; y = wa.Bottom - Height - 12; }
        Location = new Point(x, y);
    }

    void SaveCfg()
    {
        try
        {
            Directory.CreateDirectory(CfgDir);
            File.WriteAllLines(CfgFile, new[] {
                "limit=" + limitTokens, "x=" + Location.X, "y=" + Location.Y, "topmost=" + (topMost ? "1" : "0") });
        }
        catch { }
    }
}
