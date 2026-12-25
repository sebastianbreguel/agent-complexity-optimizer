void walk_own_items(const std::vector<Order>& orders, const std::vector<User>& users) {
  for (const auto& order : orders) {
    for (const auto& item : order.items) {
      use(item);
    }
    for (const auto& [key, value] : order.labels) {
      use(key, value);
    }
    for (size_t i = 0; i < order.items.size(); i++) {
      use(order.items[i]);
    }
    for (const auto& user : users) {  // expect: nested-loop
      use(user);
    }
  }
}

void pairs(const std::vector<int>& xs)
{
  for (size_t i = 0; i < xs.size(); i++)
  {
    for (size_t j = i + 1; j < xs.size(); j++)  // expect: nested-loop
    {
      use(xs[i], xs[j]);
    }
  }
}

void lookups(const std::vector<Order>& orders, const std::map<int, User>& by_id, const std::vector<int>& blocked) {
  for (const auto& order : orders) {
    auto user = by_id.find(order.user_id);
    if (std::find(blocked.begin(), blocked.end(), order.id) != blocked.end()) {  // expect: membership-in-loop
      use(user);
    }
  }
}

void drain(std::vector<int>& queue) {
  while (!queue.empty()) {
    queue.erase(queue.begin());  // expect: list-shift-in-loop
  }
}

void typedElement(const std::vector<std::string>& xs, std::vector<int>& ys) {
    for (const std::string& x : xs) {
        for (auto& y : std::as_const(ys)) { // expect: nested-loop
            use(x, y);
        }
    }
}
