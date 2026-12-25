def load(rows, db)
  rows.each() { |row| db.query(row) } # expect: io-or-query-in-loop
end

def totals(rows, db)
  rows.each_with_object({}) { |row, seen| db.query(row) } # expect: io-or-query-in-loop
end

def pairs(users, orders)
  users.each() { |user| orders.select { |order| order.user_id == user.id } } # expect: repeated-scan
end
