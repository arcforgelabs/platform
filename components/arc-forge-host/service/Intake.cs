using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

sealed record Order(string account_id, string computer_id, long generation,
                    string box_id, string operation_id, string offer_id);
sealed record Enrollment(string account_id, string computer_id, long generation, bool enabled);

static class Intake
{
    internal static readonly JsonSerializerOptions Strict = new()
    {
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        AllowDuplicateProperties = false,
        RespectNullableAnnotations = true,
        RespectRequiredConstructorParameters = true
    };

    public static bool Recoverable(Exception e) =>
        e is IOException or UnauthorizedAccessException or JsonException or InvalidDataException;

    internal static T Read<T>(string path, JsonSerializerOptions options) where T : class
    {
        using var stream = File.OpenRead(path);
        if (stream.Length is < 2 or > 16384) throw new InvalidDataException();
        return JsonSerializer.Deserialize<T>(stream, options) ?? throw new InvalidDataException();
    }

    static bool Id(string text) => Guid.TryParseExact(text, "D", out var id) && id.ToString() == text;
    internal static bool Valid(Order o, string file, Enrollment enrollment) =>
        enrollment.enabled && enrollment.generation > 0 && enrollment.generation == o.generation &&
        enrollment.account_id == o.account_id && enrollment.computer_id == o.computer_id &&
        Regex.IsMatch(o.account_id, @"\Ac[0-9a-hjkmnp-tv-z]{5}\z") &&
        Regex.IsMatch(o.box_id, @"\Ab[0-9a-hjkmnp-tv-z]{5}\z") && o.box_id != "b2ka0z" &&
        Id(o.computer_id) && Id(o.operation_id) && file == o.operation_id + ".json" &&
        o.offer_id is "team" or "team-plus" or "team-max";

    // Only the current enrollment's inbox is visible. Keep previous files
    // for recovery, including work interrupted before staging.
    static string Inbox(string directory, Enrollment e) =>
        Path.Combine(directory, "inbox", $"{e.account_id}-{e.computer_id}-{e.generation}");

    public static bool Scan(string root, CancellationToken cancellation = default)
    {
        var directory = Path.GetFullPath(root);
        var enrollment = Registered(directory);
        if (!enrollment.enabled || enrollment.generation < 1 || !Id(enrollment.computer_id) ||
            !Regex.IsMatch(enrollment.account_id, @"\Ac[0-9a-hjkmnp-tv-z]{5}\z")) return false;
        var staged = Path.Combine(directory, "staged");
        if (!Directory.Exists(staged)) return false;
        bool ok = true;
        var files = Directory.EnumerateFiles(Path.Combine(directory, "inbox"), "*.json");
        var current = Inbox(directory, enrollment);
        if (Directory.Exists(current)) files = files.Concat(Directory.EnumerateFiles(current, "*.json"));
        foreach (var source in files)
        {
            cancellation.ThrowIfCancellationRequested();
            try
            {
                var order = Read<Order>(source, Strict);
                var file = Path.GetFileName(source);
                if (!Valid(order, file, enrollment))
                {
                    // A completed legacy delivery can remain in the flat inbox
                    // after re-enrollment. Never replay it or hide corrupt input.
                    var previous = new Enrollment(order.account_id, order.computer_id, order.generation, true);
                    var oldReceipt = Path.Combine(staged, file);
                    if (Path.GetDirectoryName(source) == Path.Combine(directory, "inbox") &&
                        Valid(order, file, previous) && File.Exists(oldReceipt) &&
                        Read<Order>(oldReceipt, Strict) == order) continue;
                    ok = false;
                    continue;
                }
                if (!Publish(directory, enrollment, order, inbox: false)) ok = false;
            }
            catch (Exception error) when (Recoverable(error)) { ok = false; }
        }
        return ok;
    }

    public static Enrollment Registered(string directory) =>
        Read<Enrollment>(Path.Combine(directory,"enrollment.json"), new(Strict) { UnmappedMemberHandling = JsonUnmappedMemberHandling.Skip });

    internal static bool Publish(string directory, Enrollment enrollment, Order order, bool inbox)
    {
        var file = order.operation_id + ".json";
        if (!Valid(order, file, enrollment) || Registered(directory) != enrollment) return false;
        var target = inbox ? Directory.CreateDirectory(Inbox(directory, enrollment)).FullName
                           : Path.Combine(directory, "staged");
        var receipt = Path.Combine(target, file);
        if (File.Exists(receipt))
        {
            return Read<Order>(receipt, Strict) == order;
        }
        var temp = Path.Combine(target, Guid.NewGuid().ToString() + ".tmp");
        var stream = File.Open(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        try
        {
            using (stream)
            {
                JsonSerializer.Serialize(stream, order, Strict);
                stream.Flush(true);
            }
            if (Registered(directory) != enrollment) return false;
            File.Move(temp, receipt, overwrite: false);
        }
        finally { File.Delete(temp); }
        return true;
    }
}
