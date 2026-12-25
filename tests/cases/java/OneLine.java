import java.util.List;

class OneLine {
    String join(List<String> parts) {
        String out = "";
        for (String part : parts) { out += part + ","; } // expect: string-concat-in-loop
        return out;
    }
}
