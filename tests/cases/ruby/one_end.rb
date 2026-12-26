def smallest(ids, limit)
  ids.uniq.sort.first(limit) # expect: full-sort-for-top-k
end

def latest(ids)
  ids.sort.last # expect: full-sort-for-top-k
end

def best(posts, limit)
  posts.sort_by(&:score).reverse.first(limit) # expect: full-sort-for-top-k
end

def ordered(ids)
  ids.sort.reverse
end

def previous(revisions, current)
  revisions.select { |revision| revision.number < current }.last # expect: full-scan-for-first
end

def first_open(orders)
  orders
    .select { |order| order.open? }
    .first # expect: full-scan-for-first
end

def last_two(orders)
  orders.select { |order| order.open? }.last(2)
end
