func compare(orders: [Order], users: [User]) {
    for order in orders {
        if order.index < users.count {
            print(order)
        }
    }
}
