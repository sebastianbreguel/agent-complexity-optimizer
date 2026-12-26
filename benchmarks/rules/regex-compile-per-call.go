// Join the words of n names with a hyphen, one call per name.
package main

import (
	"fmt"
	"regexp"
)

const N = 20000

func makeInput(n int) []string {
	names := make([]string, n)
	for index := range names {
		names[index] = fmt.Sprintf("some_package.name-%d", index)
	}
	return names
}

func normalizeCompiling(name string) string {
	separators := regexp.MustCompile(`[-_.]+`)
	return separators.ReplaceAllString(name, "-")
}

func before(names []string) []string {
	normalized := make([]string, len(names))
	for index, name := range names {
		normalized[index] = normalizeCompiling(name)
	}
	return normalized
}

var separators = regexp.MustCompile(`[-_.]+`)

func normalize(name string) string {
	return separators.ReplaceAllString(name, "-")
}

func after(names []string) []string {
	normalized := make([]string, len(names))
	for index, name := range names {
		normalized[index] = normalize(name)
	}
	return normalized
}
