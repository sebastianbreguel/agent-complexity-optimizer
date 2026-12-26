package cases

func drainFront(queue []int) {
	for len(queue) > 0 {
		queue = queue[1:]
	}
}

func prepend(rows []int) []int {
	var out []int
	for _, row := range rows {
		out = append([]int{row}, out...) // expect: list-shift-in-loop
	}
	return out
}

func eachKind(rows []Row) {
	for _, row := range rows {
		for _, kind := range []string{"base", "head"} {
			use(row, kind)
		}
		if strings.Contains(row.Text, "[") {
			use(row, "")
		}
	}
}
