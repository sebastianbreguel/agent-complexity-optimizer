import java.util.List;

class Clients {
    void format(List<Event> events, String zone) {
        for (Event event : events) {
            SimpleDateFormat format = new SimpleDateFormat("yyyy-MM-dd"); // expect: construct-in-loop
            ObjectMapper mapper = new ObjectMapper(); // expect: construct-in-loop
            use(format.format(event.date), mapper);
        }
    }

    int fib(int n) {
        return n < 2 ? n : fib(n - 1) + fib(n - 2); // expect: exponential-recursion
    }
}
