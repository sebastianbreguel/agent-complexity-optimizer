def deactivate(users, scores)
  users.each do |user|
    user.update(active: false) # expect: io-or-query-in-loop
    user.rank = user.score / scores.max # expect: invariant-work-in-loop
    user.best = user.scores.max
  end
  owner = users.select { |user| user.owner? }.first # expect: full-scan-for-first
  users.select { |user| user.active? }.first(3)
  owner
end
