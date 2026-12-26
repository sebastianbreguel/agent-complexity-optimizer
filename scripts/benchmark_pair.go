// Runs one before/after pair of benchmarks/rules for benchmark_rules.py, which puts both files in one folder.
//
//	go run . check N...                 -> [{ n, same }]
//	go run . time SECONDS REPEATS N...  -> [{ n, before_seconds, after_seconds }] per call
package main

import (
	"encoding/json"
	"os"
	"reflect"
	"slices"
	"strconv"
	"time"
)

func secondsPerCall(run func(), minSeconds float64) float64 {
	for calls := 1; ; calls *= 2 {
		start := time.Now()
		for range calls {
			run()
		}
		if seconds := time.Since(start).Seconds(); seconds >= minSeconds {
			return seconds / float64(calls)
		}
	}
}

func median(samples []float64) float64 {
	slices.Sort(samples)
	return samples[len(samples)/2]
}

func main() {
	mode, numbers := os.Args[1], []float64{}
	for _, argument := range os.Args[2:] {
		number, err := strconv.ParseFloat(argument, 64)
		if err != nil {
			panic(err)
		}
		numbers = append(numbers, number)
	}
	rows := []map[string]any{}
	if mode == "check" {
		for _, n := range numbers {
			rows = append(rows, map[string]any{"n": n, "same": reflect.DeepEqual(before(makeInput(int(n))), after(makeInput(int(n))))})
		}
	} else {
		minSeconds, repeats, sizes := numbers[0], int(numbers[1]), numbers[2:]
		for _, n := range sizes {
			input := makeInput(int(n))
			slow, fast := make([]float64, repeats), make([]float64, repeats)
			for round := range repeats {
				slow[round] = secondsPerCall(func() { before(input) }, minSeconds)
				fast[round] = secondsPerCall(func() { after(input) }, minSeconds)
			}
			rows = append(rows, map[string]any{"n": int(n), "before_seconds": median(slow), "after_seconds": median(fast)})
		}
	}
	if err := json.NewEncoder(os.Stdout).Encode(rows); err != nil {
		panic(err)
	}
}
