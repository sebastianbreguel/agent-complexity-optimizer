match_users <- function(orders, users) {
  for (order in orders) {
    for (item in order$items) {
      print(item)
    }
    for (user in users) { # expect: nested-loop
      print(user)
    }
  }
}

collect_totals <- function(orders) {
  totals <- c()
  for (order in orders) {
    totals <- c(totals, order$total) # expect: quadratic-accumulation
  }
  totals
}
