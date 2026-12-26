package cases

var digits = regexp.MustCompile(`\d+`)

var markers = map[string]*regexp.Regexp{
	"id": regexp.MustCompile(`^id-\d+$`),
}

func normalize(name string) string {
	separators := regexp.MustCompile(`[-_.]+`) // expect: regex-compile-per-call
	return separators.ReplaceAllString(name, "-")
}

func isTenant(id string) (bool, error) {
	return regexp.MatchString("^[0-9a-z-]+$", id) // expect: regex-compile-per-call
}

func isSpot(message string) bool {
	return regexp.MustCompile("no capacity").MatchString(message) // expect: regex-compile-per-call
}

func matchesUserPattern(pattern, id string) (bool, error) {
	return regexp.MatchString(pattern, id)
}

func tokenPattern(token string) *regexp.Regexp {
	return regexp.MustCompile(`\b` + token)
}

func linePattern() *regexp.Regexp {
	return regexp.MustCompile(`^line \d+$`)
}

func NewParser() *Parser {
	version := regexp.MustCompile(`v\d+`)
	return &Parser{version: version}
}

func (p *Parser) reset() {
	p.version = regexp.MustCompile(`v\d+`)
	options := Options{
		Date: regexp.MustCompile(`\d{4}`),
	}
	p.options = options
}

func init() {
	fallback = pick(regexp.MustCompile(`\d+`))
}

func shared(line string) bool {
	once.Do(func() {
		pattern = compiled(regexp.MustCompile(`\d+`))
	})
	return pattern.MatchString(line)
}

func countMatches(pattern string, lines []string) int {
	total := 0
	for _, line := range lines {
		matched, _ := regexp.MatchString(pattern, line) // expect: regex-compile-in-loop
		if matched && regexp.MatchString(line) {
			total++
		}
	}
	return total
}

func longest(names []string) []string {
	found := []string{}
	for _, name := range names {
		pattern := regexp.MustCompilePOSIX("a+|ab") // expect: regex-compile-in-loop
		found = append(found, pattern.FindString(name))
	}
	return found
}

var version = sync.OnceValue(func() *Version {
	return parse(regexp.MustCompile(`v\d+`))
})

func isNonce(nonce string) bool {
	return regexp.MustCompile("^[a-f0-9]+$").MatchString(nonce) // expect: regex-compile-per-call
}
