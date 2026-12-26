# Code that looks like a finding and isn't, next to the version that is.

def outside_a_loop(user, scores, count)
  user.update(active: false)
  names = []
  names += [user.name]
  if scores.size < user.count {
    names.concat(scores)
  }
  top = scores.max
  [names, top]
end

def inside(users, report, rows)
  users.each do |user|
    report.update(user.name)
    user.rank = user.scores.max / LIMITS.max
    names += [user.name] # expect: quadratic-accumulation
  end
  while (user = users.pop)
    user.save
  end
  rows.select { |row| row.active }.map { |row| row.name.downcase.include?(row.key) }
end

def leaves(users, scores)
  users.each do |user|
    return scores.max if user.active
  end
end

def both(owner, admin)
  [owner, admin].each do |user|
    user.save
  end
end

def rounds(rows)
  rows.each do |row|
    3.times do |side|
      puts row, side
    end
  end
end

def ten_rounds(rows)
  rows.each do |row|
    10.times { |digit| print(row, digit) }
  end
end

def paths(depth, path)
  return [path] if depth == 0
  paths(depth - 1, path + [0]) + paths(depth - 1, path + [1])
end

def export(rows)
  rows.each do |row|
    options = []
    options += [row.parent] if row.parent
    options += [row.owner] if row.owner
    save(options)
  end
end
