async fn fetch_all(urls: &[String]) {
    std::thread::sleep(Duration::from_secs(1)); // expect: blocking-call-in-async
    tokio::time::sleep(Duration::from_secs(1)).await;
    spawn_blocking(move || std::fs::read(path)).await;
    for url in urls {
        let client = reqwest::Client::new(); // expect: construct-in-loop
        use_client(client, url);
    }
}

fn wait() {
    std::thread::sleep(Duration::from_secs(1));
}

async fn offloaded(path: String) {
    tokio::task::spawn_blocking(move || {
        std::fs::read(&path)
    });
    let data = tokio::task::spawn_blocking(move || {
        std::fs::read(&path)
    });
    let text = tokio::task::spawn_blocking(move || -> io::Result<String> {
        std::fs::read_to_string(&path)
    });
    let all = spawn_blocking(move || paths.iter().map(|path| std::fs::read(path)).collect());
    let sizes = spawn_blocking(move || paths.iter().map(|path| {
        std::fs::read(path)
    }));
    std::thread::spawn(|| {
        std::thread::sleep(PAUSE);
    });
    std::thread::sleep(PAUSE); // expect: blocking-call-in-async
}

fn ten_rounds(rows: &[Row]) {
    for row in rows {
        for digit in 0..10 {
            print(row, digit);
        }
    }
}

async fn read_all(paths: &[String]) {
    let texts = paths.iter().map(|path| std::fs::read_to_string(path)); // expect: blocking-call-in-async
    let first = paths.iter().find_map(|path| std::fs::read(path).ok()); // expect: blocking-call-in-async
    let sizes = paths.iter().map(|path| {
        std::fs::read(path) // expect: blocking-call-in-async
    });
}
