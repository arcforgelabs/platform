using System.ServiceProcess;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

// The service stages data only. The release broker owns the protected inbox
// and enrollment, and must reauthorize the operation before any allocation.
if (args is ["check", var directory])
{
    try { return Intake.Scan(directory) ? 0 : 2; }
    catch (Exception error) when (Intake.Recoverable(error)) { return 2; }
}
if (args.Length != 0 || Environment.UserInteractive) return 64;
ServiceBase.Run(new HostService());
return 0;

sealed class HostService : ServiceBase
{
    readonly CancellationTokenSource stop = new();
    Task? loop;
    public HostService()
    {
        ServiceName = "ArcForgeHost";
        AutoLog = false;
    }
    protected override void OnStart(string[] args)
    {
        var root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "Arc Forge Host");
        loop = Task.Run(async () =>
        {
            while (!stop.IsCancellationRequested)
            {
                try { Intake.Scan(root, stop.Token); }
                catch (Exception error) when (Intake.Recoverable(error)) { /* Retry after storage reconnects. */ }
                await Task.Delay(TimeSpan.FromSeconds(10), stop.Token);
            }
        });
    }
    protected override void OnStop()
    {
        stop.Cancel();
        try { loop?.GetAwaiter().GetResult(); }
        catch (OperationCanceledException) { }
    }
}

sealed record Order(string account_id, string computer_id, long generation,
                    string box_id, string operation_id, string offer_id);
sealed record Enrollment(string account_id, string computer_id, long generation, bool enabled);

static class Intake
{
    static readonly JsonSerializerOptions Strict = new()
    {
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        AllowDuplicateProperties = false,
        RespectNullableAnnotations = true,
        RespectRequiredConstructorParameters = true
    };

    public static bool Recoverable(Exception e) =>
        e is IOException or UnauthorizedAccessException or JsonException or InvalidDataException;

    static T Read<T>(string path, JsonSerializerOptions options) where T : class
    {
        using var stream = File.OpenRead(path);
        if (stream.Length is < 2 or > 16384) throw new InvalidDataException();
        return JsonSerializer.Deserialize<T>(stream, options) ?? throw new InvalidDataException();
    }

    static bool Id(string text) => Guid.TryParseExact(text, "D", out var id) && id.ToString() == text;
    static bool Valid(Order o, string file, Enrollment enrollment) =>
        enrollment.enabled && enrollment.generation > 0 && enrollment.generation == o.generation &&
        enrollment.account_id == o.account_id && enrollment.computer_id == o.computer_id &&
        Regex.IsMatch(o.account_id, @"\Ac[0-9a-hjkmnp-tv-z]{5}\z") &&
        Regex.IsMatch(o.box_id, @"\Ab[0-9a-hjkmnp-tv-z]{5}\z") && o.box_id != "b2ka0z" &&
        Id(o.computer_id) && Id(o.operation_id) && file == o.operation_id + ".json" &&
        o.offer_id is "team" or "team-plus" or "team-max";

    public static bool Scan(string root, CancellationToken cancellation = default)
    {
        var directory = Path.GetFullPath(root);
        var registration = Path.Combine(directory, "enrollment.json");
        var options = new JsonSerializerOptions(Strict) { UnmappedMemberHandling = JsonUnmappedMemberHandling.Skip };
        var enrollment = Read<Enrollment>(registration, options);
        if (!enrollment.enabled || enrollment.generation < 1 || !Id(enrollment.computer_id) ||
            !Regex.IsMatch(enrollment.account_id, @"\Ac[0-9a-hjkmnp-tv-z]{5}\z")) return false;
        var staged = Path.Combine(directory, "staged");
        if (!Directory.Exists(staged)) return false;
        bool ok = true;
        foreach (var source in Directory.EnumerateFiles(Path.Combine(directory, "inbox"), "*.json"))
        {
            cancellation.ThrowIfCancellationRequested();
            try
            {
                var order = Read<Order>(source, Strict);
                var file = Path.GetFileName(source);
                if (!Valid(order, file, enrollment)) { ok = false; continue; }
                var receipt = Path.Combine(staged, file);
                if (File.Exists(receipt))
                {
                    if (Read<Order>(receipt, Strict) != order) ok = false;
                    continue;
                }
                var temp = Path.Combine(staged, Guid.NewGuid().ToString() + ".tmp");
                var stream = File.Open(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None);
                try
                {
                    using (stream)
                    {
                        JsonSerializer.Serialize(stream, order, Strict);
                        stream.Flush(true);
                    }
                    if (Read<Enrollment>(registration, options) != enrollment) return false;
                    File.Move(temp, receipt, overwrite: false);
                }
                finally { File.Delete(temp); }
            }
            catch (Exception error) when (Recoverable(error)) { ok = false; }
        }
        return ok;
    }
}
