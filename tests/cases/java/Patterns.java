import java.util.List;

class Patterns {
    void clean(List<String> lines) {
        for (String line : lines) {
            if (line.matches("\\d+")) { // expect: regex-compile-in-loop
                use(line.replace("a", "b"));
            }
            for (String side : List.of("base", "head")) {
                use(line + side);
            }
        }
    }
}
