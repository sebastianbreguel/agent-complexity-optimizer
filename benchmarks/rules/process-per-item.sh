#!/bin/bash
# Print the file name of every path.
N=500

before() {
  for path in "$@"; do
    echo "$(basename "$path")"
  done
}

after() {
  for path in "$@"; do
    echo "${path##*/}"
  done
}
