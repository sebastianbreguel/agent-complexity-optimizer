func matchUsers(orders: [Order], users: [User], blocked: [Int]) {
    for order in orders {
        for item in order.items {
            print(item)
        }
        for user in users { // expect: nested-loop
            print(user)
        }
        if blocked.contains(order.id) { // expect: membership-in-loop
            print(order)
        }
    }
}

func drain(queue: inout [Order]) {
    while !queue.isEmpty {
        print(queue.removeFirst()) // expect: list-shift-in-loop
    }
}
