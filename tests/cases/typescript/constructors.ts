export function prices(rows: Row[], locale: string, options: Options) {
  const format = new Intl.NumberFormat(locale);
  return rows.map((row) => {
    const formatter = new Intl.NumberFormat(locale, options); // expect: construct-in-loop
    const label = row.price.toLocaleString('en-US'); // expect: construct-in-loop
    return [formatter.format(row.price), label, format.format(row.price), String(row.price)];
  });
}

export function otherVariable(rows: Row[], $row: string) {
  return rows.map((row) => new Intl.NumberFormat($row).format(row.price)); // expect: construct-in-loop
}

export function perLocale(locales: string[], names: string[], locale: string) {
  names.sort((a, b) => a.localeCompare(b, locale)); // expect: construct-in-loop
  names.sort((a, b) => a.localeCompare(b));
  return locales.map((each) => new Intl.NumberFormat(each));
}

export function formatted(rows: Row[]) {
  return rows.map((row) => {
    const format = new Intl.NumberFormat('en', { // expect: construct-in-loop
      style: 'currency', // same for every row
    });
    return format.format(row.price);
  });
}
