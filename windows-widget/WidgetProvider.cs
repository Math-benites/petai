using System.Globalization;
using System.Text;
using System.Text.Json;
using Microsoft.Windows.Widgets.Providers;
using Windows.UI.ViewManagement;

internal sealed class WidgetProvider : IWidgetProvider
{
    private const string Template = """
        {
          "type": "AdaptiveCard",
          "version": "1.5",
          "body": [
            {
              "type": "ColumnSet",
              "columns": [
                {
                  "$data": "${agents}",
                  "type": "Column", "width": "stretch", "spacing": "Small",
                  "items": [
                    {"type": "Image", "url": "${portrait}", "width": "38px", "altText": ""},
                    {"type": "TextBlock", "text": "${name}", "weight": "Bolder", "size": "Small", "spacing": "Small"},
                    {"type": "TextBlock", "text": "${status}", "color": "${statusColor}", "size": "Small", "spacing": "None", "wrap": true},
                    {
                      "$when": "${hasUsage}",
                      "type": "ColumnSet", "spacing": "None",
                      "columns": [
                        {
                          "$data": "${usage}", "type": "Column", "width": "auto", "spacing": "Small",
                          "items": [
                            {"type": "TextBlock", "text": "${label}", "size": "Small", "isSubtle": true},
                            {"type": "Image", "url": "${bar}", "width": "36px", "height": "3px", "spacing": "None", "altText": ""}
                          ]
                        }
                      ]
                    }
                  ]
                }
              ]
            }
          ]
        }
        """;

    private const string FeaturedTemplate = """
        {
          "type": "AdaptiveCard",
          "version": "1.5",
          "body": [
            {
              "$data": "${agents}",
              "type": "ColumnSet",
              "columns": [
                {
                  "type": "Column", "width": "auto", "verticalContentAlignment": "Center",
                  "items": [
                    {"type": "Image", "url": "${portrait}", "width": "76px", "altText": ""}
                  ]
                },
                {
                  "type": "Column", "width": "stretch", "verticalContentAlignment": "Center",
                  "items": [
                    {"type": "TextBlock", "text": "${name}", "weight": "Bolder", "wrap": true},
                    {"type": "TextBlock", "text": "${status}", "color": "${statusColor}", "size": "Small", "spacing": "None", "wrap": true},
                    {
                      "$when": "${hasUsage}",
                      "type": "ColumnSet", "spacing": "Small",
                      "columns": [
                        {
                          "$data": "${usage}", "type": "Column", "width": "auto", "spacing": "Small",
                          "items": [
                            {"type": "TextBlock", "text": "${label}", "size": "Small", "isSubtle": true},
                            {"type": "Image", "url": "${bar}", "width": "40px", "height": "4px", "spacing": "None", "altText": ""},
                            {
                              "$when": "${resetText != ''}",
                              "type": "TextBlock", "text": "${resetText}", "size": "Small", "isSubtle": true,
                              "spacing": "None", "wrap": true
                            }
                          ]
                        }
                      ]
                    }
                  ]
                }
              ]
            }
          ]
        }
        """;

    private static readonly string SnapshotPath = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "ClaudeBar", "windows-widget.json");

    private readonly WidgetManager manager = WidgetManager.GetDefault();
    private readonly Dictionary<string, WidgetInstance> widgets = new();
    private readonly Dictionary<string, string> portraits = new();
    private readonly Timer timer;
    private readonly bool pt = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "pt";
    private readonly UISettings uiSettings = new();

    public WidgetProvider()
    {
        foreach (var widget in manager.GetWidgetInfos())
            widgets[widget.WidgetContext.Id] = new WidgetInstance(widget.WidgetContext.DefinitionId, null);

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
            widgets[context.Id] = new WidgetInstance(context.DefinitionId, null);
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

            var agents = ReadAgents();
            foreach (var (id, widget) in widgets.ToArray())
            {
                var selected = widget.Definition switch
                {
                    "PetaiClaude" => new[] { agents[0] },
                    "PetaiCodex" => new[] { agents[1] },
                    _ => agents
                };
                var data = JsonSerializer.Serialize(new { agents = selected });
                if (data == widget.Data)
                    continue;

                try
                {
                    manager.UpdateWidget(new WidgetUpdateRequestOptions(id)
                    {
                        Template = selected.Length == 1 ? FeaturedTemplate : Template,
                        Data = data
                    });
                    widgets[id] = widget with { Data = data };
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

    private Agent[] ReadAgents()
    {
        var animations = uiSettings.AnimationsEnabled;
        var light = uiSettings.GetColorValue(UIColorType.Background).R > 127;
        try
        {
            using var stream = new FileStream(SnapshotPath, FileMode.Open, FileAccess.Read,
                FileShare.ReadWrite | FileShare.Delete);
            using var document = JsonDocument.Parse(stream);
            var root = document.RootElement;
            var age = DateTimeOffset.UtcNow.ToUnixTimeSeconds() - root.GetProperty("updated").GetInt64();
            if (age is >= -5 and <= 20)
            {
                return FormatAgents(animations, light, root.GetProperty("claude"), root.GetProperty("codex"));
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException
            or JsonException or KeyNotFoundException or InvalidOperationException or FormatException)
        {
            // A missing, stale or invalid snapshot has the same display state.
        }
        return FormatAgents(animations, light);
    }

    private Agent[] FormatAgents(bool animations, bool light, JsonElement? claude = null, JsonElement? codex = null)
    {
        return
        [
            FormatAgent("claude", "Claude Code", claude, animations, light ? "#a74627" : "#ef9a77", light),
            FormatAgent("codex", "Codex", codex, animations, light ? "#155fa7" : "#64b9ff", light)
        ];
    }

    private Agent FormatAgent(string id, string name, JsonElement? agent, bool animations, string accent, bool light)
    {
        var state = agent?.GetProperty("state").GetString();
        var (status, statusColor, pose) = state switch
        {
            "working" => (pt ? "Trabalhando" : "Working", "Accent", "working"),
            "active" => (pt ? "Atividade recente" : "Recently active", "Accent", "working"),
            "waiting" => (pt ? "Aguardando você" : "Waiting for you", "Warning", "waiting"),
            "done" => (pt ? "Concluído" : "Done", "Good", "done"),
            "error" => (pt ? "Erro" : "Error", "Attention", "waiting"),
            "offline" => (pt ? "Indisponível" : "Unavailable", "Default", "sleep"),
            null => (pt ? "Abra o PETAI" : "Open PETAI", "Default", "sleep"),
            _ => (pt ? "Sem atividade" : "Idle", "Default", "idle")
        };
        var windows = (agent?.GetProperty("usage").GetString() ?? "")
            .Split("  ", StringSplitOptions.RemoveEmptyEntries)
            .Select(value => UsageBar(value, accent, light, ResetText(value.Split(' ', 2)[0], agent)))
            .ToArray();
        return new Agent(name, status, statusColor, Portrait(id, pose, animations), windows.Length > 0, windows);
    }

    private string Portrait(string id, string pose, bool animations)
    {
        var extension = animations ? "gif" : "png";
        var filename = $"{id}-{pose}.{extension}";
        if (!portraits.TryGetValue(filename, out var uri))
        {
            var path = Path.Combine(AppContext.BaseDirectory, "Assets", filename);
            uri = $"data:image/{extension};base64," + Convert.ToBase64String(File.ReadAllBytes(path));
            portraits.Add(filename, uri);
        }
        return uri;
    }

    private string ResetText(string window, JsonElement? agent)
    {
        if (agent is not { } source || !source.TryGetProperty("resets", out var resets)
            || resets.ValueKind != JsonValueKind.Object || !resets.TryGetProperty(window, out var epoch)
            || epoch.ValueKind != JsonValueKind.Number || !epoch.TryGetInt64(out var seconds)
            || seconds <= DateTimeOffset.UtcNow.ToUnixTimeSeconds())
            return "";

        var reset = DateTimeOffset.FromUnixTimeSeconds(seconds).ToLocalTime();
        var culture = CultureInfo.GetCultureInfo(pt ? "pt-BR" : "en-US");
        var time = reset.ToString(reset.Date == DateTime.Today ? "HH:mm" : "ddd HH:mm", culture);
        return pt ? $"Renova {time}" : $"Resets {time}";
    }

    private static Usage UsageBar(string label, string accent, bool light, string resetText)
    {
        var percent = label.Split(' ')[^1].Trim('~', '%');
        int.TryParse(percent, NumberStyles.Integer, CultureInfo.InvariantCulture, out var value);
        var fill = Math.Clamp(value, 0, 100);
        var track = light ? "#d1cbd6" : "#514958";
        var svg = $"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 6"><rect width="100" height="6" fill="{track}"/><rect width="{fill}" height="6" fill="{accent}"/></svg>""";
        return new Usage(label, "data:image/svg+xml;base64," + Convert.ToBase64String(Encoding.UTF8.GetBytes(svg)), resetText);
    }

    private sealed record Agent(string name, string status, string statusColor, string portrait, bool hasUsage, Usage[] usage);
    private sealed record Usage(string label, string bar, string resetText);
    private sealed record WidgetInstance(string Definition, string? Data);
}
