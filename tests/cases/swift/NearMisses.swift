func load(urls: [URL]) async -> [String] {
    var names: [String] = []
    for url in urls {
        let file = open(url)
        defer { file.close() }
        names += [file.name]
    }
    return names
}

func printItems(sections: [Any]) {
    for case let section as Section in sections {
        for item in section.items {
            print(item)
        }
    }
}
