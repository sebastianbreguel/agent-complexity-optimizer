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


def last_owner(users):
    return [user for user in users if user.is_owner][-1]  # expect: full-scan-for-first


def keep_last(stream, limit):
    recent = []
    while stream.is_open():
        recent.append(stream.read())
        recent = recent[-limit:]
        recent = recent[-100:]
    return recent


def write_in_pieces(file, data, size):
    view = memoryview(data)
    while view:
        chunk, view = view[:size], view[size:]
        file.write(chunk)


def headers(rows):
    for row in rows:
        cells = row.cells
        head, cells = cells[0], cells[1:]
        yield head, cells


def batches(ids, size):
    while ids:
        ids = ids[skipped(ids) :]  # expect: list-shift-in-loop
        batch, ids = ids[:size], ids[size:]  # expect: list-shift-in-loop
        yield batch
