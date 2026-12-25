"""Membership tests whose collection is hashed, which the code itself reveals."""


def set_algebra(devices, before, now):
    came_back = before - now
    in_both = before & now
    for device in devices:
        if device in came_back or device in in_both:
            print(device)


def literal_key(deltas):
    for delta in deltas:
        payload = delta.payload
        if "role" not in payload and "text" in deltas:
            print(payload)


def used_as_set(nodes, plan):
    for node in nodes:
        if node not in plan:
            plan.add(node)


def used_as_dict(names, labels):
    for name in names:
        if name in labels:
            print(name)
    for name, label in labels.items():
        print(name, label)


def project_set(nodes):
    plan = OrderedSet()
    for node in nodes:
        if node in plan:
            print(node)


class Tracker:
    def track(self, device):
        self.known.add(device)

    def missing(self, devices):
        return [device for device in devices if device not in self.known]


def still_linear(devices, blocked):
    for device in devices:
        if device in blocked:  # expect: membership-in-loop
            print(device)


def grown_list(devices):
    unique = []
    for device in devices:
        if device not in unique:  # expect: membership-in-loop
            unique.append(device)


def rebuilt_set(devices, blocked):
    for device in devices:
        if device in set(blocked):  # expect: membership-in-loop
            print(device)
        if device in set(device.aliases):
            print(device)
