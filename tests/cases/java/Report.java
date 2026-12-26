import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

class Report {
    String render(List<Row> rows) {
        String out = "";
        for (Row row : rows) {
            out += row.name(); // expect: string-concat-in-loop
        }
        return out;
    }

    String renderFast(List<Row> rows) {
        StringBuilder sb = new StringBuilder();
        for (Row row : rows) {
            sb.append(row.name());
        }
        return sb.toString();
    }

    /*
    for (Row row : rows) {
        for (Row other : rows) {
            visit(row, other);
        }
    }
    */
    int totalOf(List<Row> rows) {
        // String total = "";
        int total = 0;
        for (Row row : rows) {
            total += row.count;
        }
        return total;
    }

    void match(List<User> users, List<Order> orders) {
        for (User u : users) {
            for (Order o : orders) { // expect: nested-loop
                System.out.println(o);
            }
        }
    }

    void listContains(List<String> names, List<String> banned) {
        for (String n : names) {
            if (banned.contains(n)) { // expect: membership-in-loop
                System.out.println(n);
            }
        }
    }

    void setContains(List<String> names, Set<String> banned) {
        for (String n : names) {
            if (banned.contains(n)) {
                System.out.println(n);
            }
        }
    }

    void pattern(List<String> lines) {
        for (String line : lines) {
            Pattern p = Pattern.compile("\\d+"); // expect: regex-compile-in-loop
            p.matcher(line);
        }
    }

    void drain(List<Job> jobs) {
        while (!jobs.isEmpty()) {
            Job job = jobs.remove(0); // expect: list-shift-in-loop
        }
    }

    void pairsAfterText(List<Row> rows) {
        String request = """
            Accept: */*
            """;
        for (Row row : rows) {
            for (Row other : rows) { // expect: nested-loop
                visit(row, other);
            }
        }
    }
    /* end */
}

class Lines {
    void saveAll(List<Row> rows) {
        for (Row row : rows) {
            String line = "";
            line += row.id();
            line += row.name();
            save(line);
        }
    }

    void savePosts(List<User> users) {
        for (User user : users) {
            String titles = "";
            for (Post post : user.posts()) {
                titles += post.title(); // expect: string-concat-in-loop
            }
            save(titles);
        }
    }
}
