public class NearMisses
{
    public void Clients(List<Url> urls, int total)
    {
        var client = new HttpClient();
        var text = "";
        text += client.Name;
        while (total > 0)
        {
            total--;
        }
        foreach (var url in urls)
        {
            Use(url, client);

            // the braces above stand alone on their line
            {
                Use(url, text);
            }
        }
        do
        {
            foreach (var url in urls) // expect: nested-loop
            {
                Use(url, client);
            }
        } while (total > 0);
    }
}
