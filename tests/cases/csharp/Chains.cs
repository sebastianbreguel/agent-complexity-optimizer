class Chains {
    public static List<int> Values(List<Row> rows)
    {
        var values = rows.Select<Row, int?>(row =>
        {
            return row.Value;
        }).Where(value => value is not null).Select(value => value!.Value).ToList();
        return values;
    }
}
