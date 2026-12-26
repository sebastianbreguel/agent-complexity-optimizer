HOMEPAGES = { 1 => "latest" }

def allowed?(sizes, size)
  sizes.keys.include?(size) # expect: key-list-for-lookup
end

def homepage?(id)
  HOMEPAGES.keys.include?(id)
end

def value?(sizes, size)
  sizes.values.include?(size) || sizes.key?(size)
end

def taken?(actions, type)
  actions&.keys&.include?(type) # expect: key-list-for-lookup
end
