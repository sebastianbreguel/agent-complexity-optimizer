"""Keys copied to a list to look one up."""

MODELS = {"plug": 1}


def is_known(model, triggers):
    if model in list(triggers.keys()):  # expect: key-list-for-lookup
        return True
    return model not in tuple(triggers.keys())  # expect: key-list-for-lookup


def known(models, triggers):
    return [model for model in models if model in list(triggers.keys())]  # expect: key-list-for-lookup


def fine(model, triggers, Mode):
    if model in list(MODELS.keys()) or model in list(Mode):
        return True
    return model in triggers or model in list(triggers.values())
