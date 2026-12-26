"""Collections copied to read or drop one end."""


class Sequence:
    def add_block(self, block):
        last = list(self.blocks)[-1]  # expect: full-scan-for-first
        first = list(self.blocks.values())[0]  # expect: full-scan-for-first
        self.blocks[last + 1] = (first, block)

    def names(self, block):
        return list(block.names)[0], list(self.blocks)[2]


def newest(groups):
    return [list(group.versions)[-1] for group in groups]  # expect: full-scan-for-first


def send(data, size, connection):
    while data:
        chunk, data = data[:size], data[size:]  # expect: list-shift-in-loop
        connection.send(chunk)


def parse(text, token):
    while text:
        match = token.match(text)
        text = text[match.end() :]  # expect: list-shift-in-loop


def pairs(text, size):
    for _ in range(size):
        head, tail = text[:size], text[size:]
        text = tail + head


def write_all(file, chunk):
    view = memoryview(chunk)  # slicing a view copies nothing
    while view:
        view = view[file.write(view) :]
