package cases

func readAll(paths []string) error {
	for _, path := range paths {
		file, err := os.Open(path)
		if err != nil {
			return err
		}
		defer file.Close() // expect: defer-in-loop
		use(file)
	}
	return nil
}

func readEach(paths []string) {
	for _, path := range paths {
		go func() {
			defer wg.Done()
			use(path)
		}()
		func() {
			file, _ := os.Open(path)
			defer file.Close()
			use(file)
		}()
	}
}

func fib(n int) int {
	if n < 2 {
		return n
	}
	return fib(n-1) + fib(n-2) // expect: exponential-recursion
}

func poolPerItem(urls []string) {
	for _, url := range urls {
		shared := &http.Client{Timeout: time.Second} // uses http.DefaultTransport and its pool
		client := &http.Client{Transport: &http.Transport{}} // expect: construct-in-loop
		use(client, shared, url)
	}
}

var escaper = strings.NewReplacer(`\`, `\\`)

func pairsAfterRawText(xs, ys []int) {
	for _, x := range xs {
		for _, y := range ys { // expect: nested-loop
			visit(x, y)
		}
	}
}
