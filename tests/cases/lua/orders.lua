local function match_users(orders, users)
  for _, order in ipairs(orders) do
    for _, item in ipairs(order.items) do
      print(item)
    end
    for _, user in ipairs(users) do -- expect: nested-loop
      print(user)
    end
  end
end

local function drain(queue)
  while #queue > 0 do
    print(table.remove(queue, 1)) -- expect: list-shift-in-loop
  end
  while #queue > 0 do
    print(table.remove(queue))
  end
end

local function rounds(rows)
  for _, row in ipairs(rows) do
    for side = 1, 3 do
      print(row, side)
    end
    print(row) -- table.remove(rows, 1) would be quadratic
    -- table.remove(rows, 1)
  end
end
