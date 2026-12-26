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

fn user_pattern(pattern: &str) -> Regex {
    Regex::new(pattern).unwrap()
}

impl Parser {
    fn new() -> Self {
        let word = Regex::new(r"\w+").unwrap();
        Self { word }
    }
}
