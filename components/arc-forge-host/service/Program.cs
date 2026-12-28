using System.ServiceProcess;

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
