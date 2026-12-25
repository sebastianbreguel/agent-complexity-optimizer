def load(rows, db)
  rows.each() { |row| db.query(row) } # expect: io-or-query-in-loop
end
