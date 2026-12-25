object Orders {
  def matchUsers(orders: List[Order], users: List[User]): Unit = {
    for (order <- orders) {
      for (item <- order.items) {
        println(item)
      }
      for (user <- users) { // expect: nested-loop
        println(user)
      }
    }
  }
}
