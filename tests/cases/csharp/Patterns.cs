public class Patterns
{
    private static readonly Regex Id = new Regex(@"^id-\d+$");

    private static readonly List<TaxId> TaxIds = new()
    {
        new TaxId()
        {
            Pattern = new Regex("^[0-9]{8}$"),
        },
    };

    private readonly Regex _date;

    public Patterns()
    {
        _date = new Regex(@"\d{4}");
    }

    public bool IsEmail(string text)
    {
        var email = new Regex("[^@]+@[^@]+", RegexOptions.Compiled); // expect: regex-compile-per-call
        return email.IsMatch(text);
    }

    public bool HasToken(string token, string text)
    {
        return new Regex($@"\b{token}\b").IsMatch(text);
    }

    public bool IsVersion(string text)
    {
        return Regex.IsMatch(text, @"v\d+");
    }
}
