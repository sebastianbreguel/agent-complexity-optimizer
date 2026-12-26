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
