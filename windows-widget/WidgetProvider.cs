using System.Globalization;
using System.Text.Json;
using Microsoft.Windows.Widgets.Providers;

internal sealed class WidgetProvider : IWidgetProvider
{
    private const string Template = """
        {
          "type": "AdaptiveCard",
          "version": "1.5",
          "body": [
            {"type": "TextBlock", "text": "Claude Code", "weight": "Bolder", "spacing": "None"},
            {"type": "TextBlock", "text": "${claude}", "size": "Small", "spacing": "None", "wrap": true},
            {"type": "TextBlock", "text": "Codex", "weight": "Bolder", "spacing": "Small", "separator": true},
            {"type": "TextBlock", "text": "${codex}", "size": "Small", "spacing": "None", "wrap": true}
          ]
        }
        """;

    private static readonly string SnapshotPath = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "ClaudeBar", "windows-widget.json");

    private readonly WidgetManager manager = WidgetManager.GetDefault();
    private readonly Dictionary<string, string?> widgets = new();
    private readonly Timer timer;
    private readonly bool pt = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "pt";

    public WidgetProvider()
    {
        foreach (var widget in manager.GetWidgetInfos())
            widgets[widget.WidgetContext.Id] = null;

        timer = new Timer(_ => Refresh(), null, TimeSpan.Zero, TimeSpan.FromSeconds(3));
    }

    public void CreateWidget(WidgetContext context) => Track(context);
    public void Activate(WidgetContext context) => Track(context);
    public void OnWidgetContextChanged(WidgetContextChangedArgs args) => Track(args.WidgetContext);
    public void Deactivate(string widgetId) { }
    public void OnActionInvoked(WidgetActionInvokedArgs args) { }

    public void DeleteWidget(string widgetId, string customState)
    {
        lock (widgets)
            widgets.Remove(widgetId);
    }

    private void Track(WidgetContext context)
    {
        lock (widgets)
            widgets[context.Id] = null;
        timer.Change(TimeSpan.Zero, TimeSpan.FromSeconds(3));
    }

    private void Refresh()
    {
        if (!Monitor.TryEnter(widgets))
            return;

        try
        {
            if (widgets.Count == 0)
                return;

            var data = ReadData();
            foreach (var (id, previous) in widgets.ToArray())
            {
                if (data == previous)
                    continue;

                try
                {
                    manager.UpdateWidget(new WidgetUpdateRequestOptions(id) { Template = Template, Data = data });
                    widgets[id] = data;
                }
                catch (System.Runtime.InteropServices.COMException)
                {
                    // The host may be restarting or removing this instance.
                }
            }
        }
        finally
        {
            Monitor.Exit(widgets);
        }
    }

    private string ReadData()
    {
        var unavailable = pt ? "Abra o PETAI" : "Open PETAI";
        try
        {
            using var stream = new FileStream(SnapshotPath, FileMode.Open, FileAccess.Read,
                FileShare.ReadWrite | FileShare.Delete);
            using var document = JsonDocument.Parse(stream);
            var root = document.RootElement;
            var age = DateTimeOffset.UtcNow.ToUnixTimeSeconds() - root.GetProperty("updated").GetInt64();
            if (age is >= -5 and <= 20)
            {
                return JsonSerializer.Serialize(new
                {
                    claude = Format(root.GetProperty("claude")),
                    codex = Format(root.GetProperty("codex"))
                });
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException
            or JsonException or KeyNotFoundException or InvalidOperationException or FormatException)
        {
            // A missing, stale or invalid snapshot has the same display state.
        }
        return JsonSerializer.Serialize(new { claude = unavailable, codex = unavailable });
    }

    private string Format(JsonElement agent)
    {
        var state = agent.GetProperty("state").GetString() switch
        {
            "working" => pt ? "Trabalhando" : "Working",
            "active" => pt ? "Atividade recente" : "Recently active",
            "waiting" => pt ? "Aguardando você" : "Waiting for you",
            "done" => pt ? "Concluído" : "Done",
            "error" => pt ? "Erro" : "Error",
            "offline" => pt ? "Indisponível" : "Unavailable",
            _ => pt ? "Sem atividade" : "Idle"
        };
        var usage = agent.GetProperty("usage").GetString();
        return string.IsNullOrEmpty(usage) ? state : $"{state} · {usage}";
    }
}
