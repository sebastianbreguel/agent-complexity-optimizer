"""Build a report line by line on an object. CPython extends a local string in place, but not an attribute."""

N = 40000


class Report:
    def __init__(self):
        self.text = ""


def make_input(n):
    return ([f"line number {index}" for index in range(n)],)


def before(lines):
    report = Report()
    for line in lines:
        report.text += line + "\n"
    return report.text


def after(lines):
    report = Report()
    report.text = "".join(line + "\n" for line in lines)
    return report.text
