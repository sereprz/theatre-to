from listings.images import _stem, attach


def rows(*urls):
    return [{"title": f"show {i}", "image_url": u} for i, u in enumerate(urls)]


def test_downloads_each_url_once_and_sets_relative_paths(tmp_path):
    folder = tmp_path / "images"
    calls = []
    def download(url):
        calls.append(url)
        return b"img", ".jpg"
    rs = rows("https://a.example/1.jpg", "https://a.example/1.jpg", None)
    downloaded, warnings = attach(rs, folder, download=download)
    assert calls == ["https://a.example/1.jpg"] and downloaded == 1 and warnings == []
    name = f"images/{_stem('https://a.example/1.jpg')}.jpg"
    assert [r["image"] for r in rs] == [name, name, None]
    assert (tmp_path / name).read_bytes() == b"img"


def test_reuses_existing_files_and_deletes_unused_ones(tmp_path):
    folder = tmp_path / "images"
    folder.mkdir()
    kept = folder / f"{_stem('https://a.example/1.jpg')}.png"
    stale = folder / f"{_stem('https://a.example/old.jpg')}.jpg"
    kept.write_bytes(b"x")
    stale.write_bytes(b"x")
    rs = rows("https://a.example/1.jpg")
    downloaded, _ = attach(rs, folder, download=lambda url: (_ for _ in ()).throw(AssertionError("fetched")))
    assert downloaded == 0 and rs[0]["image"] == f"images/{kept.name}"
    assert kept.exists() and not stale.exists()


def test_failures_warn_and_leave_no_image(tmp_path):
    def download(url):
        raise ValueError("not an image (text/html)")
    rs = rows("https://a.example/broken")
    _, warnings = attach(rs, tmp_path / "images", download=download)
    assert rs[0]["image"] is None
    assert warnings == ["image https://a.example/broken: ValueError: not an image (text/html)"]


def test_waits_between_requests_to_hosts_with_a_crawl_delay(tmp_path):
    slept = []
    rs = rows("https://slow.example/1.jpg", "https://fast.example/1.jpg", "https://slow.example/2.jpg")
    attach(rs, tmp_path / "images", {"slow.example": 10}, download=lambda url: (b"x", ".jpg"), sleep=slept.append)
    assert slept == [10]
