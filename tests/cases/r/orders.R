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

rounds <- function(orders) {
  for (order in orders) {
    for (side in 1:3) {
      print(side)
    }
  }
}
