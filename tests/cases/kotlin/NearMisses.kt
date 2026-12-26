fun ranges(rows: List<Row>, words: List<String>) {
    for (row in rows) {
        for (side in 0..3) {
            println(side)
        }
        for (side in listOf("left", "right")) {
            println(side)
        }
        words.forEach { println(row.name + it) } // expect: nested-loop
    }
}
