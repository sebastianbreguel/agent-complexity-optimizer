using System.Linq;

class AsyncService
{
    public async Task<string> Load(List<User> users, List<string> urls)
    {
        Thread.Sleep(100); // expect: blocking-call-in-async
        var text = client.GetStringAsync("x").GetAwaiter().GetResult(); // expect: blocking-call-in-async
        if (users.Where(u => u.Active).Count() > 0) // expect: full-scan-for-first
        {
            await Task.Delay(100);
        }
        foreach (var url in urls)
        {
            var http = new HttpClient(); // expect: construct-in-loop
            Use(http, url);
        }
        return text;
    }

    public void Pause()
    {
        Thread.Sleep(100);
    }
}
