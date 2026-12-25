size_t total_length(const std::vector<std::string>& names, const std::vector<int>& ids) {
  size_t length = 0;
  for (std::string name : names) {  // expect: deep-copy-in-loop
    length += name.size();
  }
  for (const std::string& name : names) {
    length += name.size();
  }
  for (int id : ids) {
    length += id;
  }
  return length;
}
