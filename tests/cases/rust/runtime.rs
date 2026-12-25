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
