func load(urls: [URL]) async -> [String] {
    var names: [String] = []
    for url in urls {
        let file = open(url)
        defer { file.close() }
        names += [file.name]
    }
    return names
}
