using System.Net;
using System.Net.Http.Json;
using System.Text.Json;

var dir = Directory.CreateTempSubdirectory("host-test-").FullName;
try
{
    var inbox = Directory.CreateDirectory(Path.Combine(dir, "inbox"));
    var staged = Directory.CreateDirectory(Path.Combine(dir, "staged"));
    var computerId = Guid.NewGuid().ToString();
    const string account = "c00001";
    var local = new Enrollment(account, computerId, 1, true);
    var file = Path.Combine(dir, "enrollment.json");
    File.WriteAllText(file, JsonSerializer.Serialize(local));
    var connected = new { state = "connected", account, computerId, generation = 1 };
    var order = new Order(account, computerId, 1, "b00001", Guid.NewGuid().ToString(), "team");
    var queue = new Queue<(string path, object result)>();
    async Task<HostRelay.Pending?> Run()
    {
        using var client = new HttpClient(new Script(queue, order)) { BaseAddress = new Uri("https://host.invalid") };
        return await new HostRelay(client).Exchange(dir, default);
    }
    async Task Reject<T>() where T : Exception
    {
        try { await Run(); }
        catch (T) { return; }
        throw new Exception("Unexpected success");
    }
    var pending = new { state = "pending", account, computerId, generation = 1, label = "Office", code = "deadbeef",
        expiresAt = DateTimeOffset.UtcNow.AddMinutes(5).ToUnixTimeMilliseconds() };
    queue.Enqueue(("sign-in", pending with { generation = 2 }));
    await Reject<InvalidDataException>();
    queue.Enqueue(("sign-in", pending with { computerId = Guid.NewGuid().ToString() }));
    await Reject<InvalidDataException>();
    queue.Enqueue(("sign-in", pending));
    if ((await Run())?.code != "deadbeef") throw new Exception();
    queue.Enqueue(("sign-in", HttpStatusCode.Forbidden));
    await Reject<HttpRequestException>();
    queue.Enqueue(("sign-in", connected));
    queue.Enqueue(("poll", new { order = order with { generation = 2 } }));
    await Reject<InvalidDataException>();
    if (staged.GetFiles().Length != 0) throw new Exception();
    for (int retry = 0; retry < 2; retry++)
    {
        queue.Enqueue(("sign-in", connected));
        queue.Enqueue(("poll", new { order }));
        await Run();
        if (staged.GetFiles().Length != 0 ||
            Intake.Read<Order>(inbox.GetFiles("*.json", SearchOption.AllDirectories).Single().FullName, Intake.Strict) != order) throw new Exception();
    }
    if (!Intake.Scan(dir)) throw new Exception();
    var legacy = Path.Combine(inbox.FullName, order.operation_id + ".json");
    File.Copy(staged.GetFiles().Single().FullName, legacy);
    File.WriteAllText(file, JsonSerializer.Serialize(local with { generation = 2 }));
    if (!Intake.Scan(dir) || staged.GetFiles().Length != 1) throw new Exception();
    var current = Directory.CreateDirectory(Path.Combine(inbox.FullName, $"{account}-{computerId}-2"));
    var misplaced = Path.Combine(current.FullName, Path.GetFileName(legacy));
    File.Copy(legacy, misplaced);
    if (Intake.Scan(dir)) throw new Exception("Stale scoped order accepted");
    File.Delete(misplaced);
    File.Delete(legacy);
    File.WriteAllText(file, JsonSerializer.Serialize(local));
    // Model an existing receipt created by the previous relay without an inbox copy.
    File.Delete(inbox.GetFiles("*.json", SearchOption.AllDirectories).Single().FullName);
    queue.Enqueue(("sign-in", connected));
    queue.Enqueue(("poll", new { order = order with { box_id = "b00002" } }));
    await Reject<InvalidDataException>();
    if (inbox.GetFiles("*.json", SearchOption.AllDirectories).Length != 0) throw new Exception();
    foreach (var offline in new[] { true, false })
    {
        queue.Enqueue(("sign-in", connected));
        queue.Enqueue(("poll", new { order }));
        queue.Enqueue(("staged", offline ? new HttpRequestException() : new { ok = true }));
        if (offline) await Reject<HttpRequestException>();
        else await Run();
        if (Intake.Read<Order>(staged.GetFiles().Single().FullName, Intake.Strict) != order) throw new Exception();
    }
    File.WriteAllText(file, JsonSerializer.Serialize(local with { enabled = false }));
    await Reject<InvalidDataException>();
    if (queue.Count != 0) throw new Exception();
    Console.WriteLine("PASS confirmation, denial, stale delivery, offline replay and local disable");
}
finally { Directory.Delete(dir, true); }

sealed class Script(Queue<(string path, object result)> queue, Order expected) : HttpMessageHandler
{
    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        var (path, result) = queue.Dequeue();
        if (request.Method != HttpMethod.Post || request.RequestUri?.AbsolutePath != "/host/" + path)
            throw new Exception("Unexpected request");
        if (path == "staged" && await request.Content!.ReadFromJsonAsync<Order>(Intake.Strict, token) != expected)
            throw new Exception("Wrong receipt");
        if (result is Exception error) throw error;
        if (result is HttpStatusCode status) return new(status);
        return new(HttpStatusCode.OK) { Content = JsonContent.Create(result) };
    }
}
