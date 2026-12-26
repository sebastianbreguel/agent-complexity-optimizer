private val WORD = Regex("\\w+")

class Patterns {
    private val date = Regex("\\d{4}")
    private val version by lazy { Regex("v\\d+") }

    fun slug(title: String): String {
        return title.replace(Regex("[^a-z]+"), "-") // expect: regex-compile-per-call
    }

    fun isId(text: String): Boolean {
        val id = "^id-\\d+$".toRegex() // expect: regex-compile-per-call
        return id.matches(text)
    }

    fun words(text: String): List<String> {
        val lazyPattern = Regex("a+?") // expect: regex-compile-per-call
        return lazyPattern.findAll(text).map { it.value }.toList()
    }

    fun isWord(text: String): Boolean {
        return Pattern.compile("\\w+").matcher(text).matches() // expect: regex-compile-per-call
    }

    fun withoutPrefix(names: List<String>): List<String> {
        val short = mutableListOf<String>()
        for (name in names) {
            short.add(name.replaceFirst("app.", "")) // plain text, not a pattern
        }
        return short
    }

    fun startsWith(word: String, text: String): Boolean {
        return Pattern.compile("^$word").matcher(text).find()
    }

    fun hasToken(token: String, text: String): Boolean {
        return Regex("\\b$token\\b").containsMatchIn(text)
    }

    fun hasField(field: Field, text: String): Boolean {
        return Regex("\\b${field.name}\\b").containsMatchIn(text)
    }
}

class Linter(rules: List<Rule>) : AutoCloseable {
    companion object {
        private val VALUES_FILE = Regex("/res/values/.*\\.xml$")
    }
}
