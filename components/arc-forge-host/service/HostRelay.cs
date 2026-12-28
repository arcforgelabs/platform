using System.Net.Http.Json;
using System.Text.Json;

// Only the release broker can supply the authenticated, non-redirecting
// transport. No device credentials or Console cookies belong in enrollment.
sealed class HostRelay(HttpClient client)
{
    internal sealed record Pending(string state, string account, string computerId, long generation, string label, string code, long expiresAt);
    sealed record Connected(string state, string account, string computerId, long generation);
    sealed record Delivery(Order? order);
    sealed record Receipt(bool ok);

    async Task<JsonElement> Send(string path, Order? order, CancellationToken token)
    {
        if (client.BaseAddress?.Scheme != Uri.UriSchemeHttps) throw new InvalidOperationException();
        using var request = new HttpRequestMessage(HttpMethod.Post, path);
        if (order != null) request.Content = JsonContent.Create(order, options: Intake.Strict);
        using var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, token);
        response.EnsureSuccessStatusCode();
        await response.Content.LoadIntoBufferAsync(16384, token);
        return await response.Content.ReadFromJsonAsync<JsonElement>(Intake.Strict, token);
    }

    // One cycle per enrollment. The durable server queue replays unacknowledged
    // work, including after a crash between the local rename and the POST.
    internal async Task<Pending?> Exchange(string directory, CancellationToken token)
    {
        var local = Intake.Registered(directory);
        if (!local.enabled) throw new InvalidDataException();
        var reply = await Send("/host/sign-in", null, token);
        if (Intake.Registered(directory) != local) throw new InvalidDataException();
        if (reply.GetProperty("state").GetString() == "pending")
        {
            var pending = reply.Deserialize<Pending>(Intake.Strict) ?? throw new InvalidDataException();
            if (pending.computerId != local.computer_id || pending.generation != local.generation ||
                pending.account != local.account_id || pending.expiresAt <= DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()
                || !System.Text.RegularExpressions.Regex.IsMatch(pending.code, @"\A[0-9a-f]{8}\z"))
                throw new InvalidDataException();
            return pending;
        }
        var device = reply.Deserialize<Connected>(Intake.Strict) ?? throw new InvalidDataException();
        if (device.state != "connected" || device.account != local.account_id ||
            device.computerId != local.computer_id || device.generation != local.generation)
            throw new InvalidDataException();
        var poll = await Send("/host/poll", null, token);
        var delivery = poll.Deserialize<Delivery>(Intake.Strict) ?? throw new InvalidDataException();
        if (delivery.order is not Order order) return null;
        token.ThrowIfCancellationRequested();
        // The Windows service owns staged/. A successful inbox write alone
        // cannot acknowledge delivery, even after a process restart.
        if (!Intake.Valid(order, order.operation_id + ".json", local)) throw new InvalidDataException();
        var receipt = Path.Combine(directory, "staged", order.operation_id + ".json");
        if (!File.Exists(receipt))
        {
            if (!Intake.Publish(directory, local, order, inbox: true)) throw new InvalidDataException();
            return null;
        }
        if (Intake.Read<Order>(receipt, Intake.Strict) != order || Intake.Registered(directory) != local)
            throw new InvalidDataException();
        var ack = await Send("/host/staged", order, token);
        if (ack.Deserialize<Receipt>(Intake.Strict)?.ok != true) throw new InvalidDataException();
        return null;
    }
}
