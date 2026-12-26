suspend fun normalize(rows: List<Row>, values: List<Double>) {
    Thread.sleep(100) // expect: blocking-call-in-async
    delay(100)
    for (row in rows) {
        row.share = row.value / values.max() // expect: invariant-work-in-loop
        row.top = row.values.max()
        val format = SimpleDateFormat("yyyy-MM-dd") // expect: construct-in-loop
        println(format.format(row.date))
    }
    if (rows.filter { it.active }.isNotEmpty()) { // expect: full-scan-for-first
        println(rows.filter { it.active }.size)
    }
}

fun fib(n: Int): Int = if (n < 2) n else fib(n - 1) + fib(n - 2) // expect: exponential-recursion

fun remembered(n: Int, memo: MutableMap<Int, Int>): Int {
    if (n < 2) return n
    return memo.getOrPut(n) { remembered(n - 1, memo) + remembered(n - 2, memo) }
}

fun firstReady(rows: List<Row>): Row {
    return rows.asSequence()
        .filter { it.ready }
        .first()
}

fun lastReady(rows: List<Row>): Row? {
    return rows.asSequence().filter { it.ready }.lastOrNull()
}

suspend fun ready(state: Flow<State>): State {
    return state
        .filter { it.ready }
        .first()
}

fun anyReady(rows: List<Row>): Row {
    return rows.asSequence()
        .filter { it.ready }.first()
}

fun firstOpen(users: List<User>): List<Order> {
    return users
        .map { user -> user.orders.filter { it.open }.first() } // expect: full-scan-for-first
}

fun firstTrimmed(state: Flow<Row>): Row {
    return state.map { row -> row
        .trimmed() }.filter { it.ready }.first()
}
