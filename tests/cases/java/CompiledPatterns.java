class CompiledPatterns {
    private static final Pattern ID = Pattern.compile("^id-\\d+$");
    private final Pattern date;

    CompiledPatterns() {
        this.date = Pattern.compile("\\d{4}");
    }

    boolean isId(String text) {
        return ID.matcher(text).matches();
    }

    boolean isEmail(String text) {
        return Pattern.compile("[^@]+@[^@]+").matcher(text).matches(); // expect: regex-compile-per-call
    }

    String slug(String title) {
        return title.replaceAll("[^a-z]+", "-"); // expect: regex-compile-per-call
    }

    String cleaned(String name) {
        return name.trim()
            .replaceAll("[^a-z]+", "-"); // expect: regex-compile-per-call
    }

    boolean matches(String pattern, String text) {
        return Pattern.compile(pattern).matcher(text).matches();
    }
}
