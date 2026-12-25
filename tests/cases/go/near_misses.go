package cases

func closeOnce(path string) error {
	file, err := os.Open(path)
	if err != nil {
		return err
	}
	defer file.Close()
	for _, row := range read(file) {
		func() {
			defer row.Close()
		}()
		if slices.Contains(row.Allowed, row.ID) {
			use(row)
		}
	}
	for _, row := range read(file) {
		if slices.Contains(allowed, row.ID) { // expect: membership-in-loop
			use(row)
		}
	}
	return nil
}

func rounds(rows []Row) {
	for _, row := range rows {
		for side := range 3 {
			use(row, side)
		}
	}
}

func skipCells(rows []Row, others []Row) {
	for _, row := range rows {
		for range row.Cells {
			next()
		}
		for range others { // expect: nested-loop
			next()
		}
	}
}
