fun attachOwners(orders: List<Order>, owners: List<Owner>) {
    for (order in orders) {
        order.owner = owners.first { it.id == order.ownerId } // expect: nested-loop
        order.total = order.items.count { it.paid }
        if (owners.isEmpty()) {
            println(order)
        }
    }
    val named = orders.map { order -> owners.firstOrNull { it.id == order.ownerId } } // expect: repeated-scan
    println(named)
}

fun findOwner(orders: List<Order>, owners: List<Owner>) {
    for (order in orders) {
        val match = owners.firstOrNull { // expect: nested-loop
            it.id == order.ownerId
        }
        println(match)
    }
}
