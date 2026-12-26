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

func secondsFor(run func(), calls int) float64 {
	start := time.Now()
	for range calls {
		run()
	}
	return time.Since(start).Seconds()
}

func secondsPerCall(run func(), minSeconds float64) float64 {
	calls := 1
	seconds := secondsFor(run, calls)
	for seconds < minSeconds {
		calls *= 2
		seconds = secondsFor(run, calls)
	}
	return seconds / float64(calls)
}

func median(samples []float64) float64 {
	slices.Sort(samples)
	return samples[len(samples)/2]
}

func main() {
	mode, numericArguments := os.Args[1], []float64{}
	for _, argument := range os.Args[2:] {
		number, err := strconv.ParseFloat(argument, 64)
		if err != nil {
			panic(err)
		}
		numericArguments = append(numericArguments, number)
	}
	rows := []map[string]any{}
	if mode == "check" {
		for _, n := range numericArguments {
			rows = append(rows, map[string]any{"n": n, "same": reflect.DeepEqual(before(makeInput(int(n))), after(makeInput(int(n))))})
		}
	} else {
		minSeconds, repeats, sizes := numericArguments[0], int(numericArguments[1]), numericArguments[2:]
		for _, n := range sizes {
			input := makeInput(int(n))
			beforeSamples, afterSamples := make([]float64, repeats), make([]float64, repeats)
			for round := range repeats {
				beforeSamples[round] = secondsPerCall(func() { before(input) }, minSeconds)
				afterSamples[round] = secondsPerCall(func() { after(input) }, minSeconds)
			}
			rows = append(rows, map[string]any{"n": int(n), "before_seconds": median(beforeSamples), "after_seconds": median(afterSamples)})
		}
	}
	if err := json.NewEncoder(os.Stdout).Encode(rows); err != nil {
		panic(err)
	}
}
