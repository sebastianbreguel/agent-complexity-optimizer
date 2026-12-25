fn own_data(orders: &[Order], users: &[User]) {
    for order in orders {
        for (key, value) in &order.labels {
            print(key, value);
        }
        for user in users.iter() { // expect: nested-loop
            print(user);
        }
    }
}
