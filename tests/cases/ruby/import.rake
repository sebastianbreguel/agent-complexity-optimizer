task :import do
  rows.each do |row|
    puts row.name unless sizes.keys.include?(row.size) # expect: key-list-for-lookup
  end
end
