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

for file in *.log; do gzip "$file" & done
name=$(basename "$1")

usage() {
  cat <<EOF
for details, see the manual
EOF
  name=$(basename "$1")
  python3 - <<'PY'
for key, value in rows.items():
    print(key)
PY
  name=$(basename "$1")
}

function slug {
  echo "$1"
}

while read -r path; do
  name=`basename "$path"` # expect: process-per-item
  name=$(slug "$path") # expect: process-per-item
#old=$(basename "$path")
  flags=$((1<<BITS))
  dir=$(dirname "$path") # expect: process-per-item
done < list

while read -r path; do
  echo "$(date) done with $path"
  name=$(basename "$path") # expect: process-per-item
  if [ -n "$name" ]; then echo "$name"; fi done < list
name=$(basename "$1")

manual() {
  cat <<'END-USAGE'
for details, see the manual
END-USAGE
  cat <<\EOF
for more, see the web
EOF
  name=$(basename "$1")
}

for file in *.log; do
  echo "$file"
done \
  | sort
name=$(basename "$1")
for file in *.log; do
  echo "$file"
done #every log
name=$(basename "$1")
for file in *.log; do
  done=1
  name=$(basename "$file") # expect: process-per-item
done
