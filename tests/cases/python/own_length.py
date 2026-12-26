"""Inner ranges sized by the iteration's own data, and ones sized by a shared collection."""


def fill(rows, result, lengths, columns):
    for i in range(len(rows)):
        row = list(rows[i])
        for j in range(len(row)):
            result[i][j] = row[j]
        for j in range(lengths[i]):
            result[i][j] += 1
        for j in range(len(columns)):  # expect: nested-loop
            result[i][j] += 1
        for j in range(i):  # expect: nested-loop
            result[i][j] += 1
