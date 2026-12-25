#!/bin/bash
while read -r path; do
  name=$(basename "$path") # expect: process-per-item
  clean=$(echo "$name" | sed 's/x/y/') # expect: process-per-item
  short=${path##*/}
  local_name=$(helper "$path") # expect: process-per-item
  other=$(external_tool "$path")
done < list

name=$(basename "$1")

helper() {
  echo "$1"
}

for file in *.log; do echo "$(wc -l < "$file")"; done # expect: process-per-item

for app in "$@"; do
  # name=$(basename "$app")
  du -sh "$app"
done

defaults() {
  for name in "$(helper stable)" "latest" node; do
    echo "$(helper "$name")"
  done
  while [ $# -gt 0 ]; do
    option=$(helper "$1")
    shift
  done
  for path in $(helper all); do
    size=$(helper "$path") # expect: process-per-item
  done
}

fields() {
  awk '{
    for (i = 1; i <= NF; i++) print $i
  }' "$1"
  name=$(basename "$1")
}
