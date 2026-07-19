using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace KeyLoger;

/// <summary>
/// Loads and mutates a ComfyUI workflow, submits it to ComfyUI, waits for completion,
/// and returns the generated video location. The node matching is intentionally
/// heuristic so existing Wan 2.2 workflow JSON can keep its current node ids.
/// </summary>
public sealed class WorkflowEngine
{
    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web)
    {
        WriteIndented = true
    };

    private readonly HttpClient _httpClient;
    private readonly Uri _comfyUiBaseUri;
    private JsonObject? _workflow;

    public WorkflowEngine(string comfyUiBaseUrl = "http://127.0.0.1:8188", HttpClient? httpClient = null)
    {
        _comfyUiBaseUri = new Uri(comfyUiBaseUrl.TrimEnd('/') + "/");
        _httpClient = httpClient ?? new HttpClient { BaseAddress = _comfyUiBaseUri };
        if (_httpClient.BaseAddress is null)
        {
            _httpClient.BaseAddress = _comfyUiBaseUri;
        }
    }

    public async Task LoadWorkflowJsonAsync(string workflowPath, CancellationToken cancellationToken = default)
    {
        await using var stream = File.OpenRead(workflowPath);
        _workflow = await JsonNode.ParseAsync(stream, cancellationToken: cancellationToken).ConfigureAwait(false) as JsonObject
            ?? throw new InvalidOperationException("Workflow JSON root must be an object.");
    }

    public void LoadWorkflowJson(string workflowJson)
    {
        _workflow = JsonNode.Parse(workflowJson) as JsonObject
            ?? throw new InvalidOperationException("Workflow JSON root must be an object.");
    }

    public void SetPrompt(string prompt) => SetTextInput(prompt, positive: true);

    public void SetNegativePrompt(string negativePrompt) => SetTextInput(negativePrompt, positive: false);

    public void SetInputImage(string imagePathOrName)
    {
        var node = FindFirstNode(
            n => ClassTypeContains(n, "LoadImage") || HasInput(n, "image") || HasInput(n, "input_image"),
            "input image");

        SetFirstExistingInput(node, imagePathOrName, "image", "input_image", "filename");
    }

    public void SetDuration(int frameCount)
    {
        if (frameCount <= 0) throw new ArgumentOutOfRangeException(nameof(frameCount), "Duration/frame count must be positive.");

        foreach (var node in Nodes().Where(n => HasAnyInput(n, "length", "frame_count", "num_frames", "video_frames", "duration")))
        {
            SetFirstExistingInput(node, frameCount, "length", "frame_count", "num_frames", "video_frames", "duration");
        }
    }

    public void SetFps(int fps)
    {
        if (fps <= 0) throw new ArgumentOutOfRangeException(nameof(fps), "FPS must be positive.");

        foreach (var node in Nodes().Where(n => HasAnyInput(n, "fps", "frame_rate")))
        {
            SetFirstExistingInput(node, fps, "fps", "frame_rate");
        }
    }

    public void EnableFourStepMode()
    {
        foreach (var node in Nodes().Where(n => HasAnyInput(n, "steps", "sample_steps")))
        {
            SetFirstExistingInput(node, 4, "steps", "sample_steps");
        }

        foreach (var node in Nodes().Where(n => HasAnyInput(n, "scheduler", "sampler_name")))
        {
            var inputs = Inputs(node);
            if (inputs?["scheduler"] is not null)
            {
                inputs["scheduler"] = "sgm_uniform";
            }
        }
    }

    public void SetCfg(double cfg)
    {
        if (cfg < 0) throw new ArgumentOutOfRangeException(nameof(cfg), "CFG must be zero or greater.");

        foreach (var node in Nodes().Where(n => HasAnyInput(n, "cfg", "cfg_scale", "guidance_scale")))
        {
            SetFirstExistingInput(node, cfg, "cfg", "cfg_scale", "guidance_scale");
        }
    }

    public async Task<string> SubmitAndWaitAsync(TimeSpan? pollInterval = null, CancellationToken cancellationToken = default)
    {
        var workflow = RequireWorkflow();
        var clientId = Guid.NewGuid().ToString("N");
        var response = await _httpClient.PostAsJsonAsync("prompt", new { prompt = workflow, client_id = clientId }, JsonOptions, cancellationToken)
            .ConfigureAwait(false);
        response.EnsureSuccessStatusCode();

        var submit = await response.Content.ReadFromJsonAsync<PromptResponse>(JsonOptions, cancellationToken).ConfigureAwait(false)
            ?? throw new InvalidOperationException("ComfyUI returned an empty prompt response.");

        var history = await WaitForHistoryAsync(submit.PromptId, pollInterval ?? TimeSpan.FromSeconds(1), cancellationToken).ConfigureAwait(false);
        return ExtractVideoPath(history, submit.PromptId);
    }

    private async Task<JsonObject> WaitForHistoryAsync(string promptId, TimeSpan pollInterval, CancellationToken cancellationToken)
    {
        while (true)
        {
            var history = await _httpClient.GetFromJsonAsync<JsonObject>($"history/{promptId}", JsonOptions, cancellationToken).ConfigureAwait(false);
            if (history?[promptId] is JsonObject promptHistory)
            {
                return promptHistory;
            }

            await Task.Delay(pollInterval, cancellationToken).ConfigureAwait(false);
        }
    }

    private string ExtractVideoPath(JsonObject promptHistory, string promptId)
    {
        if (promptHistory["outputs"] is not JsonObject outputs)
        {
            throw new InvalidOperationException($"Prompt {promptId} completed without outputs.");
        }

        foreach (var outputNode in outputs.Select(p => p.Value).OfType<JsonObject>())
        {
            foreach (var key in new[] { "videos", "gifs", "animated", "images" })
            {
                if (outputNode[key] is not JsonArray files) continue;

                var file = files.OfType<JsonObject>().FirstOrDefault();
                var fileName = file?["filename"]?.GetValue<string>();
                if (string.IsNullOrWhiteSpace(fileName)) continue;

                var subfolder = file?["subfolder"]?.GetValue<string>();
                var type = file?["type"]?.GetValue<string>() ?? "output";
                return BuildViewUri(fileName, subfolder, type);
            }
        }

        throw new InvalidOperationException($"Prompt {promptId} completed but no generated video file was found.");
    }

    private string BuildViewUri(string filename, string? subfolder, string type)
    {
        var query = $"view?filename={Uri.EscapeDataString(filename)}&type={Uri.EscapeDataString(type)}";
        if (!string.IsNullOrWhiteSpace(subfolder))
        {
            query += $"&subfolder={Uri.EscapeDataString(subfolder)}";
        }

        return new Uri(_comfyUiBaseUri, query).ToString();
    }

    private void SetTextInput(string text, bool positive)
    {
        var node = FindFirstNode(n =>
        {
            var classType = ClassType(n);
            var title = MetaTitle(n);
            var combined = $"{classType} {title}".ToLowerInvariant();
            return HasInput(n, "text") && (positive
                ? !combined.Contains("negative")
                : combined.Contains("negative"));
        }, positive ? "positive prompt" : "negative prompt");

        SetFirstExistingInput(node, text, "text", "prompt", "positive", "negative");
    }

    private JsonObject FindFirstNode(Func<JsonObject, bool> predicate, string settingName) =>
        Nodes().FirstOrDefault(predicate) ?? throw new InvalidOperationException($"Unable to find a workflow node for {settingName}.");

    private IEnumerable<JsonObject> Nodes() => RequireWorkflow().Select(p => p.Value).OfType<JsonObject>();

    private JsonObject RequireWorkflow() => _workflow ?? throw new InvalidOperationException("Load a workflow before modifying or submitting it.");

    private static JsonObject? Inputs(JsonObject node) => node["inputs"] as JsonObject;

    private static string ClassType(JsonObject node) => node["class_type"]?.GetValue<string>() ?? string.Empty;

    private static string MetaTitle(JsonObject node) => node["_meta"]?["title"]?.GetValue<string>() ?? string.Empty;

    private static bool ClassTypeContains(JsonObject node, string value) => ClassType(node).Contains(value, StringComparison.OrdinalIgnoreCase);

    private static bool HasInput(JsonObject node, string inputName) => Inputs(node)?.ContainsKey(inputName) == true;

    private static bool HasAnyInput(JsonObject node, params string[] inputNames) => inputNames.Any(inputName => HasInput(node, inputName));

    private static void SetFirstExistingInput(JsonObject node, object? value, params string[] inputNames)
    {
        var inputs = Inputs(node) ?? throw new InvalidOperationException("Workflow node has no inputs object.");
        var inputName = inputNames.FirstOrDefault(inputs.ContainsKey) ?? inputNames[0];
        inputs[inputName] = JsonValue.Create(value);
    }

    private sealed class PromptResponse
    {
        [JsonPropertyName("prompt_id")]
        public string PromptId { get; init; } = string.Empty;
    }
}
