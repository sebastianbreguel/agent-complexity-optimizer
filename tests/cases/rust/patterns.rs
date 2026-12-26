static ID: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^id-\d+$").unwrap());

fn normalize(name: &str) -> String {
    let separators = Regex::new(r"[-_.]+").unwrap(); // expect: regex-compile-per-call
    separators.replace_all(name, "-").to_string()
}

fn version(text: &str) -> bool {
    static VERSION: OnceLock<Regex> = OnceLock::new();
    VERSION.get_or_init(|| Regex::new(r"v\d+").unwrap()).is_match(text)
}

fn date(text: &str) -> bool {
    static DATE: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"\d{4}").unwrap()
    });
    DATE.is_match(text)
}

fn id() -> &'static Regex {
    INIT.call_once(|| {
        unsafe { ID = Some(Regex::new("id-[0-9]+").unwrap()) };
    });
    unsafe { ID.as_ref().unwrap() }
}

fn cells(text: &str, rows: &[Row]) {
    for part in text.split('\u{1f}') {
        for row in rows { // expect: nested-loop
            println!("{part}{row}");
        }
    }
}

fn announce(channel: &Channel, text: &str) {
    channel.send_once(Regex::new(r"\w+").unwrap().find(text)); // expect: regex-compile-per-call
}

fn under_root(paths: &[Path]) {
    for path in paths {
        let found = search(r"C:\", Regex::new(r"\w+").unwrap(), path); // expect: regex-compile-in-loop
        println!("{found}");
    }
}

fn user_pattern(pattern: &str) -> Regex {
    Regex::new(pattern).unwrap()
}

impl Parser {
    fn new() -> Self {
        let word = Regex::new(r"\w+").unwrap();
        Self { word }
    }
}
