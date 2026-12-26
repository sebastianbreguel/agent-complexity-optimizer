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

fn first_columns(rows: &[Row]) -> Vec<String> {
    let columns: Vec<String> = match rows.first() {
        Some(row) => row.columns().map(String::from).collect(),
        None => vec![],
    };
    columns
}
